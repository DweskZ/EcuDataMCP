"""Turns any tool's structured result into numbers with period, labels and unit.

There is no reader per source. The tools return a handful of shapes (a list of
records, a dict from period to value, a table with headers, pages of text), so
one walk over the payload covers them, and a new tool is covered from the start.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from typing import Any, NamedTuple

from helpers.text_utils import strip_accents
from helpers.verificacion import cifras
from helpers.verificacion.periodos import Periodo, con_frecuencia, leer


class Observacion(NamedTuple):
    valor: float
    periodo: Periodo | None
    etiquetas: tuple[str, ...]
    unidad: str
    proyeccion: bool = False
    # False when the unit is stated for the whole result and this is a named field of a
    # record: next to a total in USD there can be a count or a percentage.
    unidad_propia: bool = True


class Mencion(NamedTuple):
    """A number inside running text."""

    numeros: tuple[cifras.Numero, ...]
    unidad: str
    clausula: str  # from the previous number to the next mark after this one
    frase: str  # what to quote
    pagina: int | None


class Resultado(NamedTuple):
    observaciones: list[Observacion]
    menciones: list[Mencion]
    recortado: bool


class _Ambito(NamedTuple):
    """What the enclosing levels of the payload say about a number."""

    periodo: Periodo | None = None
    etiquetas: tuple[str, ...] = ()
    unidad: str = ""
    frecuencia: str = ""
    proyeccion: bool = False


_CLAVES_PERIODO = ("periodo", "fecha", "anio", "year", "period", "date")
_CLAVES_UNIDAD = ("unidad", "unidad_tabla", "unit")
_CLAVES_FRECUENCIA = ("periodicidad", "frecuencia")
_CLAVES_ENCABEZADO = ("encabezados", "headers", "columnas")
_CLAVES_FILAS = ("filas", "rows")
_CLAVES_TEXTO = ("text", "texto")
_CLAVES_GENERICAS = frozenset({"valor", "value", "valores", "values", "datos", "data"})
# Provenance, paging and notes: their numbers are not figures of the source.
_OMITIDAS = frozenset(
    [
        "metadatos",
        "source",
        "fuente",
        "url_fuente",
        "nota",
        "notas",
        "aviso",
        "avisos",
        "consultado_en",
        "catalogado_en",
        "boletin",
        "tabla",
        "rango_completo",
        "paginacion",
        "offset",
        "limit",
        "page",
        "pages_capped",
        "page_size",
        "pagina",
        "total_pages",
        "total_paginas",
        "total_registros",
        "total_catalogo",
        "total_series",
        "anios_sin_dato",
        "base",
        "n_datos",
        "filas_totales",
        "niveles_encabezado",
        "header_row",
        "compressed_size",
        "uncompressed_size",
        "total_rows_in_preview",
        "dropped_empty_columns",
        "filas_sin_fecha",
        "multiplicador",
        "exponente",
        "posicion",
        "clasificador_anio",
        "anio_encuesta",
        "estado",
        "comentario",
        "formula",
        "observaciones_en_rango",
        "sheets",
        "sheet_names",
        "format",
        "archivo",
        "desde",
        "hasta",
        "vigente_desde",
        "vigente_hasta",
    ]
)
_CODIGO = re.compile(r"^(?:id|cod|codigo|ruc|cedula|expediente|isbn)(?:_|\b)|_(?:id|codigo|cod)$")
_COLUMNA_PERIODO = re.compile(
    r"^(?:periodos?|ano|anio|years?|fechas?|mes|month|trimestre|semestre|date|period)\b"
)
_UNIDAD_EN_CLAVE = re.compile(r"_(usd|gwh|mwh|mw|kwh)$")
_ES_PORCENTAJE = re.compile(r"(?:^|_)(?:pct|porcentaje)(?:_|$)")
_MAX_ETIQUETA = 160
_MAX_OBSERVACIONES = 60_000


def normalizar(texto: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", strip_accents(texto)))


def _codigo(clave: str) -> bool:
    return bool(_CODIGO.search(strip_accents(clave).strip().replace(" ", "_")))


def _es_etiqueta(clave: str, valor: Any) -> bool:
    return (
        isinstance(valor, str)
        and clave not in _OMITIDAS
        and 0 < len(valor.strip()) <= _MAX_ETIQUETA
        and not valor.startswith(("http://", "https://"))
        and leer(valor) is None
    )


def _solo_textos(nodo: Any) -> Iterator[str]:
    """Strings of a dict that only describes, such as SDMX's ``dimensiones``."""
    if isinstance(nodo, dict):
        for clave, valor in nodo.items():
            if _es_etiqueta(clave, valor):
                yield valor.strip()
            else:
                yield from _solo_textos(valor)


