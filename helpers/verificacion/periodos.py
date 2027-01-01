"""Reference periods, in every spelling the sources and the answers use."""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from helpers.text_utils import month_number, strip_accents


class Periodo(NamedTuple):
    anio: int
    tipo: str = "A"  # A(ño), S(emestre), T(rimestre), M(es) or D(ía)
    n: int = 0  # which semester, quarter or month; the month of a day
    dia: int = 0

    def __str__(self) -> str:
        if self.tipo == "A":
            return str(self.anio)
        if self.tipo == "M":
            return f"{self.anio}-{self.n:02d}"
        if self.tipo == "D":
            return f"{self.anio}-{self.n:02d}-{self.dia:02d}"
        return f"{self.anio}-{self.tipo}{self.n}"


_POR_ANIO = {"S": 2, "T": 4, "M": 12}
_ROMANOS = {"i": 1, "ii": 2, "iii": 3, "iv": 4}
_ANIO = r"(?P<a>(?:19|20)\d{2})"
_SEP = r"[\s\-/_.]*"
_TRIM = r"(?:trimestre|trim|t|q)"
_SEM = r"(?:semestre|sem|s)"
# A footnote pointer after the label: "2025 (p)", "2025*".
_MARCA = re.compile(r"\s*(?:\((?:\d{1,2}|p|e|r|sd|prev|prel\w*|provis\w*|proy\w*)\.?\)|\*+)\s*$")

_DIA = re.compile(rf"{_ANIO}-(?P<m>\d\d)-(?P<d>\d\d)(?:[t ].*)?")
_DIA_LATINO = re.compile(rf"(?P<d>\d\d?)/(?P<m>\d\d?)/{_ANIO}")
_MES = re.compile(rf"{_ANIO}[-/]?m?(?P<m>\d\d?)")
_MES_ANIO = re.compile(rf"(?P<m>\d\d?)[-/]{_ANIO}")
_MES_COMPACTO = re.compile(rf"{_ANIO}(?P<m>\d\d)")
_TRIMESTRES = (
    re.compile(rf"{_ANIO}{_SEP}{_TRIM}{_SEP}(?P<n>[1-4])"),
    re.compile(rf"{_ANIO}{_SEP}(?P<n>[1-4]){_SEP}(?:er|ro|do|to)?{_SEP}{_TRIM}"),
    re.compile(
        rf"(?P<n>[1-4])\s*(?:er|ro|do|to)?{_SEP}{_TRIM}{_SEP}(?:de{_SEP}|del{_SEP})?{_ANIO}"
    ),
    re.compile(rf"{_TRIM}{_SEP}(?P<n>[1-4]){_SEP}(?:de{_SEP})?{_ANIO}"),
    re.compile(rf"{_ANIO}{_SEP}(?P<r>iv|i{{1,3}})(?:{_SEP}{_TRIM})?"),
    re.compile(rf"(?P<r>iv|i{{1,3}})(?:{_SEP}{_TRIM})?{_SEP}(?:de{_SEP}|del{_SEP})?{_ANIO}"),
)
_SEMESTRES = (
    re.compile(rf"{_ANIO}{_SEP}{_SEM}{_SEP}(?P<n>[12])"),
    re.compile(rf"(?P<n>[12])\s*(?:er|do)?{_SEP}{_SEM}{_SEP}(?:de{_SEP}|del{_SEP})?{_ANIO}"),
)
_NOMBRE_ANIO = re.compile(r"(?P<mes>[a-z]{3,10})\.?[\s\-/_]*(?:de\s+|del\s+)?(?P<a>\d{4}|\d{2})")
_ANIO_NOMBRE = re.compile(rf"{_ANIO}[\s\-/_]*(?P<mes>[a-z]{{3,10}})\.?")
_DIA_NOMBRE = re.compile(
    rf"(?P<d>\d\d?)\s*(?:de\s+)?(?P<mes>[a-z]{{3,10}})\.?\s*(?:de\s+|del\s+)?{_ANIO}"
)


def _mes(anio: int, mes: int | None) -> Periodo | None:
    return Periodo(anio, "M", mes) if mes and 1 <= mes <= 12 else None


def _dia(anio: int, mes: int | None, dia: int) -> Periodo | None:
    if mes and 1 <= mes <= 12 and 1 <= dia <= 31:
        return Periodo(anio, "D", mes, dia)
    return None


def leer(valor: Any, *, compacto: bool = False) -> Periodo | None:
    """The period a label names, or None when the whole label is not one.

    ``compacto`` also reads "202611", which outside a period column is a number.
    """
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, float) and not valor.is_integer():
        return None
    texto = str(int(valor)) if isinstance(valor, (int, float)) else str(valor)
    # No label of a period is long, and the patterns below backtrack on a long one.
    if len(texto := " ".join(texto.split())) > 60:
        return None
    texto = _MARCA.sub("", strip_accents(texto).strip())
    if re.fullmatch(_ANIO, texto):
        return Periodo(int(texto))
    if compacto and (m := _MES_COMPACTO.fullmatch(texto)):
        return _mes(int(m["a"]), int(m["m"]))
    if texto.isdigit():
        return None
    for patron in (_DIA, _DIA_LATINO):
        if m := patron.fullmatch(texto):
            return _dia(int(m["a"]), int(m["m"]), int(m["d"]))
    for patron in (_MES, _MES_ANIO):
        if m := patron.fullmatch(texto):
            return _mes(int(m["a"]), int(m["m"]))
    for tipo, patrones in (("T", _TRIMESTRES), ("S", _SEMESTRES)):
        for patron in patrones:
            if m := patron.fullmatch(texto):
                grupos = m.groupdict()
                n = _ROMANOS[grupos["r"]] if grupos.get("r") else int(m["n"])
                return Periodo(int(m["a"]), tipo, n)
    if m := _DIA_NOMBRE.fullmatch(texto):
        return _dia(int(m["a"]), month_number(m["mes"]), int(m["d"]))
    if m := _ANIO_NOMBRE.fullmatch(texto):
        return _mes(int(m["a"]), month_number(m["mes"]))
    if m := _NOMBRE_ANIO.fullmatch(texto):
        anio = int(m["a"])
        if anio < 100:  # "dic-07" in INEC's tables
            anio += 2000 if anio < 70 else 1900
        return _mes(anio, month_number(m["mes"]))
    return None


def con_frecuencia(periodo: Periodo | None, frecuencia: str) -> Periodo | None:
    """A date read as the month, quarter or year it stands for.

    BCE's daily files date a monthly figure "2026-11-01" or "2026-11-27" and a
    quarterly one "2026-04-01"; ``periodicidad`` says which it is.
    """
    if periodo is None or periodo.tipo not in ("D", "M"):
        return periodo
    inicial = strip_accents(frecuencia).strip()[:1].upper()
    if inicial == "M":
        return Periodo(periodo.anio, "M", periodo.n)
    if inicial == "T":
        return Periodo(periodo.anio, "T", (periodo.n - 1) // 3 + 1)
    if inicial == "S" and not strip_accents(frecuencia).startswith("seman"):
        return Periodo(periodo.anio, "S", (periodo.n - 1) // 6 + 1)
    if inicial == "A":
        return Periodo(periodo.anio)
    return periodo


def anio_completo(periodos: set[Periodo]) -> bool:
    """Whether they are all the months, quarters or semesters of one year."""
    if len({(p.anio, p.tipo) for p in periodos}) != 1:
        return False
    return len(periodos) == _POR_ANIO.get(next(iter(periodos)).tipo)
