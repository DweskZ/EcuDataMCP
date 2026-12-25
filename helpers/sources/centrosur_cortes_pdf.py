"""Turn Centrosur's scheduled power-cut PDFs into rows: time block ×
province × canton × zone × sectors. See docs/RESEARCH.md § Trigésimo
cuarta pasada.

The archive is small (26 files, 3 of them identical copies) and comes in
several designs, but every PDF with text draws its table's borders, so rows
and columns are read from those borders (checked on every file, 2026-12-25):

- **Tables (Oct-Dec 2023):** PROVINCIA / CANTÓN / ÁREA or ZONA DE CORTE /
  SECTORES, one time block per file. The 27 October ones merge province and
  canton cells over several rows; two of them are landscape pages stored as
  portrait + `/Rotate 90`, turned back to reading orientation here.
- **Infographic (Apr 2024):** very tall pages with several time sections
  stacked vertically, each with its own CANTÓN / ZONA DE CORTE / SECTORES
  table and its time block in large type above it.
- **EEQ's own PDF (`DESCONEXION-30-31-01-1`):** Quito's substations,
  uploaded to Centrosur's media library by mistake; parsed with the EEQ
  parser and flagged.
- **Image-only (Sep 2024, 22 MB):** no text layer at all; would need OCR,
  which this project doesn't do. Reported, not parsed.

An earlier version guessed rows from the spacing of the text. Checked by hand
on the April files, 5 of 30 and 7 of 30 of the rows it gave without a note
were wrong (merged rows, cut zones). So there is no such fallback: a file
whose borders do not account for its text returns no rows and says why.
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
Edge = tuple[float, float, float]  # position, start, end

# 15 Dec 2023 prints the table itself at 18-21 pt; dates and times start at 27.
_TIME_FONT_MIN = 21.5
_CID_RE = re.compile(r"\x00([\x04-\x5d])")
_LIGATURES = {"\ufb01", "\ufb02"}  # drawn with a code the operands do not show
_FECHA_RE = re.compile(
    r"^(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|de [a-z]+ del? 20)",
    re.IGNORECASE,
)
_DIA_RE = re.compile(r"[^\W\d]+ \d{1,2} de [a-z]+", re.IGNORECASE)
_FOOTER_RE = re.compile(r"NOTA IMPORTANTE|Estos horarios y sectores|que depender", re.IGNORECASE)
_PAINT_OPS = {b"n", b"f", b"F", b"f*", b"S", b"s", b"B", b"B*", b"b", b"b*"}
_MIN_LINE = 3.0  # rows and columns are wider apart; gaps between boxes are not
_MIN_COLUMN = 15.0
# Above this share of doubtful rows or unplaced text, the borders were not
# understood and the rows are not returned / are returned with a warning.
_MAX_DUDOSO = 0.05
_MAX_CON_NOTA = 0.25
_ANCHOS = {3: ("canton", "zona", "sectores"), 4: ("provincia", "canton", "zona", "sectores")}

AVISO = (
    "Lectura poco confiable de este PDF ({motivo}): cantones, sectores u horas pueden estar "
    "fuera de lugar incluso en filas sin nota, y pueden faltar filas. Confirma en el PDF "
    "original: {url}"
)
_MOTIVO_ILEGIBLE = (
    "No se devuelven filas: las líneas de la tabla de este PDF no se reconocen bien ({motivo}) y "
    "las filas saldrían mezcladas. Consulta el PDF original; no significa que no hubo cortes."
)

# The PDFs name some cantons by their seat, not the canton.
_CANTON_ALIASES = {
    "MENDEZ": "Santiago",
    "SANTIAGO DE MENDEZ": "Santiago",
    "LIMON": "Limon Indanza",
    "MACAS": "Morona",
    "LA TROCAL": "La Troncal",  # the PDFs' own typos
    "TIWINTSA": "Tiwintza",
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
                # The same font numbers its letters 29 below their ASCII code.
                part = _CID_RE.sub(lambda m: chr(ord(m[1]) + 29), part)
            if isinstance(part, str):
                chars.extend((ch, x, y) for ch in part if not ch.isspace())

    page.extract_text(visitor_text=visit, visitor_operand_before=operand)
    return _with_words(out, chars)


def _with_words(chunks: list[Chunk], chars: list[tuple[str, float, float]]) -> list[Chunk]:
    """Give each chunk the position of each of its words.

    pypdf sometimes returns a whole table row (canton, zone and sectors) as
    one chunk placed at the row's left edge. The drawing operands keep the
    real position of every piece, so they are matched to the chunks character
    by character. Accented letters of a two-byte font can come out different,
    but if more than that differs no positions are attached, rather than
    wrong ones.
    """
    texto = [ch for c in chunks for ch in c[3] if not ch.isspace() and ch not in _LIGATURES]
    iguales = sum(a == b[0] for a, b in zip(texto, chars))
    if len(texto) != len(chars) or iguales < 0.95 * len(texto):
        return chunks
    out: list[Chunk] = []
    pos = 0
    for x, y, size, text, _ in chunks:
        words = []
        for word in text.split():
            words.append((*chars[min(pos, len(chars) - 1)][1:], word))
            pos += sum(ch not in _LIGATURES for ch in word)
        out.append((x, y, size, text, tuple(words)))
    return out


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


def _join(chunks: list[Chunk]) -> str:
    return re.sub(r"\s+", " ", " ".join(c[3] for c in chunks)).strip()


def _rulings(page: Any) -> tuple[list[Edge], list[Edge]]:
    """The table's horizontal (y, x0, x1) and vertical (x, y0, y1) lines, in
    the same coordinates as _chunks. Cells are drawn as boxes, thin boxes or
    strokes depending on the file; all three reduce to lines."""
    segments: list[tuple[float, float, float, float]] = []
    path: list[tuple[float, float, float, float]] = []
    start = (0.0, 0.0)
    rotated = page.rotation == 90
    width = float(page.mediabox.height if rotated else page.mediabox.width)

    def visit(op: bytes, args: Any, cm: list[float], _tm: list[float]) -> None:
        nonlocal start
        if op in _PAINT_OPS:
            # A path ended without painting is a clipping box, not a line.
            if op != b"n":
                segments.extend(path)
            path.clear()
        if op not in (b"re", b"m", b"l"):
            return
        a = [float(v) for v in args]
        x, y = a[0] * cm[0] + cm[4], a[1] * cm[3] + cm[5]
        if op == b"re":
            x2, y2 = x + a[2] * cm[0], y + a[3] * cm[3]
            path.extend([(x, y, x2, y), (x, y2, x2, y2), (x, y, x, y2), (x2, y, x2, y2)])
            return
        if op == b"l":
            path.append((*start, x, y))
        start = (x, y)

    page.extract_text(visitor_operand_before=visit)
    horizontal: list[Edge] = []
    vertical: list[Edge] = []
    for x0, y0, x1, y1 in segments:
        if rotated:
            x0, y0, x1, y1 = y0, -x0, y1, -x1
        # Page-wide bands are the design's background, not the table.
        if min(x0, x1) < 0.015 * width or max(x0, x1) > 0.995 * width:
            continue
        if abs(y0 - y1) < 0.5 and abs(x0 - x1) >= _MIN_COLUMN:
            horizontal.append((y0, min(x0, x1), max(x0, x1)))
        elif abs(x0 - x1) < 0.5 and abs(y0 - y1) >= _MIN_LINE:
            vertical.append((x0, min(y0, y1), max(y0, y1)))
    return horizontal, vertical


def _cells(horizontal: list[Edge], vertical: list[Edge]) -> list[list[tuple[float, ...]]]:
    """Every table row as its cells (x0, x1, y0, y1), left to right. A cell
    merged over several rows is repeated in each of them."""

    def limits(x: float, y: float) -> tuple[float, float] | None:
        ys = [e[0] for e in horizontal if e[1] <= x <= e[2]]
        lo = max((v for v in ys if v <= y), default=None)
        hi = min((v for v in ys if v > y), default=None)
        return None if lo is None or hi is None else (lo, hi)

    rows: dict[tuple[float, float], list[tuple[float, ...]]] = {}
    for lo, hi in pairwise(sorted({round(e[0], 1) for e in horizontal})):
        if hi - lo < _MIN_LINE:
            continue
        mid = (lo + hi) / 2
        xs: list[float] = []
        for x in sorted(e[0] for e in vertical if e[1] <= mid <= e[2]):
            if not xs or x - xs[-1] >= _MIN_COLUMN:
                xs.append(x)
            elif len(xs) > 1 or x - xs[-1] < _MIN_LINE:
                xs[-1] = x  # far side of the gap between two boxes
        cells = []
        for x0, x1 in pairwise(xs):
            span = limits((x0 + x1) / 2, mid)
            if span and span[1] - span[0] >= _MIN_LINE:
                cells.append((x0, x1, *span))
        if len(cells) in _ANCHOS:
            rows.setdefault(cells[-1][2:], cells)
    return [rows[k] for k in sorted(rows, reverse=True)]


def _canton(texto: str) -> tuple[str | None, str | None]:
    """(canton, province) of a CANTÓN cell. "SUCUA Y LOGROÑO" names two: both
    are returned, in the PDF's order. None when any part is not a canton."""
    cantones = _places()[1]
    partes = [t for t in re.split(r"\s*(?:,|/|\bY\b)\s*", _strip(texto).upper()) if t]
    # A narrow cell breaks a name anywhere ("GUALACE" over "O").
    juntos = {k.replace(" ", ""): v for k, v in cantones.items()}
    nombres = [juntos.get(t.replace(" ", "")) for t in partes]
    if not nombres or None in nombres:
        return None, None
    provincias = {_provincia_de()[n] for n in nombres if n}
    provincia = provincias.pop() if len(provincias) == 1 else None
    return ", ".join(n for n in nombres if n), provincia