def _describe(nodo: Any) -> bool:
    if isinstance(nodo, dict):
        return bool(nodo) and all(_describe(v) for v in nodo.values())
    return isinstance(nodo, str) or nodo is None


def _periodo(nodo: dict[str, Any]) -> Periodo | None:
    for clave in _CLAVES_PERIODO:
        periodo = leer(nodo.get(clave), compacto=True)
        if periodo is None:
            continue
        # The year in one field and the month or quarter in another.
        if periodo.tipo == "A":
            for parte in ("mes", "trimestre"):
                junto = leer(f"{periodo.anio}-{_parte(parte, nodo.get(parte))}")
                if junto is not None:
                    return junto
        return periodo
    return None


def _parte(nombre: str, valor: Any) -> str:
    texto = str(valor if valor is not None else "").strip()
    return f"T{texto}" if nombre == "trimestre" and texto.isdigit() else texto


def _unidad(nodo: dict[str, Any], heredada: str) -> str:
    texto = next((nodo[k] for k in _CLAVES_UNIDAD if isinstance(nodo.get(k), str)), "")
    multiplicador = nodo.get("multiplicador")
    if isinstance(multiplicador, dict) and multiplicador.get("exponente"):
        texto = f"{multiplicador.get('nombre') or ''} {texto}".strip()
    return texto or heredada


class _Lector:
    def __init__(self) -> None:
        self.observaciones: list[Observacion] = []
        self.menciones: list[Mencion] = []

    def anotar(
        self,
        valor: float,
        ambito: _Ambito,
        *etiquetas: str,
        unidad: str = "",
        unidad_propia: bool = True,
    ) -> None:
        if len(self.observaciones) >= _MAX_OBSERVACIONES:
            return
        # BCEData gives the same name twice, as `label` and as `ruta`.
        nombres: dict[str, str] = {}
        for etiqueta in (*ambito.etiquetas, *etiquetas):
            if etiqueta:
                nombres.setdefault(normalizar(etiqueta), etiqueta)
        self.observaciones.append(
            Observacion(
                valor,
                con_frecuencia(ambito.periodo, ambito.frecuencia),
                tuple(nombres.values()),
                unidad or ambito.unidad,
                ambito.proyeccion,
                unidad_propia or bool(unidad),
            )
        )

    def leer(self, nodo: Any, ambito: _Ambito, clave: str = "") -> None:
        if isinstance(nodo, dict):
            self._leer_dict(nodo, ambito, clave)
        elif isinstance(nodo, list):
            if nodo and all(isinstance(fila, list) for fila in nodo):
                self._leer_tabla([], nodo, ambito)
                return
            for hijo in nodo:
                if isinstance(hijo, (dict, list)):
                    self.leer(hijo, ambito)

    def _leer_dict(self, nodo: dict[str, Any], ambito: _Ambito, clave_del_nodo: str) -> None:
        for clave in _CLAVES_TEXTO:
            if isinstance(nodo.get(clave), str):
                pagina = nodo.get("page") or nodo.get("pagina")
                self.menciones += menciones(nodo[clave], pagina)
                return
        propias = [v.strip() for k, v in nodo.items() if self._nombra(k, v)]
        for clave, valor in nodo.items():
            if clave not in _OMITIDAS and isinstance(valor, dict) and _describe(valor):
                propias += _solo_textos(valor)
        frecuencia = next(
            (nodo[k] for k in _CLAVES_FRECUENCIA if isinstance(nodo.get(k), str)),
            ambito.frecuencia,
        )
        ambito = _Ambito(
            _periodo(nodo) or ambito.periodo,
            (*ambito.etiquetas, *propias),
            _unidad(nodo, ambito.unidad),
            frecuencia,
            bool(nodo.get("proyeccion")) or ambito.proyeccion,
        )
        unidad_aqui = clave_del_nodo in _CLAVES_GENERICAS or any(
            nodo.get(k) for k in _CLAVES_UNIDAD
        )
        encabezados = next((nodo[k] for k in _CLAVES_ENCABEZADO if self._lista(nodo.get(k))), None)
        tabla = next(
            (
                k
                for k in _CLAVES_FILAS
                if self._lista(nodo.get(k)) and all(isinstance(f, list) for f in nodo[k])
            ),
            None,
        )
        if tabla is not None:
            self._leer_tabla([_nombre(h) for h in encabezados or []], nodo[tabla], ambito)
        for clave, valor in nodo.items():
            if clave in _OMITIDAS or clave == tabla or clave in _CLAVES_PERIODO:
                continue
            if clave in _CLAVES_ENCABEZADO or _codigo(clave):
                continue
            generica = clave in _CLAVES_GENERICAS or clave.startswith("valor_")
            nombre = "" if generica else clave.replace("_", " ").strip()
            periodo = leer(clave)
            if periodo is not None:
                nombre, dentro = "", ambito._replace(periodo=periodo)
            else:
                dentro = ambito
            if isinstance(valor, (dict, list)):
                if isinstance(valor, dict) and nombre and not _describe(valor):
                    dentro = dentro._replace(etiquetas=(*dentro.etiquetas, nombre))
                self.leer(valor, dentro, clave)
            elif (numero := self._numero(valor)) is not None:
                medida = _UNIDAD_EN_CLAVE.search(clave)
                unidad = (
                    medida[1].upper() if medida else "%" if _ES_PORCENTAJE.search(clave) else ""
                )
                self.anotar(
                    numero,
                    dentro,
                    nombre,
                    unidad=unidad,
                    unidad_propia=unidad_aqui or not nombre,
                )

    @staticmethod
    def _lista(valor: Any) -> bool:
        return isinstance(valor, list) and bool(valor)

    @staticmethod
    def _nombra(clave: str, valor: Any) -> bool:
        if clave in _CLAVES_UNIDAD or clave in _CLAVES_FRECUENCIA or clave in _CLAVES_PERIODO:
            return False
        if clave in ("mes", "trimestre") or not _es_etiqueta(clave, valor):
            return False
        return _codigo(clave) or cifras.leer_celda(valor) is None

    @staticmethod
    def _numero(valor: Any) -> float | None:
        return cifras.leer_celda(valor)

    def _leer_tabla(self, encabezados: list[str], filas: list[list[Any]], ambito: _Ambito) -> None:
        encabezados, filas = _juntar_encabezados(encabezados, filas)
        de_periodo = _columnas_de_periodo(encabezados, filas)
        periodos_arriba = {
            i: p
            for i, h in enumerate(encabezados)
            if i not in de_periodo and (p := leer(h)) is not None
        }
        for fila in filas:
            periodo = _periodo_de_fila(fila, encabezados, de_periodo) or ambito.periodo
            textos: list[str] = []
            numeros: list[tuple[int, float]] = []
            for i, celda in enumerate(fila):
                encabezado = encabezados[i] if i < len(encabezados) else ""
                if i in de_periodo or celda is None or not str(celda).strip():
                    continue
                numero = None if _codigo(encabezado) else self._numero(celda)
                if numero is None:
                    textos.append(" ".join(str(celda).split())[:_MAX_ETIQUETA])
                else:
                    numeros.append((i, numero))
            for i, numero in numeros:
                arriba = periodos_arriba.get(i)
                encabezado = encabezados[i] if i < len(encabezados) else ""
                self.anotar(
                    numero,
                    ambito._replace(periodo=arriba or periodo),
                    *textos,
                    "" if arriba else encabezado or f"columna {i + 1}",
                )


