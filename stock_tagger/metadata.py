"""Read and write the title, description and keywords inside a JPEG.

Both metadata blocks are written: IPTC (older) and XMP (newer), because programs
and stock sites differ in which one they read. The picture itself is never
re-compressed.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

import pyexiv2

pyexiv2.set_log_level(4)  # no console noise about unusual but harmless tags

IPTC_TITLE = "Iptc.Application2.ObjectName"
IPTC_CAPTION = "Iptc.Application2.Caption"
IPTC_KEYWORDS = "Iptc.Application2.Keywords"
IPTC_CHARSET = "Iptc.Envelope.CharacterSet"
UTF8_MARK = "\x1b%G"
XMP_TITLE = "Xmp.dc.title"
XMP_DESCRIPTION = "Xmp.dc.description"
XMP_KEYWORDS = "Xmp.dc.subject"

# Limits set by the IPTC standard, in bytes
MAX_TITLE = 64
MAX_KEYWORD = 64
MAX_DESCRIPTION = 2000


@dataclass
class Metadata:
    title: str = ""
    description: str = ""
    keywords: list = field(default_factory=list)


def read(path):
    with pyexiv2.ImageData(Path(path).read_bytes()) as img:
        return _read(img)


def write(path, meta):
    """Save title, description and keywords. The photo is replaced only after the
    new copy has been checked, so a failure leaves the original as it was."""
    path = Path(path)
    original = path.read_bytes()
    wanted = Metadata(
        shorten(meta.title, MAX_TITLE),
        shorten(meta.description, MAX_DESCRIPTION),
        [shorten(k, MAX_KEYWORD) for k in meta.keywords],
    )

    with pyexiv2.ImageData(original) as img:
        iptc = _legacy_text_fields(img)
        iptc.update({
            IPTC_CHARSET: UTF8_MARK,
            IPTC_TITLE: wanted.title or None,
            IPTC_CAPTION: wanted.description or None,
            IPTC_KEYWORDS: wanted.keywords or None,
        })
        img.modify_iptc(iptc)
        img.modify_xmp({
            XMP_TITLE: _lang(wanted.title),
            XMP_DESCRIPTION: _lang(wanted.description),
            XMP_KEYWORDS: wanted.keywords or None,
        })
        updated = img.get_bytes()

    tmp = path.with_name(f"{path.name}.tagging.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(updated)
            f.flush()
            os.fsync(f.fileno())
        saved = tmp.read_bytes()
        if picture_data(saved) != picture_data(original):
            raise RuntimeError("The picture data changed while saving. The photo was left as it was.")
        with pyexiv2.ImageData(saved) as img:
            if _read(img) != wanted:
                raise RuntimeError("The tags could not be read back. The photo was left as it was.")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return wanted


def shorten(text, max_bytes):
    """Cut at a word boundary so that the text fits in max_bytes of UTF-8."""
    text = " ".join(str(text or "").split())
    if len(text.encode("utf-8")) <= max_bytes:
        return text
    cut = text.encode("utf-8")[:max_bytes + 1].decode("utf-8", "ignore")
    words = cut.rsplit(" ", 1)[0] if " " in cut else cut
    while len(words.encode("utf-8")) > max_bytes:
        words = words[:-1]
    return words.rstrip(" ,;:-")


def picture_data(jpeg):
    """Everything from the first scan on: the compressed picture without metadata."""
    if jpeg[:2] != b"\xff\xd8":
        raise ValueError("This is not a JPEG file.")
    pos = 2
    while pos + 4 <= len(jpeg):
        if jpeg[pos] != 0xFF:
            break
        marker = jpeg[pos + 1]
        if marker == 0xFF:  # padding
            pos += 1
            continue
        if marker == 0xDA:
            return jpeg[pos:]
        pos += 2 + int.from_bytes(jpeg[pos + 2:pos + 4], "big")
    raise ValueError("This JPEG file is damaged.")


def _read(img):
    xmp, iptc = img.read_xmp(), _read_iptc(img)
    keywords, seen = [], set()
    for word in _as_list(xmp.get(XMP_KEYWORDS)) + _as_list(iptc.get(IPTC_KEYWORDS)):
        if word and word.lower() not in seen:
            seen.add(word.lower())
            keywords.append(word)
    return Metadata(
        _text(xmp.get(XMP_TITLE)) or _text(iptc.get(IPTC_TITLE)),
        _text(xmp.get(XMP_DESCRIPTION)) or _text(iptc.get(IPTC_CAPTION)),
        keywords,
    )


def _read_iptc(img):
    try:
        return img.read_iptc()
    except UnicodeDecodeError:
        return img.read_iptc(encoding="cp1252")


def _legacy_text_fields(img):
    """Old Windows-encoded text (a copyright name, for example) has to be rewritten
    as UTF-8, because the whole block is marked as UTF-8 when we save."""
    try:
        img.read_iptc()
        return {}
    except UnicodeDecodeError:
        fields = img.read_iptc(encoding="cp1252")
        return {k: v for k, v in fields.items()
                if k != IPTC_CHARSET and not "".join(_as_list(v)).isascii()}


def _lang(text):
    return {'lang="x-default"': text} if text else None


def _text(value):
    if isinstance(value, dict):
        value = value.get('lang="x-default"') or next(iter(value.values()), "")
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    return value or ""


def _as_list(value):
    if not value:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]
