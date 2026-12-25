"""Free-text matching for the file catalogs that filter their list locally."""

from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

from helpers.text_utils import strip_accents

_SEPARATORS_RE = re.compile(r"[^0-9a-z.]+")
# Connectors a person types and a file name leaves out ("junio de 2026").
_STOPWORDS = {"de", "del", "la", "las", "el", "los", "y", "en"}


def _plain(text: str) -> str:
    return _SEPARATORS_RE.sub(" ", strip_accents(text)).strip()


def file_words(url: str) -> str:
    """The last path segment of a URL (file name or slug), decoded.

    The folders are left out: `/uploads/2026/04/` is when a file was uploaded,
    so a December 2025 report would match "2026".
    """
    return unquote(urlsplit(url).path).rstrip("/").rsplit("/", 1)[-1]


def matches_all_words(query: str, *fields: str | None) -> bool:
    """Whether every word of `query` appears in some of the `fields`.

    Accents, case and the separators in file names ("6.-Junio-2026",
    "Junio_2026") are ignored. A word joined by separators ("2026-10-30") must
    appear in that order, and a number must be the whole number: "1" does not
    match "2021", nor "1.1" the code "11.1".
    """
    words = [w for w in (_plain(w).strip(".") for w in query.split()) if w]
    words = [w for w in words if w not in _STOPWORDS] or words
    text = " | ".join(_plain(f) for f in fields if f)
    for word in words:
        before = r"(?<!\d)" if word[0].isdigit() else ""
        if before and "." in word:
            before += r"(?<!\d\.)"
        after = r"(?!\d)" if word[-1].isdigit() else ""
        if not re.search(before + re.escape(word) + after, text):
            return False
    return True
