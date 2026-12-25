"""Turn Centrosur's scheduled power-cut PDFs into rows: time block ×
province × canton × zone × sectors. See docs/RESEARCH.md § Trigésimo
cuarta pasada.

The archive is small (8 files, 3 of them identical copies) but not
uniform. What each kind needs, confirmed on every file 2026-09-25:

- **Tables (Oct 2023, 3 files):** columns PROVINCIA / CANTÓN / ÁREA or ZONA
  DE CORTE / SECTORES, one time block per file in the header ("08:00 ‐
  12:00", "De 15:00 ‐ 18:00"). Two of them are landscape pages stored as
  portrait + `/Rotate 90`, so chunk coordinates are rotated back to reading
  orientation. Province and canton are sometimes merged cells spanning
  several rows, printed once.
- **Infographic (Apr 2024, 1 file uploaded 3 times):** a single very tall
  page with several time sections stacked vertically, each with its own
  CANTÓN / ZONA DE CORTE / SECTORES table.
- **EEQ's own PDF (`DESCONEXION-30-31-01-1`):** Quito's substations,
  uploaded to Centrosur's media library by mistake; parsed with the EEQ
  parser and flagged.
- **Image-only (Sep 2024, 22 MB):** no text layer at all; would need OCR,
  which this project doesn't do. Reported, not parsed.

Common approach: text on the right of the table whose lines are long and
comma-separated is sectors; everything left of it is row labels. Rows are
the sector runs separated by a blank line, or split between consecutive
zone labels when the grid is compact. Province/canton come from the
labels, matched against the national canton list; a label that is only a
province or canton name (a merged cell) applies to the rows it is
centered on.
"""

from __future__ import annotations

import io
import re
from functools import cache
from itertools import pairwise
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from helpers.geo_data import list_cantones, list_provincias
from helpers.sources.eeq_cortes_pdf import _MAX_PAGES, parse_horario
from helpers.sources.eeq_cortes_pdf import parse_pdf as parse_eeq_pdf
from helpers.text_utils import strip_accents as _strip

Word = tuple[float, float, str]  # x, y (up), text
# x, y (up), font size, text, and the words with their own positions (empty
# when they could not be recovered, see _with_words)
Chunk = tuple[float, float, float, str, tuple[Word, ...]]

_TIME_FONT_MIN = 18.0
_SECTOR_MIN_LEN = 30
# How far (pt) a label must run into the sectors column to be a merged row
# and not just a zone name whose estimated width is a little off.
_OVERRUN = 60.0
_NOTA_SIN_SECTORES = (
    "Texto de zona sin sectores reconocidos: puede ser una fila aparte o parte de la "
    "zona vecina; revisa el PDF."
)
_NOTA_SIN_UBICAR = (
    "El PDF junta cantón, zona y sectores de esta fila y no se pudieron separar; "
    "el texto completo está en sectores."
)
_HEADER_RE = re.compile(r"(PROVINCIA|CANT[OÓ]N).*SECTORES|SECTORES.*SUBESTACIONES", re.IGNORECASE)
_NOISE_RE = re.compile(
    r"^(Programaci|cortes del servicio|de energ|[ÁA]rea de concesi|Azuay, Ca|Fecha|"
    r"PROVINCIA|CANT[OÓ]N ZONA)",
    re.IGNORECASE,
)

# The PDFs name some cantons by their seat, not the canton.
_CANTON_ALIASES = {
    "MENDEZ": "Santiago",
    "LIMON": "Limon Indanza",
    "MACAS": "Morona",
}


@cache
def _places() -> tuple[dict[str, str], dict[str, str]]:
    """Accent-free uppercase names → display name, for the concession's
    provinces (Azuay, Cañar, Morona Santiago) and their cantons."""
    concession = {"01", "03", "14"}
    provincias = {
        _strip(p["nombre"]).upper(): p["nombre"]
        for p in list_provincias()
        if p["codigo"] in concession
    }
    cantones = {
        _strip(c["nombre"]).upper(): c["nombre"]
        for c in list_cantones()
        if c["provincia_codigo"] in concession
    }
    for alias, canton in _CANTON_ALIASES.items():
        cantones[alias] = canton
    return provincias, cantones


