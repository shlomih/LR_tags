"""Tagging rules: what to ask the AI and how to combine the answers. No window code."""
import json
import os
import re
import tempfile
import threading
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

import metadata
from providers import RateLimited

MIN_KEYWORDS = 7    # Shutterstock's minimum
MAX_KEYWORDS = 49   # Adobe Stock's maximum, the lowest of the three sites
LEADING = 5         # main-subject words that come before your own tags
PREVIEW_PX = 1024
RATE_LIMIT_WAIT = 60

SKIP, ADD, REPLACE = "skip", "add", "replace"
MINE, THEME, AI, EXISTING = "mine", "theme", "ai", "existing"


@dataclass
class Settings:
    location: str = ""
    my_tags: str = ""
    themes: list = field(default_factory=list)
    tags_per_theme: int = 5
    max_keywords: int = 45
    existing: str = SKIP


@dataclass
class Result:
    status: str  # "saved" or "skipped"
    meta: metadata.Metadata
    sources: dict = field(default_factory=dict)  # keyword -> MINE, THEME, AI or EXISTING
    warnings: list = field(default_factory=list)


# ---------------------------------------------------------------- keywords

_LETTERS = str.maketrans({"ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D",
                          "ß": "ss", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "’": "'"})


def clean_keyword(text):
    """Plain letters, digits, spaces, hyphens and apostrophes only (Getty's rule)."""
    text = unicodedata.normalize("NFKD", str(text).translate(_LETTERS))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^A-Za-z0-9' -]+", " ", text)
    return metadata.shorten(" ".join(text.split()).strip("'- "), metadata.MAX_KEYWORD)


def split_tags(text):
    """Split what the user typed. Returns (usable tags, tags that had to be left out)."""
    good, bad = [], []
    for part in re.split(r"[,;\n]", text or ""):
        if part.strip():
            cleaned = clean_keyword(part)
            (good if cleaned else bad).append(cleaned or part.strip())
    return good, bad


def same_word_key(keyword):
    """Equal for 'Lion', 'lion' and 'lions', so that they count as one keyword."""
    key = keyword.lower()
    if len(key) > 4 and key.endswith("ies"):
        return key[:-3] + "y"
    if len(key) > 3 and key.endswith("s") and not key.endswith(("ss", "us", "is")):
        return key[:-1]
    return key


def merge_keywords(mine, themed, seen_by_ai, existing, limit):
    """Combine all keywords, best first. Returns [(keyword, source)].

    Over the limit, AI words go first, then existing ones, then theme tags. Your own
    tags are the last to be dropped.
    """
    main, main_source = (existing, EXISTING) if existing else (seen_by_ai, AI)
    ordered = ([(k, main_source) for k in main[:LEADING]]
               + [(k, MINE) for k in mine]
               + [(k, THEME) for k in themed]
               + [(k, main_source) for k in main[LEADING:]]
               + ([(k, AI) for k in seen_by_ai] if existing else []))

    # A word that is in several groups keeps its first place and its strongest source
    best = {}
    for group, source in ((mine, MINE), (themed, THEME)):
        for k in group:
            best.setdefault(same_word_key(k), (k, source))
    merged, seen = [], set()
    for keyword, source in ordered:
        key = same_word_key(keyword)
        if keyword and key not in seen:
            seen.add(key)
            merged.append(best.get(key, (keyword, source)))

    for source in (AI, EXISTING, THEME, MINE):
        for i in range(len(merged) - 1, -1, -1):
            if len(merged) <= limit:
                return merged
            if merged[i][1] == source:
                del merged[i]
    return merged


# ---------------------------------------------------------------- editing without AI

@dataclass
class TagEdit:
    """One change to make to many photos. Everything it does not name stays the same."""
    find: str = ""          # one tag
    replace_with: str = ""  # one or more tags
    in_text: bool = True    # also replace it in the title and description
    add: str = ""
    remove: str = ""

    def problem(self):
        """Why this edit cannot be used, or an empty string."""
        if not any(t.strip(" ,;\n") for t in (self.find, self.replace_with, self.add, self.remove)):
            return "Fill in at least one change."
        if bool(self.find.strip()) != bool(self.replace_with.strip(" ,;\n")):
            return "To replace a tag, fill in both the old and the new one."
        if re.search(r"[,;\n]", self.find.strip()):
            return "Only one tag can be replaced at a time."
        unusable = split_tags(self.replace_with)[1] + split_tags(self.add)[1]
        if unusable:
            return ("These tags have no English letters, so stock sites cannot use them:\n\n"
                    + ", ".join(unusable))
        return ""


