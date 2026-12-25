"""Turn EEASA's 2024 crisis schedules (Tungurahua, Pastaza and Morona
Santiago, Napo) into rows: canton × parish × feeder × sectors × time blocks.

Checked on the 21 files in eeasa_cortes_client.py. Every page is a fully
ruled table whose header row repeats, so cells are read from the ruling lines
instead of guessed from text spacing. What varies:

- April 16 and 18 have no ALIMENTADOR column.
- April 17-18 (Pastaza) and both April 30 files print one time block per
  section in large type above the table; pages without one continue the
  section before. All other files have one column per day, with the blocks
  in the cells.
- Canton or parish cells can be merged over several rows, so each column is
  cut by its own rulings.

Days with the same blocks are returned as one row ("Viernes 22, Sábado 23").
"""

from __future__ import annotations

import io
import re
from functools import cache
from itertools import pairwise
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from helpers.geo_data import list_cantones
from helpers.sources.centrosur_cortes_pdf import Chunk, _chunks, _reading_order
from helpers.sources.eeq_cortes_pdf import _MAX_PAGES, parse_horario
from helpers.text_utils import strip_accents as _strip

Edge = tuple[float, float, float]  # y, x start, x end
Column = tuple[str, float, float]  # name, x start, x end

_COLUMNAS = {
    "canton": "canton",
    "parroquias": "parroquia",
    "alimentador": "alimentador",
    "sectores": "sectores",
}
_MIN_RULE = 30.0  # shorter strokes are logos and the ministry's seal
_MAX_CELL = 600.0  # wider boxes are the whole header row or a section banner
_TOL = 2.0
_FOOTER_Y = 37.0  # logos and the CENACE notice
_BANNER_X = 560.0
_INDUSTRIALES = "SECTORES INDUSTRIALES"
_HORA_RE = re.compile(r"\d{1,2}:\d{2}")


def _rulings(page: Any) -> tuple[list[Edge], list[tuple[float, float, float, float]]]:
    """Horizontal rules and filled boxes (x0, y0, x1, y1) in page points."""
    edges: list[Edge] = []
    boxes: list[tuple[float, float, float, float]] = []
    start: tuple[float, float] | None = None

    def visit(op: bytes, args: Any, cm: list[float], _tm: list[float]) -> None:
        nonlocal start
        if op not in (b"re", b"m", b"l"):
            return
        a = [float(v) for v in args]
        x, y = a[0] * cm[0] + cm[4], a[1] * cm[3] + cm[5]
        if op == b"re":
            x2, y2 = x + a[2] * cm[0], y + a[3] * cm[3]
            x0, x1, y0, y1 = min(x, x2), max(x, x2), min(y, y2), max(y, y2)
            if x1 - x0 >= _MIN_RULE:
                edges.extend([(y0, x0, x1), (y1, x0, x1)])
                boxes.append((x0, y0, x1, y1))
            return
        if op == b"l" and start and abs(start[1] - y) < 0.5 and abs(start[0] - x) >= _MIN_RULE:
            edges.append((y, min(start[0], x), max(start[0], x)))
        start = (x, y)

    page.extract_text(visitor_operand_before=visit)
    return edges, boxes


def _text(chunks: list[Chunk]) -> str:
    return re.sub(r"\s+", " ", " ".join(c[3] for c in _reading_order(chunks))).strip()


def _horario(texto: str) -> list[str]:
    # One file draws some figures apart ("1 2 :00"); minutes always have two
    # digits, so the blocks still separate without any space.
    return parse_horario(re.sub(r"\s+", "", texto))


def sin_guion(texto: str) -> str:
    """Rejoin words the PDF hyphenates across lines ("AMBA - TO")."""
    return re.sub(r"\s*-\s+", "", texto)


@cache
def _cantones() -> tuple[str, ...]:
    """Cantons of EEASA's provinces (Tungurahua, Napo, Pastaza, Morona Santiago)."""
    return tuple(
        _strip(c["nombre"])
        for c in list_cantones()
        if c["provincia_codigo"] in {"14", "15", "16", "18"}
    )


