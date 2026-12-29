import io
import re
import tempfile
import time
from typing import IO, TYPE_CHECKING, Any
from unicodedata import normalize
from urllib.parse import urlsplit

import httpx

# download_bytes is format-agnostic (SSRF-guarded, TLS-fallback, size-capped)
# despite being exported by csv_reader.py -- every other non-tabular download
# in this project reuses it the same way.
from helpers.csv_reader import download_bytes, run_parser_off_loop, sniff_content_type
from helpers.remote_zip import read_pdf_member
from helpers.text_utils import strip_accents

if TYPE_CHECKING:
    from pypdf import PdfReader

MAX_PAGES_PER_CALL = 20
MAX_PDF_BYTES = 50 * 1024 * 1024
MAX_HITS = 30
# Below run_parser_off_loop's 60 s, so a long search returns what it found and
# where to go on: the 441-page IESS study of 2022 takes 50 to 100 s.
SEARCH_SECONDS = 45.0
_EXCERPT_MARGIN = 80
# pypdf keeps every object it reads; dropped at this interval during a search.
_CACHE_PAGES = 50

_PAGE_RANGE_RE = re.compile(r"(\d+)(?:-(\d+))?")

# Known-large/non-PDF formats seen in the wild pointed at this tool by
# mistake (survey microdata ZIPs, tabulados XLSX...) -- rejecting on
# extension avoids a download that pypdf would fail on anyway.
_NON_PDF_EXTENSIONS = (
    ".zip",
    ".tar.gz",
    ".tgz",
    ".rar",
    ".7z",
    ".xlsx",
    ".xls",
    ".csv",
    ".docx",
    ".doc",
)


def _parse_pages(
    pages: str, total_pages: int, limit: int = MAX_PAGES_PER_CALL
) -> tuple[list[int], bool]:
    """Parse a 1-indexed page spec ("3", "1-5", "1,4,9") into a sorted list
    of 0-indexed page numbers. Empty spec means "the whole document".
    Returns (selected, was_capped) -- was_capped is True when the spec (or
    the whole document) matched more than `limit` pages, so the
    caller can tell the model to ask again with a narrower range."""
    if not pages.strip():
        matched = list(range(total_pages))
    else:
        indices: set[int] = set()
        for part in pages.split(","):
            part = part.strip()
            if not part:
                continue
            match = _PAGE_RANGE_RE.fullmatch(part)
            if not match:
                raise ValueError(
                    f"Rango de páginas inválido: {part!r}. Usa formatos como "
                    "'3', '1-5' o '1,3,7' (1-indexado)."
                )
            start = int(match.group(1))
            end = int(match.group(2)) if match.group(2) else start
            if start < 1 or end < start:
                raise ValueError(f"Rango de páginas inválido: {part!r}.")
            # Clamp to the document: "1-99999999999" must not spin the loop.
            for p in range(start, min(end, total_pages) + 1):
                indices.add(p - 1)
        matched = sorted(indices)

    if total_pages and not matched:
        raise ValueError(
            f"El PDF tiene {total_pages} página(s) y pages={pages!r} no incluye ninguna de ellas."
        )

    return matched[:limit], len(matched) > limit


def _open_pdf(file: IO[bytes]) -> "PdfReader":
    """Open a PDF, or raise ValueError if it is corrupt or needs a password."""
    from pypdf import PasswordType, PdfReader
    from pypdf.errors import PdfReadError, PyPdfError

    try:
        reader = PdfReader(file)
    except PdfReadError as e:
        raise ValueError(
            "El archivo no se pudo leer como PDF: está corrupto o no es un PDF válido."
        ) from e

    if reader.is_encrypted:
        # Empty-password PDFs (encrypted only to restrict printing/editing,
        # not to hide content) still decrypt with "" -- try that before
        # giving up, same as most PDF viewers do transparently. is_encrypted
        # stays True after decrypting: only decrypt()'s result tells.
        try:
            opened = reader.decrypt("") != PasswordType.NOT_DECRYPTED
        except (PyPdfError, NotImplementedError):
            opened = False
        if not opened:
            raise ValueError("Este PDF está protegido con contraseña; no se puede leer sin ella.")
    return reader


def extract_text_from_bytes(raw: bytes, pages: str = "") -> dict[str, Any]:
    """`_extract_text` for a caller that already holds the PDF bytes, e.g. from
    a session-bound POST download with no stable URL."""
    return _extract_text(io.BytesIO(raw), pages)


def _page_text(page: Any, layout: bool) -> str:
    """Text of a page; with `layout`, spaces keep each column where it is printed.

    Plain extraction drops the empty cells of a table, which moves every later
    value of the row to the wrong column.
    """
    if not layout:
        return (page.extract_text() or "").strip()
    text = page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False) or ""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    # A margin shared by every line says nothing about the columns.
    margin = min((len(line) - len(line.lstrip()) for line in lines), default=0)
    return "\n".join(line[margin:] for line in lines)


def _extract_text(file: IO[bytes], pages: str, layout: bool = False) -> dict[str, Any]:
    """Text of the pages in `pages` (same spec as `read_pdf`)."""
    reader = _open_pdf(file)
    total_pages = len(reader.pages)
    if total_pages == 0:
        return {"total_pages": 0, "pages": [], "pages_capped": False}

    selected, pages_capped = _parse_pages(pages, total_pages)

    page_results = [
        {"page": idx + 1, "text": _page_text(reader.pages[idx], layout)} for idx in selected
    ]

    return {
        "total_pages": total_pages,
        "pages": page_results,
        "pages_capped": pages_capped,
    }