def edit_keywords(keywords, edit):
    """Returns [(keyword, is it new)]. New tags that the photo already has are left out."""
    find = " ".join(edit.find.split()).lower()
    remove = {" ".join(t.split()).lower() for t in re.split(r"[,;\n]", edit.remove)}
    edited = []
    for keyword in keywords:
        if keyword.lower() in remove:
            continue
        if find and keyword.lower() == find:
            edited += [(k, True) for k in split_tags(edit.replace_with)[0]]
        else:
            edited.append((keyword, False))
    edited[LEADING:LEADING] = [(k, True) for k in split_tags(edit.add)[0]]

    seen = {same_word_key(k) for k, new in edited if not new}
    result = []
    for keyword, new in edited:
        key = same_word_key(keyword)
        if not new or key not in seen:
            seen.add(key)
            result.append((keyword, new))
    return result


def edit_photo(photo_path, edit, sources):
    """Apply a TagEdit to one photo and save it."""
    before = metadata.read(photo_path)
    edited = edit_keywords(before.keywords, edit)
    title, description = before.title, before.description
    if edit.find.strip() and edit.in_text:
        words = r"\s+".join(map(re.escape, edit.find.split()))
        new_words = " ".join(edit.replace_with.split()).strip(" ,;")
        title, description = (
            re.sub(rf"(?<!\w){words}(?!\w)", lambda _: new_words, text, flags=re.IGNORECASE)
            for text in (title, description))

    wanted = metadata.Metadata(title, description, [k for k, _ in edited])
    now = {k: MINE if new else sources.get(k, EXISTING) for k, new in edited}
    if wanted == before:
        return Result("skipped", before, now, ["Nothing to change"])
    saved = metadata.write(photo_path, wanted)
    warnings = check(saved)
    if (saved.title, saved.description) != (title, description):
        warnings.append("Title or description shortened to fit")
    return Result("saved", saved, now, warnings)


# ---------------------------------------------------------------- the question

def build_schema(settings):
    words = {"type": "ARRAY", "items": {"type": "STRING"}}
    props = {
        "title": {"type": "STRING"},
        "description": {"type": "STRING"},
        "keywords": words,
        "shows_brand_or_logo": {"type": "BOOLEAN"},
        "shows_recognizable_person": {"type": "BOOLEAN"},
    }
    if settings.location.strip():
        props["landmark"] = {"type": "STRING"}
    if settings.themes:
        props["theme_keywords"] = {"type": "ARRAY", "items": {
            "type": "OBJECT",
            "properties": {"theme": {"type": "STRING"}, "keywords": words},
            "required": ["theme", "keywords"],
        }}
    return {"type": "OBJECT", "properties": props, "required": list(props)}


def build_prompt(settings):
    lines = [
        "You write metadata that helps a photographer sell this photo on stock sites "
        "(Shutterstock, Adobe Stock, Getty Images). Write in English.",
        "",
        "title: a short factual title, at most 60 characters, no full stop.",
        "description: one or two factual sentences saying what is shown: subject, action, setting.",
        f"keywords: {min(settings.max_keywords, MAX_KEYWORDS)} different keywords, the most important "
        "first. Start with the main subject. Then cover what it does, its setting, light, mood, "
        "colours and composition. Use common words and well-known terms that buyers type in a "
        "search, not invented phrases. Name the exact species only if you are confident. "
        "Keep terms of several words together as one keyword: big cat, golden hour, not big, cat, "
        "golden, hour. Do not repeat a word in another form, such as a plural.",
        "shows_brand_or_logo: true if a brand name, logo or trademark can be seen.",
        "shows_recognizable_person: true if somebody could be recognised.",
        "Never put brand names in the title, description or keywords.",
    ]
    if settings.location.strip():
        place = json.dumps(settings.location.strip(), ensure_ascii=False)
        lines.append(
            f"The photo was taken here: {place}. Treat this as a fact, use it to identify the "
            "species, and mention it in the description. Do not name any other country, region, "
            "park or place. Do not give the words of the location as keywords; they are added later.")
        lines.append(
            "landmark: the name of a famous mountain, building or other landmark that is clearly "
            "recognisable in the photo, or an empty string.")
    else:
        lines.append("The location is unknown. Do not name any country, region, park or place.")
    if settings.themes:
        themes = json.dumps(settings.themes, ensure_ascii=False)
        lines.append(
            f"theme_keywords: one entry for each of these themes: {themes}. For each theme give up "
            f"to {settings.tags_per_theme} keywords that link the theme to what is clearly visible "
            "in this photo, as a buyer looking for that idea would search. For example, a lion "
            "standing above its pride fits leadership: leader, authority, dominance. Be strict: "
            "stock sites reject unrelated keywords. If the photo does not clearly express a theme, "
            "give an empty list for it.")
    return "\n".join(lines)