def _canton(texto: str) -> str:
    # "AMBATO- CEVALLOS" uses the same hyphen between two cantons, so rejoin
    # only when that reveals a canton name the text did not have.
    unido = sin_guion(texto)
    antes, despues = _strip(texto), _strip(unido)
    return unido if any(c in despues and c not in antes for c in _cantones()) else texto


def _columns(
    header: list[Chunk],
    top: float,
    edges: list[Edge],
    boxes: list[tuple[float, float, float, float]],
    previous: list[Column],
) -> list[Column]:
    """Name and x range of each column. Pages without a header reuse the
    previous page's names."""
    rules = [e for e in edges if e[2] - e[1] < _MAX_CELL]
    lefts: list[float] = []
    for x in sorted(e[1] for e in rules):
        if not lefts or x - lefts[-1] > _MIN_RULE / 2:
            lefts.append(x)
    body = list(pairwise([*lefts, max(e[2] for e in rules)])) if rules else []

    columns = previous
    if header:
        cells = sorted(
            {
                (b[0], b[2])
                for b in boxes
                if b[1] < top < b[3] < b[1] + 40 and b[2] - b[0] < _MAX_CELL
            }
        )
        columns = []
        for x0, x1 in cells or body:
            name = _text([c for c in header if x0 - _TOL <= c[0] < x1 - _TOL])
            if name and not (columns and x0 < columns[-1][2] - _TOL):
                columns.append((_COLUMNAS.get(_strip(name), name), x0, x1))
    # The header can be drawn a few points off the body: prefer the body's own
    # edges when they are the same number of columns.
    if columns and len(body) == len(columns):
        columns = [(c[0], *xs) for c, xs in zip(columns, body)]
    return columns


def _parse_page(page: Any, previous: list[Column]) -> dict[str, Any]:
    chunks = _chunks(page)
    # The first page also carries the repeated header hidden under its banner:
    # the table's own header is the lowest one.
    # "CANTÓN" alone is not enough, sectors mention it too.
    sectores_y = [c[1] for c in chunks if _strip(c[3]) == "sectores"]
    headers = [
        c
        for c in chunks
        if _strip(c[3]) == "canton" and any(abs(c[1] - y) <= _TOL for y in sectores_y)
    ]
    top = min((c[1] for c in headers), default=float("inf"))
    edges, boxes = _rulings(page)
    edges = [e for e in edges if _FOOTER_Y < e[0] < top]
    header = [c for c in chunks if abs(c[1] - top) <= _TOL]
    body = [c for c in chunks if _FOOTER_Y < c[1] < top - _TOL]
    columns = _columns(header, top, edges, boxes, previous)

    # Right half of the banner: the date and, on some April files, the time
    # block. Only the first page of a section has one.
    banner = [
        c
        for c in chunks
        if c[0] > _BANNER_X and c[1] > top + 20 and all(abs(c[1] - h[1]) > _TOL for h in headers)
    ]
    # Cut at the year: one file hides other text behind the date box.
    fecha = re.sub(r"(20\d\d).*", r"\1", _text([c for c in banner if not _HORA_RE.search(c[3])]))
    # Printed once as "12:30  14:00", without the "a".
    horas = _HORA_RE.findall(_text(banner))
    horario = _horario("-".join(horas)) if len(horas) == 2 else []

    industrial = next((c[1] for c in chunks if c[3].startswith(_INDUSTRIALES)), None)

    # Each column's own horizontal rules, top to bottom.
    cuts: dict[str, list[float]] = {}
    for name, x0, x1 in columns:
        mid = (x0 + x1) / 2
        ys: list[float] = []
        for y in sorted((e[0] for e in edges if e[1] <= mid <= e[2]), reverse=True):
            if not ys or ys[-1] - y > _TOL:
                ys.append(y)
        cuts[name] = ys

    used: set[int] = set()
    filas = []
    for y1, y0 in pairwise(cuts.get("sectores", [])):
        cell: dict[str, Any] = {}
        leidos: list[int] = []
        for name, x0, x1 in columns:
            ys = cuts[name]
            hi = min((y for y in ys if y >= y1 - _TOL), default=y1)
            lo = max((y for y in ys if y <= y0 + _TOL), default=y0)
            inside = [c for c in body if x0 - _TOL <= c[0] < x1 - _TOL and lo < c[1] < hi]
            cell[name] = _text(inside)
            # A row without sectors is not returned, so its text stays loose.
            leidos.extend(id(c) for c in inside)
        if not cell["sectores"]:
            continue
        used.update(leidos)
        if not cell["sectores"].startswith(_INDUSTRIALES):
            cell["_industrial"] = industrial is not None and y1 <= industrial + _MIN_RULE
            filas.append(cell)
    return {
        "columns": columns,
        "fecha": fecha,
        "horario": horario,
        "horas_ilegibles": bool(horas) and not horario,
        "industrial": industrial is not None,
        "filas": filas,
        # Text in no cell means this page's table was misread.
        "sueltos": sum(1 for c in body if id(c) not in used),
    }


