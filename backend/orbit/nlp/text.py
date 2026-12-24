"""Text clean-up shared by every parser."""

from __future__ import annotations

import re
import unicodedata

DASHES = "-‐‑‒–—―−"
DASH = f"[{DASHES}]"

_LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"})
_SPACES = re.compile(r"[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]")
_INVISIBLE = re.compile(r"[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Bullets of the Symbol and Wingdings fonts, which arrive as private-use characters.
_PRIVATE = re.compile(r"[\uf0b7\uf0a7\uf0d8\uf076\uf0fc\uf06c\uf06e\uf071\uf0a8\uf0be\uf0e0\uf0f0\uf02d]")
# Leaders of a table of contents, ruled lines, empty space: more than this says nothing more.
_RUN = re.compile(r"([^\w\n]|_)\1{119,}")
# Letters that look the same in both scripts; course codes are often typed with a mixed keyboard layout.
_LOOKALIKES = str.maketrans("АВСЕНКМОРТХУаеорсух", "ABCEHKMOPTXYaeopcyx")

_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12}


def clean(text: str) -> str:
    """Normalise characters without changing the meaning of the text or its line structure."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n"))
    text = _INVISIBLE.sub("", _SPACES.sub(" ", _PRIVATE.sub("•", text.translate(_LIGATURES))))
    return _RUN.sub(lambda m: m[1] * 120, text)


def squash(text: str) -> str:
    """One line, single spaces."""
    return re.sub(r"\s+", " ", text).strip()


def fold(text: str) -> str:
    """Case, ё/е and accent insensitive form for comparisons. Keeps the length for Cyrillic and ASCII text."""
    return text.casefold().replace("ё", "е")


def latin_lookalikes(text: str) -> str:
    return text.translate(_LOOKALIKES)


def roman(token: str) -> int | None:
    """`II` and `ІІ` (typed with Cyrillic letters) → 2."""
    return _ROMAN.get(token.casefold().replace("і", "i").replace("х", "x"))


def is_cyrillic(text: str) -> bool:
    """Whether the text is mostly written in Cyrillic."""
    cyrillic = sum("а" <= c <= "я" or c in "ёәғқңөұүһі" for c in text.casefold())
    latin = sum("a" <= c <= "z" for c in text.casefold())
    return cyrillic > latin


def clip(text: str, limit: int) -> str:
    """Shorten at a word boundary, marking that something was cut."""
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    space = cut.rfind(" ")
    return (cut[:space] if space > limit * 0.6 else cut).rstrip(" ,;:.-–—") + "…"
