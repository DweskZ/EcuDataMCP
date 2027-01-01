"""Numbers and units as people write them, in Spanish or in English."""

from __future__ import annotations

import math
import re
from decimal import Decimal
from typing import Any, NamedTuple

from helpers.text_utils import strip_accents


class Numero(NamedTuple):
    valor: float
    precision: float  # the unit of the last digit written: 0.1 for "41,3"


_RANGO = re.compile(r"(?:[-\u2013\u2014]|a\b|y\b|al\b|hasta\b)\s*[-+$]?\d")
_NUMERO = re.compile(r"[-+]?\d[\d.,' ]*")
# "USD 1.234", "US$ 1.234", "$1.234"
_MONEDA = re.compile(r"^\s*(?:usd|us\$|\$)\s*", re.IGNORECASE)
# A scale word is not a licence to round: "2 millones" must not match 2,4 millones.
_TOLERANCIA_RELATIVA = 0.05


def _decimal(texto: str) -> Numero | None:
    try:
        numero = Decimal(texto)
    except ArithmeticError:
        return None
    exponente = numero.as_tuple().exponent
    return Numero(float(numero), 10.0 ** min(0, int(exponente)))


def _lecturas(texto: str) -> list[Numero]:
    """Every way to read a written number, the usual one in Ecuador first.

    "1.234" is 1234 there and 1,234 in English, and "1,234" the other way around.
    """
    texto = re.sub(r"[ ']", "", texto).rstrip(".,")
    marcas = [c for c in texto if c in ".,"]
    if not marcas:
        opciones = [texto]
    elif len(set(marcas)) == 2:
        decimal = marcas[-1]
        miles = "," if decimal == "." else "."
        opciones = [texto.replace(miles, "").replace(decimal, ".")]
    elif len(marcas) > 1:
        opciones = [texto.replace(marcas[0], "")]
    else:
        entero, _, resto = texto.partition(marcas[0])
        como_decimal = f"{entero}.{resto}"
        cifras = entero.lstrip("+-")
        if len(resto) == 3 and 1 <= len(cifras) <= 3 and not cifras.startswith("0"):
            opciones = [entero + resto, como_decimal]
            if marcas[0] == ",":
                opciones.reverse()
        else:
            opciones = [como_decimal]
    return [n for o in opciones if (n := _decimal(o)) is not None]


def leer_cita(valor: str | float, unidad: str = "") -> tuple[list[Numero], str]:
    """The readings of a cited number, and its unit with what was written next to it.

    "37.152 millones" is 37152 with the unit "millones"; "(1,2)" is negative.
    """
    if not isinstance(valor, str):
        return [n for n in (_decimal(repr(valor)),) if n], unidad
    texto = re.sub("[\u00a0\u2009\u202f]", " ", valor).replace("\N{MINUS SIGN}", "-").strip()
    if re.fullmatch(r"\([^()]+\)", texto):
        texto = f"-{texto[1:-1].strip()}"
    signo = "-" if texto.startswith("-") else ""
    sin_moneda = _MONEDA.sub("", texto.removeprefix("-"))
    moneda = "USD" if sin_moneda != texto.removeprefix("-") else ""
    m = _NUMERO.match(signo + sin_moneda)
    if m is None:
        return [], unidad
    resto = (signo + sin_moneda)[m.end() :].strip()
    # "41-42" or "2,3 a 2,5" are two figures: checking the first would pass both.
    if _RANGO.match(resto):
        return [], unidad
    return _lecturas(m[0]), " ".join(x for x in (resto, unidad, moneda) if x)


def _finito(valor: float | str) -> float | None:
    try:
        numero = float(valor)
    except OverflowError:
        return None
    return numero if math.isfinite(numero) else None


def leer_celda(valor: Any) -> float | None:
    """The number in a cell of a source, or None when the cell is not a number."""
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, (int, float)):
        return _finito(valor)
    texto = str(valor).replace("\u00a0", " ").strip()
    texto = _MONEDA.sub("", texto.removesuffix("%").strip())
    if not re.fullmatch(r"[-+]?(?:\d[\d.,]*|\d+(?:\.\d+)?[eE][-+]?\d+)", texto):
        return None
    if "e" in texto.lower() or re.fullmatch(r"[-+]?\d+(?:\.\d+)?", texto):
        return _finito(texto)  # a point in a source's cell is the decimal one
    lecturas = _lecturas(texto)
    return lecturas[0].valor if lecturas else None


_ESCALAS = (
    (re.compile(r"\bmil(?:es)?(?:\s+de)?\s+millones\b|\bmmm\b|\bbillions?\b"), 1e9),
    (re.compile(r"\bbillon(?:es)?\b|\btrillions?\b"), 1e12),
    (re.compile(r"\bmillon(?:es)?\b|\bmillions?\b|\bmill\b"), 1e6),
    # "por mil" and "por cada mil habitantes" are rates, not scales.
    (re.compile(r"(?<!\bpor )(?<!\bcada )(?<!\bper )\b(?:miles|mil|thousands?)\b"), 1e3),
)
_MM = re.compile(r"\bMM\b")
_MM_MONEDA = re.compile(r"\bmm\s*(?:de\s+)?(?:usd|us\$|\$|dolar)|(?:usd|us\$|\$)\s*mm\b")
_PORCENTAJE = re.compile(r"%|\bpp\b|\bpor ?ciento\b|porcent|\bpercent|\bpct\b")
# Units that are a quantity, so a percentage of them is another figure.
_NIVEL = re.compile(
    r"\busd\b|\$|dolar|\bindice\b|barril|puntos basicos|persona|habitante|\b[gmk]wh?\b|onza"
)


def escala(unidad: str | None) -> float:
    texto = strip_accents(unidad)
    factor = next((f for patron, f in _ESCALAS if patron.search(texto)), 1.0)
    # "MM" is millions; "mm" is millimetres unless a currency goes with it.
    if factor == 1.0 and (_MM.search(unidad or "") or _MM_MONEDA.search(texto)):
        return 1e6
    return factor


def es_porcentaje(unidad: str | None) -> bool:
    return bool(_PORCENTAJE.search(strip_accents(unidad)))


def es_nivel(unidad: str | None) -> bool:
    texto = strip_accents(unidad)
    return bool(_NIVEL.search(texto)) and not _PORCENTAJE.search(texto)


def igual(cita: Numero, publicado: float, factor: float = 1.0) -> bool:
    """Whether rounding the published value to the cited precision gives the citation.

    ``factor`` is the scale word of the citation: 37.152 with "millones" is
    compared in units, within half a million.
    """
    margen = cita.precision / 2
    if factor != 1.0:
        margen = min(margen, _TOLERANCIA_RELATIVA * abs(cita.valor))
    diferencia = abs(cita.valor * factor - publicado)
    return diferencia <= margen * abs(factor) + 1e-9 * max(1.0, abs(publicado))


def escribir(valor: float) -> str:
    """A number the way it is written in Ecuador: 37.151.991,8."""
    if abs(valor) >= 1000:
        texto = f"{valor:,.2f}"
    else:
        texto = f"{valor:.4g}" if abs(valor) < 1 else f"{valor:.6g}"
    if "." in texto and "e" not in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto.translate(str.maketrans(",.", ".,"))