# ---------------------------------------------------------------- one photo

def make_preview(photo_path, dest):
    with Image.open(photo_path) as img:
        img.draft("RGB", (PREVIEW_PX * 2, PREVIEW_PX * 2))  # decodes big JPEGs much faster
        upright = ImageOps.exif_transpose(img).convert("RGB")
    upright.thumbnail((PREVIEW_PX, PREVIEW_PX))
    upright.save(dest, "JPEG", quality=85)


def ask_about(photo_path, settings, provider, stop):
    fd, preview = tempfile.mkstemp(prefix="stocktagger_", suffix=".jpg")
    os.close(fd)
    try:
        make_preview(photo_path, preview)
        prompt, schema = build_prompt(settings), build_schema(settings)
        try:
            return provider.ask(preview, prompt, schema)
        except RateLimited:
            if stop.wait(RATE_LIMIT_WAIT):
                raise
            return provider.ask(preview, prompt, schema)
    finally:
        Path(preview).unlink(missing_ok=True)


def process_photo(photo_path, settings, provider, stop=None):
    """Tag one photo and save it. Raises an exception if it cannot be tagged."""
    stop = stop or threading.Event()
    before = metadata.read(photo_path)
    if before.keywords and settings.existing == SKIP:
        return Result("skipped", before, {k: EXISTING for k in before.keywords},
                      ["Already had tags"])

    answer = ask_about(photo_path, settings, provider, stop)
    seen_by_ai = _keywords(answer.get("keywords"))
    if not seen_by_ai:
        raise RuntimeError("The AI gave no keywords for this photo.")

    places = split_tags(settings.location)[0]
    mine = places + split_tags(settings.my_tags)[0]
    # "Masai Mara" is already a keyword, so "masai" and "mara" would only waste places
    place_words = set(" ".join(places).lower().split())
    seen_by_ai = [k for k in seen_by_ai if not place_words.issuperset(k.lower().split())]
    themed, empty_themes = _theme_tags(answer, settings)
    keep = before if settings.existing == ADD else metadata.Metadata()
    merged = merge_keywords(mine, themed, seen_by_ai, keep.keywords,
                            min(settings.max_keywords, MAX_KEYWORDS))

    saved = metadata.write(photo_path, metadata.Metadata(
        keep.title or str(answer.get("title") or "").strip().rstrip("."),
        keep.description or str(answer.get("description") or ""),
        [k for k, _ in merged],
    ))

    warnings = check(saved)
    if answer.get("shows_brand_or_logo"):
        warnings.append("Brand or logo visible")
    if answer.get("shows_recognizable_person"):
        warnings.append("Recognisable person")
    landmark = str(answer.get("landmark") or "").strip()
    if settings.location.strip() and landmark and landmark.lower() not in settings.location.lower():
        warnings.append(f"Check the location (shows {landmark})")
    if empty_themes:
        warnings.append("No fit: " + ", ".join(empty_themes))
    return Result("saved", saved, dict(merged), warnings)


def check(meta):
    """Problems that a stock site could reject the photo for."""
    warnings = []
    if len(meta.keywords) < MIN_KEYWORDS:
        warnings.append(f"Fewer than {MIN_KEYWORDS} keywords")
    if len(meta.keywords) > MAX_KEYWORDS:
        warnings.append(f"More than {MAX_KEYWORDS} keywords (Adobe's limit)")
    if not meta.title:
        warnings.append("No title")
    if not meta.description:
        warnings.append("No description")
    return warnings


def _keywords(value):
    if not isinstance(value, list):
        return []
    cleaned = (clean_keyword(v) for v in value if isinstance(v, str))
    return [k for k in cleaned if k]


def _theme_tags(answer, settings):
    by_theme = {}
    for entry in answer.get("theme_keywords") or []:
        if isinstance(entry, dict):
            by_theme[str(entry.get("theme", "")).strip().lower()] = (
                _keywords(entry.get("keywords"))[:settings.tags_per_theme])
    tags, empty = [], []
    for theme in settings.themes:
        words = by_theme.get(theme.strip().lower(), [])
        tags += words
        if not words:
            empty.append(theme)
    return tags, empty