def _one_line(text: str) -> str:
    """Text on one line, with "fi" written as two letters.

    The font of the IESS 2022 IVM study yields "a`liados" and "`nal", so a
    search for "afiliados" found nothing in it.
    """
    text = re.sub(r"`(?=[^\W\d_])", "fi", text)
    # Marks that did not combine with a letter go, as they do in strip_accents:
    # both versions of a page then have the same length and positions match.
    return re.sub(r"[\u0300-\u036f]", "", normalize("NFKC", " ".join(text.split())))


def _find_text(file: IO[bytes], query: str, pages: str) -> dict[str, Any]:
    """Pages (all, or those in `pages`) where `query` appears, ignoring case,
    accents and line breaks. `next_pages` is the range left when the search
    stopped at MAX_HITS pages or SEARCH_SECONDS, else None.
    """
    reader = _open_pdf(file)
    total_pages = len(reader.pages)
    selected, _ = _parse_pages(pages, total_pages, limit=total_pages)
    needle = strip_accents(_one_line(query))
    deadline = time.monotonic() + SEARCH_SECONDS

    hits: list[dict[str, Any]] = []
    searched = without_text = 0
    for index in selected:
        if len(hits) == MAX_HITS or time.monotonic() > deadline:
            break
        text = _one_line(reader.pages[index].extract_text() or "")
        searched += 1
        if searched % _CACHE_PAGES == 0:
            reader.resolved_objects.clear()
        if not text:
            without_text += 1
        plain = strip_accents(text)
        at = plain.find(needle)
        if at >= 0:
            start, end = max(at - _EXCERPT_MARGIN, 0), at + len(needle) + _EXCERPT_MARGIN
            excerpt = ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")
            hits.append({"page": index + 1, "matches": plain.count(needle), "excerpt": excerpt})

    rest = selected[searched:]
    return {
        "total_pages": total_pages,
        "hits": hits,
        "pages_searched": searched,
        "pages_without_text": without_text,
        "next_pages": f"{rest[0] + 1}-{rest[-1] + 1}" if rest else None,
    }


async def read_pdf(
    url: str,
    pages: str = "",
    session: httpx.AsyncClient | None = None,
    query: str = "",
    member: str = "",
    layout: bool = False,
) -> dict[str, Any]:
    """Extract text from a PDF at `url`, or find the pages where `query` appears.

    `pages` is a 1-indexed range spec ("3", "1-5", "1,4,9"); empty means the
    whole document. Extraction is capped at MAX_PAGES_PER_CALL pages per call.
    `member` names the PDF inside the .zip at `url`; `layout` keeps table columns.
    """
    if member.strip():
        raw = await read_pdf_member(url, member, MAX_PDF_BYTES, session=session)
        if query.strip():
            return await run_parser_off_loop(_find_text, io.BytesIO(raw), query, pages)
        return await run_parser_off_loop(_extract_text, io.BytesIO(raw), pages, layout)

    path = urlsplit(url).path.lower()
    if path.endswith(_NON_PDF_EXTENSIONS):
        ext = path.rsplit(".", 1)[-1]
        raise ValueError(
            f"La URL termina en .{ext}, no en .pdf -- read_pdf solo lee PDFs. "
            "Si el archivo viene de un recurso CKAN, prueba download_resource "
            "o preview_resource_data; si es un PDF dentro de un .zip, pasa su nombre en "
            "member; si no, descárgalo directamente desde el enlace."
        )
    if not path.endswith(".pdf"):
        # No recognizable extension either way (e.g. a query-string-only
        # URL) -- same priority order as csv_reader's format detection:
        # URL extension first, Content-Type sniff only when that's
        # inconclusive, cheap because it only reads headers.
        content_type = await sniff_content_type(url, session=session)
        if content_type and "pdf" not in content_type.lower():
            raise ValueError(
                f"La URL no parece ser un PDF (Content-Type: {content_type}); "
                "read_pdf solo lee PDFs."
            )

    # On disk, not in memory: pypdf reads only the objects the pages need. The
    # system removes the file when it is closed, whatever happens in between;
    # closing it also stops a parser thread that outlived its time bound.
    with tempfile.TemporaryFile() as file:
        _, truncated = await download_bytes(
            url,
            session=session,
            max_bytes=MAX_PDF_BYTES,
            on_chunk=file.write,  # type: ignore[arg-type]
        )
        if truncated:
            # The xref table is at the end of the file: a cut PDF can't be parsed.
            raise ValueError(
                f"El archivo PDF supera el límite de {MAX_PDF_BYTES // 1024**2} MB de este "
                "tool y no se puede leer a medias. Descárgalo directamente desde el enlace."
            )
        # pypdf is synchronous and unbounded on a hostile PDF (deep content
        # streams); keep it off the event loop and under the shared time bound.
        if query.strip():
            return await run_parser_off_loop(_find_text, file, query, pages)
        return await run_parser_off_loop(_extract_text, file, pages, layout)