@cache
def _provincia_de() -> dict[str, str]:
    return {c["nombre"]: c["provincia"] for c in list_cantones()}


def _otras_provincias(zona: str, provincia: str | None) -> list[str]:
    """Concession provinces named inside a zone label, other than its own."""
    texto = f" {_strip(zona).upper()} "
    return [n for key, n in _places()[0].items() if f" {key} " in texto and n != provincia]


def _chunks(page: Any) -> list[Chunk]:
    """Positioned text in reading orientation, including pages stored
    rotated (text matrix [0, s, -s, 0, e, f] under /Rotate 90)."""
    out: list[Chunk] = []
    chars: list[tuple[str, float, float]] = []

    def position(cm: list[float], tm: list[float]) -> tuple[float, float]:
        if abs(tm[0]) < 1e-6 and tm[1] > 0:
            return tm[5], -tm[4]
        return tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5]

    def visit(text: str, cm: list[float], tm: list[float], _font: Any, size: float) -> None:
        text = text.strip()
        if not text:
            return
        x, y = position(cm, tm)
        scale = tm[1] if abs(tm[0]) < 1e-6 and tm[1] > 0 else tm[0] * cm[0]
        out.append((x, y, abs(scale * size), text, ()))

    def operand(op: bytes, args: Any, cm: list[float], tm: list[float]) -> None:
        if op not in (b"Tj", b"TJ") or not args:
            return
        x, y = position(cm, tm)
        for part in args[0] if op == b"TJ" else args[:1]:
            if isinstance(part, bytes):
                # The 2023 tables draw spaces and U+2010 hyphens with a
                # two-byte CID font; everything else is cp1252.
                part = part.replace(b"\x00\x03", b" ").decode("cp1252", errors="replace")
                part = part.replace("\x03r", "\u2010")
            if isinstance(part, str):
                chars.extend((ch, x, y) for ch in part if not ch.isspace())

    page.extract_text(visitor_text=visit, visitor_operand_before=operand)
    return _with_words(out, chars)


def _with_words(chunks: list[Chunk], chars: list[tuple[str, float, float]]) -> list[Chunk]:
    """Give each chunk the position of each of its words.

    pypdf sometimes returns a whole table row (canton, zone and sectors) as
    one chunk placed at the row's left edge. The drawing operands keep the
    real position of every piece, so they are matched to the chunks character
    by character. If the two streams differ (a font that is not cp1252), no
    positions are attached rather than wrong ones.
    """
    if [c for c, _, _ in chars] != [ch for c in chunks for ch in c[3] if not ch.isspace()]:
        return chunks
    out: list[Chunk] = []
    pos = 0
    for x, y, size, text, _ in chunks:
        words = []
        for word in text.split():
            words.append((chars[pos][1], chars[pos][2], word))
            pos += len(word)
        out.append((x, y, size, text, tuple(words)))
    return out


def _split_at(chunks: list[Chunk], split_x: float) -> tuple[list[Chunk], list[Chunk]]:
    """Cut chunks that cross the left edge of the sectors column into a label
    and a sectors part. Returns (chunks, unplaced): a chunk that clearly runs
    into the column but has no word positions cannot be cut."""
    out: list[Chunk] = []
    unplaced: list[Chunk] = []
    for c in chunks:
        x, _, size, text, words = c
        cut = next((i for i, w in enumerate(words) if w[0] >= split_x), len(words))
        if 0 < cut < len(words):
            for part in (words[:cut], words[cut:]):
                out.append((part[0][0], part[0][1], size, " ".join(w[2] for w in part), part))
        elif (
            not words
            and x < split_x
            and "," in text
            and x + len(text) * 0.45 * size > (split_x + _OVERRUN)
        ):
            unplaced.append(c)
        else:
            out.append(c)
    return out, unplaced