def _nombre(encabezado: Any) -> str:
    if isinstance(encabezado, dict):
        encabezado = encabezado.get("nombre") or encabezado.get("name") or ""
    return " ".join(str(encabezado if encabezado is not None else "").split())


def _juntar_encabezados(
    encabezados: list[str], filas: list[list[Any]]
) -> tuple[list[str], list[list[Any]]]:
    """Adds to the headers the rows under them that hold no numbers.

    INEC's sheets have "Área" over "Urbana" and "Rural", and the reader gives the
    second line as a row of data.
    """
    ancho = max((len(f) for f in filas), default=0)
    encabezados = [*encabezados, *[""] * (ancho - len(encabezados))]
    niveles = [encabezados] if any(encabezados) else []
    cuerpo = 0
    for fila in filas[:4]:
        celdas = [str(c).strip() if c is not None else "" for c in fila]
        llenas = [c for c in celdas if c]
        # A first cell with text starts a row of data without figures, not a header.
        if niveles and (not llenas or celdas[0]):
            break
        if any(cifras.leer_celda(c) is not None and leer(c) is None for c in llenas):
            break
        niveles.append([*celdas, *[""] * (len(encabezados) - len(celdas))])
        cuerpo += 1
    if len(niveles) < 2:
        return (niveles[0] if niveles else encabezados), filas[cuerpo:]
    juntos = []
    for i in range(len(encabezados)):
        partes = []
        for n, nivel in enumerate(niveles):
            texto = nivel[i]
            if not texto and n < len(niveles) - 1 and any(sig[i] for sig in niveles[n + 1 :]):
                # A merged cell: only its first column carries the text.
                texto = next((t for t in reversed(nivel[:i]) if t), "")
            if texto and texto not in partes:
                partes.append(texto)
        juntos.append(" | ".join(partes))
    return juntos, filas[cuerpo:]


