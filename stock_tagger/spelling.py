"""Finds tags you typed that look misspelt. Works offline, with an English word list."""
import re
from functools import lru_cache

try:
    from spellchecker import SpellChecker
except ImportError:  # without the word list there is nothing to check against
    SpellChecker = None

MIN_LENGTH = 4  # shorter words are too often names or abbreviations


@lru_cache(maxsize=1)
def _checker():
    # One letter away at most, so that names such as Tsavo or Etosha are not questioned
    return SpellChecker(distance=1)


def suspects(texts, known=()):
    """Returns {word: suggestion} for words that look misspelt, in the order they appear.

    Only words that are one letter away from a common word are reported.
    """
    known = {w.lower() for w in known}
    words = []
    for text in texts:
        for word in re.findall(r"[A-Za-z]+", text or ""):
            word = word.lower()
            if len(word) >= MIN_LENGTH and word not in known and word not in words:
                words.append(word)
    try:
        checker = _checker()
    except Exception:
        return {}
    unknown = checker.unknown(words)
    found = {}
    for word in words:
        if word in unknown:
            suggestion = checker.correction(word)
            # Stock sites need plain letters, so "cafe" is right even though the list says "café"
            if suggestion and suggestion.isascii() and suggestion != word:
                found[word] = suggestion
    return found