def _parse_page(raw_chunks: list[Chunk], horizontal: list[Edge], vertical: list[Edge]) -> dict:
    """Rows of one page, plus how much of its text no cell accounts for."""
    chunks = _assemble(raw_chunks)
    horas = [
        (c[1], parse_horario(c[3]))
        for c in chunks
        if c[2] >= _TIME_FONT_MIN and parse_horario(c[3])
    ]
    cells = _cells(horizontal, vertical)
    words = [
        (*w, c[2])
        for c in raw_chunks
        if c[2] < _TIME_FONT_MIN and not _FOOTER_RE.search(c[3])
        for w in (c[4] or ((c[0], c[1], c[3]),))
    ]

    usadas: set[int] = set()
    desbordes = 0

    def text(cell: tuple[float, ...]) -> str:
        nonlocal desbordes
        x0, x1, y0, y1 = cell
        # Letters may start a hair left of the border, and a full cell's last
        # baseline can sit just under it: use the middle of the letters.
        inside = [w for w in words if x0 - 1.5 <= w[0] < x1 - 1.5 and y0 < w[1] + 0.3 * w[3] < y1]
        usadas.update(id(w) for w in inside)
        # Words drawn as one run share its start: a run too long for the cell
        # holds the next cell's words too, and they cannot be told apart.
        largos: dict[tuple[float, float], float] = {}
        for x, y, palabra, size in inside:
            largos[x, y] = largos.get((x, y), x) + (len(palabra) + 1) * 0.5 * size
        desbordes += any(fin > x1 + 15 for fin in largos.values())
        return _join(_reading_order([(w[0], w[1], 0.0, w[2], ()) for w in inside]))

    # 17 April prints each section's own dates in small type by its time.
    fechas_seccion: dict[float, list[str]] = {}
    del_encabezado: set[tuple[float, float]] = set()
    for c in raw_chunks:
        cerca = [y for y, _ in horas if abs(y - c[1]) < 45]
        if cerca and c[2] < _TIME_FONT_MIN and _FECHA_RE.match(c[3]):
            fechas_seccion.setdefault(cerca[0], []).extend(_DIA_RE.findall(c[3]))
            del_encabezado.update(w[:2] for w in c[4])

    filas = []
    con_fila = []
    tope = None
    for row in cells:
        antes = desbordes
        fila = dict(zip(_ANCHOS[len(row)], map(text, row)))
        if _strip(fila["sectores"]) in ("sectores", "sector"):
            continue
        # Boxes around banners and logos; a province in there is a real row.
        en_provincia = _strip(fila.get("provincia", "")).upper()
        if not (fila["canton"] or fila["zona"] or fila["sectores"]) and not any(
            p in en_provincia for p in _places()[0]
        ):
            continue
        y = row[-1][3]
        tope = y if tope is None else max(tope, y)
        # The time block level with or above the row's section.
        encima = [h for h in horas if h[0] > (row[-1][2] + y) / 2]
        y_hora, horario = min(encima) if encima else (0.0, [])
        canton, provincia = _canton(fila["canton"])
        notas = []
        if desbordes > antes:
            notas.append("El PDF junta el texto de varias celdas; puede estar en otra columna.")
        if canton is None:
            notas.append(f"Cantón no reconocido; el PDF dice «{fila['canton']}».")
        if not fila["sectores"] or not fila["zona"]:
            notas.append("El PDF deja en blanco la zona o los sectores de esta fila.")
        con_fila.append(row)
        filas.append(
            {
                "fecha_texto": " a ".join(dict.fromkeys(fechas_seccion.get(y_hora, []))),
                "horario": horario,
                "provincia": provincia,
                "canton": canton,
                "zona": fila["zona"] or None,
                "sectores": fila["sectores"],
                "nota": " ".join(notas) or None,
            }
        )
    # Anything below the first row belongs to some cell, except the headers
    # and logos of the sections below.
    sueltas = [
        w
        for w in words
        if id(w) not in usadas
        and w[:2] not in del_encabezado
        and tope is not None
        and w[1] < tope
        and not re.match(r"(?:PROVINCIA|CANT|ZONA|[ÁA]REA|DE$|CORTE|SECTOR)", w[2])
    ]
    # A text taller than its cell runs over the border: either row may own it.
    for x, y, palabra, size in sueltas:
        for fila, row in zip(filas, con_fila):
            if any(x0 <= x < x1 and y0 - size < y < y1 + size for x0, x1, y0, y1 in row):
                aviso = f"El PDF dibuja «{palabra}» sobre el borde de esta fila; puede ser suya."
                fila["nota"] = " ".join(filter(None, (fila["nota"], aviso)))
    fechas: list[str] = []
    for c in sorted(chunks, key=lambda c: -c[1]):
        t = re.sub(r"^Fecha:\s*", "", c[3])
        if c[2] >= _TIME_FONT_MIN and _FECHA_RE.match(t) and t not in fechas:
            fechas.append(t)
    return {
        "filas": filas,
        "fecha": " ".join(fechas),
        "palabras": len(words),
        "sueltas": len(sueltas),
        "sin_posicion": any(not c[4] for c in raw_chunks),
    }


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
        lines = [_rulings(page) for page in reader.pages]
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
    # A table that continues on the next page prints its time and date only once.
    horario: list[str] = []
    fecha = ""
    sueltas = palabras = 0
    problemas = []
    for n, (chunks, (horizontal, vertical)) in enumerate(zip(page_chunks, lines), 1):
        page = _parse_page(chunks, horizontal, vertical)
        fecha = page["fecha"] or fecha
        sueltas += page["sueltas"]
        palabras += page["palabras"]
        if page["sin_posicion"]:
            problemas.append(f"la página {n} no da la posición de cada palabra")
        if chunks and not page["filas"]:
            problemas.append(f"no se halló la tabla en la página {n}")
        for fila in page["filas"]:
            horario = fila["horario"] or horario
            propia = f"{fila['fecha_texto']} ({fecha})" if fila["fecha_texto"] else fecha
            filas.append({"pagina": n, **fila, "fecha_texto": propia, "horario": horario})
    if sueltas:
        problemas.append(f"{sueltas} de {palabras} palabras quedan fuera de las celdas")
    dudosas = sum(1 for f in filas if f["nota"])
    if dudosas > _MAX_DUDOSO * len(filas):
        problemas.append(f"{dudosas} de {len(filas)} filas con nota")

    motivo = "; ".join(problemas)
    # Two 27 October files draw a row's text as one run across its cells, so
    # words land in the wrong one, also in rows that look complete.
    ilegible = not filas or sueltas > _MAX_DUDOSO * palabras or dudosas > _MAX_CON_NOTA * len(filas)
    if ilegible:
        filas = []
    return {
        "paginas": n_pages,
        "formato": "ilegible" if ilegible else "tabla",
        "nota": (
            _MOTIVO_ILEGIBLE.format(motivo=motivo)
            if ilegible
            else f"{dudosas} fila(s) no se pudieron leer por completo; cada una lleva su nota."
            if dudosas
            else None
        ),
        "poco_confiable": motivo if motivo and not ilegible else None,
        "filas": filas,
        "filas_sin_horario": sum(1 for f in filas if not f["horario"]),
    }