def _assemble(chunks: list[Chunk]) -> list[Chunk]:
    """Merge word-level chunks on the same baseline into line segments.
    Two of the tables emit one chunk per word; columns stay apart because
    the gap between them is far wider than a space. Widths are estimated
    (pypdf's visitor gives no glyph widths): ~0.55 em per character."""
    out: list[Chunk] = []
    for c in sorted(chunks, key=lambda c: (-round(c[1]), c[0])):
        if out:
            x, y, size, text, words = out[-1]
            end = x + len(text) * 0.55 * size
            if abs(y - c[1]) < 1.5 and c[0] > x and c[0] - end < 1.5 * max(size, c[2]):
                # Positions are only usable when both sides have them.
                both = words + c[4] if words and c[4] else ()
                out[-1] = (x, y, max(size, c[2]), f"{text} {c[3]}", both)
                continue
        out.append(c)
    return out


def _reading_order(chunks: list[Chunk]) -> list[Chunk]:
    """Top to bottom, and left to right within a line: pieces of one line can
    differ by a fraction of a point in y."""
    out: list[Chunk] = []
    line: list[Chunk] = []
    for c in sorted(chunks, key=lambda c: -c[1]):
        if line and line[0][1] - c[1] >= 1.5:
            out += sorted(line, key=lambda c: c[0])
            line = []
        line.append(c)
    return out + sorted(line, key=lambda c: c[0])


def _cut(lines: list[Chunk], upper: float, lower: float) -> float:
    """Where one row ends and the next starts between two zone-label
    centers: the widest gap between sector lines in that range (rows are
    only slightly farther apart than wrapped lines), else the midpoint."""
    between = [c[1] for c in lines if lower < c[1] < upper]
    ys = [upper, *between, lower]
    best = max(pairwise(ys), key=lambda ab: ab[0] - ab[1])
    return (best[0] + best[1]) / 2 if between else (upper + lower) / 2


def _join(chunks: list[Chunk]) -> str:
    return re.sub(r"\s+", " ", " ".join(c[3] for c in chunks)).strip()


def _split_place(label: str) -> tuple[str | None, str | None, str]:
    """ "AZUAY CUENCA GAPAL" → ("Azuay", "Cuenca", "GAPAL"). Longest names
    first so "MORONA SANTIAGO" wins over the canton "Morona"."""
    provincias, cantones = _places()
    words = label.split()
    provincia = canton = None
    for table, slot in ((provincias, "p"), (cantones, "c")):
        for n in range(min(3, len(words)), 0, -1):
            key = _strip(" ".join(words[:n])).upper()
            if key in table:
                if slot == "p":
                    provincia = table[key]
                else:
                    canton = table[key]
                words = words[n:]
                break
    return provincia, canton, " ".join(words)