def _columnas_de_periodo(encabezados: list[str], filas: list[list[Any]]) -> list[int]:
    nombradas = [
        i for i, h in enumerate(encabezados) if _COLUMNA_PERIODO.search(strip_accents(h).strip())
    ]
    if nombradas:
        return nombradas
    primeras = [f[0] for f in filas if f and str(f[0] or "").strip()]
    if primeras and 2 * sum(leer(c) is not None for c in primeras) > len(primeras):
        return [0]
    return []


def _periodo_de_fila(
    fila: list[Any], encabezados: list[str], columnas: Iterable[int]
) -> Periodo | None:
    celdas = {
        strip_accents(encabezados[i]).split(" ")[0]: fila[i] for i in columnas if i < len(fila)
    }
    periodos = [p for c in celdas.values() if (p := leer(c, compacto=True)) is not None]
    fino = next((p for p in periodos if p.tipo != "A"), None)
    if fino is not None or not periodos:
        return fino
    anio = periodos[0].anio
    for nombre in ("mes", "month", "trimestre"):
        parte = _parte(nombre, celdas.get(nombre))
        if parte and (junto := leer(f"{anio}-{parte}")) is not None:
            return junto
    return periodos[0]


_NUMERO_EN_TEXTO = re.compile(
    r"(?<![\w.,/])[-\N{MINUS SIGN}]?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?(?![\w/])"
    r"|(?<![\w.,/])[-\N{MINUS SIGN}]?\d+(?:[.,]\d+)?(?![\w/])"
)
_FIN_DE_CLAUSULA = re.compile(r"[,;:.)](?:\s|$)|\sy\s")
_TRAS_NUMERO = re.compile(
    r"\s*(?:%|por ciento|puntos porcentuales|mil millones|miles de millones|millones|mil)"
    r"(?:\s+de\s+(?:d[oó]lares|USD))?",
    re.IGNORECASE,
)


def _recorte(texto: str, desde: int, hasta: int) -> str:
    """A quote cut at whole words."""
    desde = texto.find(" ", desde) + 1 if desde > 0 else 0
    if hasta < len(texto):
        hasta = max(texto.rfind(" ", desde, hasta), desde)
    recorte = texto[desde:hasta].strip()
    return f"{'… ' if desde else ''}{recorte}{' …' if hasta < len(texto) else ''}"


def menciones(texto: str, pagina: int | None = None) -> list[Mencion]:
    """The numbers of a text, each with the clause that names it."""
    texto = " ".join(texto.split())
    encontrados = list(_NUMERO_EN_TEXTO.finditer(texto))
    lista = []
    for i, m in enumerate(encontrados):
        antes = encontrados[i - 1].end() if i else 0
        despues = encontrados[i + 1].start() if i + 1 < len(encontrados) else len(texto)
        medida = _TRAS_NUMERO.match(texto, m.end())
        fin = medida.end() if medida else m.end()
        # The end of the previous number's own clause is not about this one.
        corte = _FIN_DE_CLAUSULA.search(texto, antes, m.start())
        inicio = max(corte.end() if corte else antes, m.start() - 250)
        cierre = _FIN_DE_CLAUSULA.search(texto, fin, despues)
        hasta = min(cierre.start() if cierre else despues, fin + 80)
        numeros, _ = cifras.leer_cita(m[0])
        lista.append(
            Mencion(
                tuple(numeros),
                medida[0].strip() if medida else "",
                texto[inicio:hasta].strip(),
                _recorte(texto, min(inicio, m.start() - 90), max(hasta, fin + 40)),
                pagina,
            )
        )
    return lista


def leer_resultado(datos: dict[str, Any]) -> Resultado:
    lector = _Lector()
    if "hits" in datos and "pages_searched" in datos:
        # A read_pdf search: only the excerpts are the source, the counts are not.
        for hit in datos["hits"]:
            lector.menciones += menciones(str(hit.get("excerpt") or ""), hit.get("page"))
        return Resultado([], lector.menciones, True)
    lector.leer(datos, _Ambito())
    return Resultado(list(dict.fromkeys(lector.observaciones)), lector.menciones, _recortado(datos))


def _recortado(datos: dict[str, Any]) -> bool:
    """Whether the result says it left something out."""
    metadatos = datos.get("metadatos") or {}
    # A list of IEM blocks or sheets says it per item.
    partes = [datos, *(datos.get("bloques") or []), *(datos.get("hojas") or [])]
    claves = ("trunc", "archivo_truncado", "pages_capped", "hay_mas")
    return (
        bool(metadatos.get("truncado"))
        or (metadatos.get("paginacion") or {}).get("hay_mas") is True
        or any(
            v is True and k.startswith(claves)
            for p in partes
            if isinstance(p, dict)
            for k, v in p.items()
        )
    )