def _filas(cell: dict[str, Any], fecha: str, horario: list[str]) -> list[dict[str, Any]]:
    """One row per distinct set of time blocks in a table row."""
    base = {
        "canton": _canton(cell.get("canton", "")) or None,
        "parroquia": cell.get("parroquia") or None,
        "alimentador": cell.get("alimentador") or None,
        "sectores": cell["sectores"],
    }
    dias = [k for k in cell if k not in _COLUMNAS.values() and not k.startswith("_")]
    if not dias:
        return [{"fecha_texto": fecha, "horario": horario, **base, "nota": None}]
    grupos: dict[tuple[str, ...], list[str]] = {}
    ilegibles = []
    for dia in dias:
        bloques = tuple(_horario(cell[dia]))
        if bloques:
            grupos.setdefault(bloques, []).append(dia)
        elif cell[dia]:
            ilegibles.append(f"{dia}: {cell[dia]}")
    out = [
        {
            "fecha_texto": fecha if fecha.startswith(d[0]) else f"{', '.join(d)} ({fecha})",
            "horario": list(bloques),
            **base,
            "nota": None,
        }
        for bloques, d in grupos.items()
    ]
    if ilegibles:
        nota = f"Horario no reconocido en el PDF ({'; '.join(ilegibles)})."
        out.append({"fecha_texto": fecha, "horario": [], **base, "nota": nota})
    elif not out:
        nota = "El PDF deja en blanco el horario de esta fila en todos los días."
        out.append({"fecha_texto": fecha, "horario": [], **base, "nota": nota})
    return out


def parse_pdf(raw: bytes) -> dict[str, Any]:
    try:
        reader = PdfReader(io.BytesIO(raw))
        n_pages = len(reader.pages)
        if n_pages > _MAX_PAGES:
            raise ValueError(
                f"el PDF tiene {n_pages} páginas; el máximo procesable es {_MAX_PAGES}"
            )
        filas: list[dict[str, Any]] = []
        incompletas: list[int] = []
        columns: list[Column] = []
        fecha, horario, industrial = "", [], False
        for n, page in enumerate(reader.pages, 1):
            p = _parse_page(page, columns)
            columns = p["columns"]
            fecha = p["fecha"] or fecha
            if p["horario"] or p["horas_ilegibles"]:
                horario = p["horario"]
            if p["sueltos"]:
                incompletas.append(n)
            for cell in p["filas"]:
                # The industrial section closes the file.
                es_industrial = industrial or cell["_industrial"]
                for fila in _filas(cell, fecha, horario):
                    filas.append({"pagina": n, "sector_industrial": es_industrial, **fila})
            industrial = industrial or p["industrial"]
    except PdfReadError as exc:
        raise ValueError(f"el PDF no se pudo leer ({exc})") from exc
    if not filas:
        raise ValueError(
            "no se reconoció ninguna fila en el PDF (¿cambió el formato?); no significa que "
            "no haya cortes"
        )
    return {
        "paginas": n_pages,
        "nota": (
            f"Lectura parcial: hay texto fuera de la tabla reconocida en la(s) página(s) "
            f"{', '.join(map(str, incompletas))}; revisa el PDF."
            if incompletas
            else None
        ),
        "filas": filas,
        "filas_sin_horario": sum(1 for f in filas if not f["horario"]),
    }