def _parse_section(chunks: list[Chunk], horario: list[str], fecha: str) -> list[dict[str, Any]]:
    largas = [c for c in chunks if "," in c[3] and len(c[3]) >= _SECTOR_MIN_LEN]
    if not largas:
        return []
    # A long line that opens with a canton can be a whole joined row, which
    # starts in the label column: use those only when there is nothing else.
    long_lines = sorted(
        c[0] for c in [c for c in largas if _split_place(c[3])[:2] == (None, None)] or largas
    )

    # Left edge of the sectors column: where most long comma-separated
    # lines start, not the leftmost one — a zone label can contain a comma
    # too. Buckets of 20 pt absorb centered text's jitter.
    buckets: dict[int, int] = {}
    for x in long_lines:
        buckets[int(x // 20)] = buckets.get(int(x // 20), 0) + 1
    mode = max(buckets, key=lambda b: (buckets[b], -b))
    column_x = min(x for x in long_lines if x >= (mode - 1) * 20)
    split_x = column_x - 15
    # Cut at the column itself: the 15 pt margin would catch the last letters
    # of a wide zone name.
    chunks, unplaced = _split_at(chunks, column_x - 2)
    sectors = _reading_order([c for c in chunks if c[0] >= split_x])
    labels = [c for c in chunks if c[0] < split_x]
    if not sectors:
        return []

    gaps = [a[1] - b[1] for a, b in pairwise(sectors) if a[1] - b[1] > 2]
    pitch = min(gaps) if gaps else 9.0
    provincias, cantones = _places()

    # Labels that are only a province or canton name are merged cells.
    def only_place(c: Chunk) -> bool:
        key = _strip(c[3]).upper()
        return key in provincias or key in cantones

    span_labels = [c for c in labels if only_place(c)]
    left_x = min((c[0] for c in labels), default=0.0)
    row_labels = [c for c in labels if not only_place(c)]

    rows: list[list[Chunk]] = [[sectors[0]]]
    for a, b in pairwise(sectors):
        if a[1] - b[1] > pitch * 1.6:
            rows.append([])
        rows[-1].append(b)

    # Each label belongs to exactly one row: the one whose vertical span
    # contains it, else the nearest (zone labels are centered on tall rows).
    def distance(row: list[Chunk], y: float) -> float:
        top, bottom = row[0][1], row[-1][1]
        return 0.0 if bottom <= y <= top else min(abs(y - top), abs(y - bottom))

    by_row: list[list[Chunk]] = [[] for _ in rows]
    for c in row_labels:
        by_row[min(range(len(rows)), key=lambda i: distance(rows[i], c[1]))].append(c)

    # Merged province/canton cells are printed once, vertically centered on
    # the rows they span; spans are contiguous, so each boundary follows
    # from the previous one: center = (top + bottom) / 2. Computed per
    # column, since province and canton merge independently.
    table_top = rows[0][0][1] + pitch
    columns: dict[int, list[Chunk]] = {}
    for c in span_labels:
        columns.setdefault(int(c[0] // 40), []).append(c)
    spans: list[tuple[float, float, Chunk]] = []  # top, bottom, label
    for col in columns.values():
        col.sort(key=lambda c: -c[1])
        start = table_top
        for i, c in enumerate(col):
            end = 2 * c[1] - start
            nxt = col[i + 1][1] if i + 1 < len(col) else None
            if end > c[1] or (nxt is not None and end <= nxt):
                end = (c[1] + nxt) / 2 if nxt is not None else float("-inf")
            spans.append((start, end, c))
            start = end

    def spanning(y: float) -> tuple[str | None, str | None, float | None]:
        provincia = canton = None
        canton_y = None
        for top, bottom, label in spans:
            if bottom < y <= top:
                key = _strip(label[3]).upper()
                if key in cantones and canton is None:
                    canton, canton_y = cantones[key], label[1]
                elif key in provincias:
                    provincia = provincia or provincias[key]
        return provincia, canton, canton_y

    out: list[dict[str, Any]] = []
    for row, row_own in zip(rows, by_row):
        mine = sorted(row_own, key=lambda c: -c[1])

        # Compact grid: several zone labels inside one gapless run of
        # sectors. Zone labels wrapped over lines sit closer than a row.
        groups: list[list[Chunk]] = []
        for c in mine:
            if groups and groups[-1][-1][1] - c[1] <= pitch * 1.2:
                groups[-1].append(c)
            else:
                groups.append([c])
        if len(groups) <= 1:
            parts = [(groups[0] if groups else [], row)]
        else:
            anchors = [(g[0][1] + g[-1][1]) / 2 for g in groups]
            cuts = [_cut(row, a, b) for a, b in pairwise(anchors)]
            split: list[list[Chunk]] = [[] for _ in groups]
            for c in row:
                split[sum(1 for cut in cuts if c[1] < cut)].append(c)
            parts = list(zip(groups, split))

        for group, lines in parts:
            # Only labels starting in the leftmost label column carry a
            # province/canton prefix; in the zone column a leading place
            # name is part of the zone ("GUALACEO CENTRO").
            if group and group[0][0] <= left_x + 40:
                provincia, canton, zona = _split_place(_join(group))
            else:
                provincia, canton, zona = None, None, _join(group)
            if not lines:
                # The zone is in the PDF: say its sectors were not recognized
                # instead of dropping it, which reads as "no cut there".
                out.append(
                    {
                        "fecha_texto": fecha,
                        "horario": horario,
                        "provincia": _provincia_de().get(canton, provincia)
                        if canton
                        else provincia,
                        "canton": canton,
                        "canton_inferido": False,
                        "zona": zona or None,
                        "sectores": "",
                        "nota": _NOTA_SIN_SECTORES,
                    }
                )
                continue
            span_provincia, span_canton, span_y = spanning((lines[0][1] + lines[-1][1]) / 2)

            # A canton read from the row's own label is reliable; one taken
            # from a merged cell is an estimate that can be off (cells aren't
            # always centered exactly, and spans can cross pages: Cuenca zones
            # came out as El Tambo). It goes in `nota`, never in `canton`.
            # A canton cell level with this row's own lines is the row's own.
            inferido = (
                canton is None
                and span_canton is not None
                and not (lines[-1][1] - pitch <= span_y <= lines[0][1] + pitch)
            )
            nota = None
            if inferido:
                nota = (
                    "Cantón sin confirmar: la celda combinada más cercana dice "
                    f"{span_canton}; revisa el PDF."
                )
                span_provincia = None
            else:
                canton = canton or span_canton
                # Rows set too close together come out as one ("LA TRONCAL"
                # with "SUCUA / MORONA SANTIAGO"): no single canton is right.
                otras = _otras_provincias(zona, _provincia_de().get(canton)) if canton else []
                if otras:
                    nota = (
                        f"El PDF junta filas de {canton} y de {', '.join(otras)} y no se "
                        "pudieron separar; revisa el PDF."
                    )
                    provincia = canton = span_provincia = None

            # The canton decides the province when known: merged province
            # cells are the least reliable label on the page.
            if canton is not None:
                provincia = _provincia_de().get(canton, provincia)
            provincia = provincia or span_provincia
            out.append(
                {
                    "fecha_texto": fecha,
                    "horario": horario,
                    "provincia": provincia,
                    "canton": canton,
                    "canton_inferido": inferido,
                    "zona": zona or None,
                    "sectores": _join(lines),
                    "nota": nota,
                }
            )
    out.extend(
        {
            "fecha_texto": fecha,
            "horario": horario,
            "provincia": None,
            "canton": None,
            "canton_inferido": False,
            "zona": None,
            "sectores": c[3],
            "nota": _NOTA_SIN_UBICAR,
        }
        for c in unplaced
    )
    return out


def parse_page(page: Any) -> list[dict[str, Any]]:
    return _parse_page_chunks(_chunks(page))


def _parse_page_chunks(raw_chunks: list[Chunk]) -> list[dict[str, Any]]:
    """parse_page on text already extracted with _chunks, so parse_pdf
    extracts each page exactly once."""
    chunks = _assemble(raw_chunks)
    time_labels = sorted(
        (c for c in chunks if c[2] >= _TIME_FONT_MIN and parse_horario(c[3])),
        key=lambda c: -c[1],
    )
    header = next((c for c in chunks if _HEADER_RE.search(c[3])), None)
    fecha_chunks = [
        c
        for c in chunks
        if c[2] >= _TIME_FONT_MIN
        and not parse_horario(c[3])
        and not _NOISE_RE.match(c[3])
        and not re.fullmatch(r"(Programación|Azuay|De)", c[3])
        and (header is None or c[1] > header[1])
    ]
    fecha = _join(sorted(fecha_chunks, key=lambda c: (-round(c[1]), c[0])))
    fecha = re.sub(r"^Fecha:\s*", "", fecha)
    body = [
        c
        for c in chunks
        if c[2] < _TIME_FONT_MIN
        and not _NOISE_RE.match(c[3])
        and not _HEADER_RE.search(c[3])
        and (header is None or c[1] < header[1])
    ]

    # Several time sections stacked on one page (the Apr 2024 infographic):
    # each owns the body text below it, down to the next time label. The
    # time label sits level with its section's top, on the right.
    if len(time_labels) > 1:
        out = []
        for i, t in enumerate(time_labels):
            floor = time_labels[i + 1][1] if i + 1 < len(time_labels) else float("-inf")
            section = [c for c in chunks if c[2] < _TIME_FONT_MIN and floor < c[1] < t[1]]
            section = [
                c for c in section if not _NOISE_RE.match(c[3]) and not _HEADER_RE.search(c[3])
            ]
            out.extend(_parse_section(section, parse_horario(t[3]), fecha))
        return out

    horario = parse_horario(time_labels[0][3]) if time_labels else []
    return _parse_section(body, horario, fecha)


def parse_pdf(raw: bytes) -> dict[str, Any]:
    # Extract every page once, up front: the text-layer check, the EEQ
    # detection and the row parser all work off these positioned chunks.
    try:
        reader = PdfReader(io.BytesIO(raw))
        n_pages = len(reader.pages)
        if n_pages > _MAX_PAGES:
            raise ValueError(
                f"el PDF tiene {n_pages} páginas; el máximo procesable es {_MAX_PAGES}"
            )
        page_chunks = [_chunks(page) for page in reader.pages]
    except PdfReadError as exc:
        raise ValueError(f"el PDF no se pudo leer ({exc})") from exc
    first_text = " ".join(c[3] for c in page_chunks[0]) if page_chunks else ""

    if "Subestaciones" in first_text:
        eeq = parse_eeq_pdf(raw)
        return {
            "paginas": eeq["paginas"],
            "formato": "eeq",
            "nota": (
                "Este PDF es de la Empresa Eléctrica Quito (subestaciones de "
                "Quito), publicado por error en el sitio de Centrosur."
            ),
            "filas": eeq["filas"],
            "filas_sin_horario": eeq["filas_sin_horario"],
        }

    if not any(page_chunks):
        return {
            "paginas": n_pages,
            "formato": "imagen",
            "nota": (
                "El PDF no tiene capa de texto (solo imágenes escaneadas); "
                "extraer sus horarios requeriría OCR."
            ),
            "filas": [],
            "filas_sin_horario": 0,
        }

    filas: list[dict[str, Any]] = []
    for n, raw_chunks in enumerate(page_chunks, 1):
        for fila in _parse_page_chunks(raw_chunks):
            filas.append({"pagina": n, **fila})

    # Tables spanning pages print the time block only on their first page,
    # so an unlabelled page belongs to the nearest preceding labelled one:
    # carry the last horario/fecha seen forward in page order. A page
    # before any labelled one falls back to the first label in the file.
    horario = next((f["horario"] for f in filas if f["horario"]), [])
    fecha = next((f["fecha_texto"] for f in filas if f["fecha_texto"]), "")
    for f in filas:
        horario = f["horario"] or horario
        fecha = f["fecha_texto"] or fecha
        f["horario"] = horario
        f["fecha_texto"] = fecha

    return {
        "paginas": n_pages,
        "formato": "tabla",
        "nota": (
            f"{dudosas} fila(s) no se pudieron ubicar por completo; cada una lleva su nota."
            if (dudosas := sum(1 for f in filas if f.get("nota")))
            else None
        ),
        "filas": filas,
        "filas_sin_horario": sum(1 for f in filas if not f["horario"]),
    }
