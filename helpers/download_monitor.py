"""Parser for the WordPress "Download Monitor" libraries several agencies publish.

SGR, ARCSA, Educación Superior (SENESCYT) and CENACE serve their document
libraries with the same markup: a root `ul.ul-downloads`, `li.li-gray1`
category headers that nest to any depth with identical markup, and one
`download.php?id=N&force=1` link per file. Each client supplies its own entry
pattern (the host differs), its own text cleaner and, where it checks one, the
predicate that says a link is on the agency's own domain.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from html import unescape
from typing import Any

from helpers.logging import MAIN_LOGGER_NAME

logger = logging.getLogger(MAIN_LOGGER_NAME)

ROOT_UL_RE = re.compile(r'<ul class="ul-downloads">')
UL_TOKEN_RE = re.compile(r"<ul\b[^>]*>|</ul>")
CAT_HEADER_RE = re.compile(
    r'<li class="li-gray1" id="cat-(?P<id>\d+)"[^>]*>\s*'
    r'<a[^>]*><span class="ico">\+</span>(?P<name>[^<]+)</a>'
)


def top_level_categorias(html: str, clean: Callable[[str], str]) -> list[dict[str, Any]]:
    """The categories that are direct children of `ul.ul-downloads`.

    A nested sub-category has the same markup, so depth is tracked. Each
    category comes with the `start`/`end` offsets of its own subtree in `html`,
    which scope `categoria_archivos` to one category.
    """
    root_m = ROOT_UL_RE.search(html)
    if root_m is None:
        return []
    start = root_m.end()

    # depth=1 inside the root <ul>; a top-level header is one seen at depth 1,
    # that is, not inside any category's own child <ul>.
    events: list[tuple[int, str, Any]] = []
    depth = 1
    for tm in UL_TOKEN_RE.finditer(html, start):
        if tm.group().startswith("</ul"):
            events.append((tm.start(), "close", tm.end()))
        else:
            events.append((tm.start(), "open", None))
    for cm in CAT_HEADER_RE.finditer(html, start):
        events.append((cm.start(), "cat", cm))
    events.sort(key=lambda e: e[0])

    # A category can hold several sibling <ul> children (SGR's Reformas has one
    # <ul> per document), so it ends at the next top-level header or when the
    # root <ul> closes, not when depth first returns to 1.
    cats: list[dict[str, Any]] = []
    pending: dict[str, Any] | None = None
    for _, kind, extra in events:
        if kind == "open":
            depth += 1
        elif kind == "close":
            depth -= 1
            if depth == 0:
                if pending is not None:
                    pending["end"] = extra
                    cats.append(pending)
                    pending = None
                break
        elif kind == "cat" and depth == 1:
            if pending is not None:
                pending["end"] = extra.start()
                cats.append(pending)
            pending = {
                "id": extra.group("id"),
                "nombre": clean(extra.group("name")),
                "start": extra.start(),
                "end": len(html),
            }
    if pending is not None:
        cats.append(pending)
    return cats


def categoria_archivos(
    html: str,
    categoria: dict[str, Any],
    entry_re: re.Pattern[str],
    clean: Callable[[str], str],
    *,
    is_own_url: Callable[[str], bool] | None = None,
    label: str = "",
    unescape_url: bool = False,
) -> list[dict[str, Any]]:
    """The files in one top-level category's subtree.

    Each is tagged with the nearest preceding nested header as `subgrupo`, so a
    path three levels deep collapses to its innermost header. A file listed
    twice in the category is kept once. With `is_own_url`, a link on another
    domain is dropped and logged under `label`. `formato` is always
    "DESCONOCIDO": download.php carries no extension.
    """
    chunk_start, chunk_end = categoria["start"], categoria["end"]
    events: list[tuple[int, str, Any]] = []
    for cm in CAT_HEADER_RE.finditer(html, chunk_start, chunk_end):
        if cm.start() == chunk_start:
            continue  # the category's own header, not a nested sub-category
        events.append((cm.start(), "cat", clean(cm.group("name"))))
    for em in entry_re.finditer(html, chunk_start, chunk_end):
        events.append((em.start(), "entry", em))
    events.sort(key=lambda e: e[0])

    archivos: list[dict[str, Any]] = []
    seen: set[str] = set()
    subgrupo: str | None = None
    for _, kind, data in events:
        if kind == "cat":
            subgrupo = data
            continue
        entry_id = data.group("id")
        if entry_id in seen:
            continue
        seen.add(entry_id)
        url = unescape(data.group("url")) if unescape_url else data.group("url")
        if is_own_url is not None and not is_own_url(url):
            logger.warning("%s: descartado link con dominio inesperado (%s).", label, url)
            continue
        archivos.append(
            {
                "id": entry_id,
                "subgrupo": subgrupo,
                "titulo": clean(data.group("label")),
                "url": url,
                "formato": "DESCONOCIDO",
            }
        )
    return archivos
