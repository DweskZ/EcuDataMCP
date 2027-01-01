"""INEC's consumer price index (IPC): by CCIF category, a personal index, real values.

The IPC page links two workbooks, both read with one sheet per call:

- "Tabulados y series históricas" (monthly): inside the .zip, one .xlsx per
  domain with the weight and the index of every CCIF code since July 2026, in
  the base July 2025 - June 2026 = 100. The CSV version was not published for
  September 2026, so the Excel one is read.
- "Series empalmadas" (fixed file, August 2026): the same codes down to class,
  rescaled to the new base, until June 2026. Division 12 starts in July 2025.

Method. INEC adds up `IPC = sum(w * I) / sum(w)`, with weights at the prices of
the base year. A person's spending is at today's prices, so it is first turned
into quantities, `q = spending / I(month)`, and the basket is priced in any
month as `sum(q * I)`. Putting today's spending straight into INEC's formula
would count twice the price rise since the base year.

From July 2026 on, INEC's own weights give back its published index exactly.
Earlier months were measured with the 2014 basket, and INEC warns that a
spliced series no longer adds up, so a change that crosses June 2026 does not
match exactly. `verificacion` states that gap in every answer.

Real values use the total alone, `amount * IPC(base) / IPC(period)`. INEC's
spliced total starts in 2005 and gives back its published rates across the
change of base. The national one is taken back to 2000 from the last release of
the 2014 base, which is the same series on another scale.
"""

from __future__ import annotations

import asyncio
import math
import re
from typing import Any, Literal, get_args

from helpers.cache import TtlCache
from helpers.csv_reader import list_zip_contents, read_zip_member
from helpers.sources import inec_client
from helpers.text_utils import month_number
from helpers.tool_errors import unrecognised_page

PAGINA_URL = "https://www.ecuadorencifras.gob.ec/indice-de-precios-al-consumidor-ipc/"
_EMPALME_URL = (
    "https://www.ecuadorencifras.gob.ec/documentos/web-inec/Inflacion/2026/julio/"
    "Series_empalmadas.zip"
)
# The last release of the 2014 base. Its national total is the spliced series on
# another scale and starts in 1969; the spliced workbook starts in 2005.
_HISTORICA_URL = (
    "https://www.ecuadorencifras.gob.ec/documentos/web-inec/Inflacion/2026/junio/"
    "Tabulados_y_series_historicas_Excel.zip"
)
FUENTE = "INEC, Índice de Precios al Consumidor (IPC), base julio 2025 - junio 2026 = 100"

Ciudad = Literal[
    "nacional",
    "costa",
    "sierra",
    "quito",
    "guayaquil",
    "cuenca",
    "ambato",
    "loja",
    "esmeraldas",
    "machala",
    "manta",
    "santo_domingo",
]
# How each domain is written in INEC's file names.
_DOMINIOS = {
    **{c: c.capitalize() for c in get_args(Ciudad)},
    "costa": "RCosta",
    "sierra": "RSierra",
    "santo_domingo": "Sto.Domingo",
}

# First month measured with the current basket; the earlier ones are spliced.
BASE_NUEVA = "2026-07"
# Dollar amounts exist from the dollarisation of January 2000.
PRIMER_MES_DOLAR = "2000-01"
# From here on every division and group has an index.
PRIMER_MES = "2025-07"
_TOTAL = "Total"
_DIVISIONES = 13
_NIVELES = {"General": "total", "División": "division", "Grupo": "grupo"}

_mensual_cache = TtlCache(ttl_seconds=21600.0, max_entries=16, persist="ipc_mensual")
# The spliced workbook does not change: its months are closed. "ipc_empalme" on
# disk holds copies without the long series of the total, so the name is new.
_empalme_cache = TtlCache(ttl_seconds=30 * 86400.0, max_entries=16, persist="ipc_empalme_total")
_historica_cache = TtlCache(ttl_seconds=30 * 86400.0, max_entries=1, persist="ipc_historica")
_lock = asyncio.Lock()

_PERIODO_RE = re.compile(r"([a-z]{3,})\.?[-_ ](\d{2}|\d{4})", re.IGNORECASE)


def _periodo(encabezado: str) -> str | None:
    """'jul-26' -> '2026-07'; None for a column that is not a month."""
    m = _PERIODO_RE.fullmatch(encabezado.strip())
    mes = month_number(m[1]) if m else None
    return f"20{m[2][-2:]}-{mes:02d}" if m and mes else None


def _numero(texto: str) -> float | None:
    try:
        valor = float(texto)
    except ValueError:
        return None
    return valor if math.isfinite(valor) and valor > 0 else None


def leer_hoja(tabla: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Total, divisions and groups of one "1.Índice" sheet, by CCIF code.

    The total keeps every month of the sheet; the rest start in PRIMER_MES.
    """
    columnas = tabla["headers"]
    meses = {i: p for i, h in enumerate(columnas) if (p := _periodo(h))}
    if columnas[:3] != ["Nivel", "CCIF", "Descripción CCIF"] or not meses:
        raise unrecognised_page("El libro del IPC no trae las columnas esperadas")
    peso = columnas.index("Ponderación") if "Ponderación" in columnas else None
    rubros: dict[str, dict[str, Any]] = {}
    for fila in tabla["rows"]:
        nivel = _NIVELES.get(fila[0])
        if nivel is None:
            continue
        indices = {
            p: v
            for i, p in meses.items()
            if (nivel == "total" or p >= PRIMER_MES) and (v := _numero(fila[i])) is not None
        }
        rubros[fila[1]] = {
            "nivel": nivel,
            "nombre": fila[2],
            "peso": _numero(fila[peso]) if peso is not None else None,
            "indices": indices,
        }
    return rubros


def comprobar(rubros: dict[str, dict[str, Any]]) -> None:
    """Refuse a workbook whose weights do not give back the index it publishes.

    A missing row or a shifted column would otherwise come out as a plausible
    figure. Divisions and groups must each add up to the total, every month.
    """
    total = rubros.get(_TOTAL)
    for nivel in ("division", "grupo"):
        filas = [r for r in rubros.values() if r["nivel"] == nivel]
        if total is None or not filas or any(r["peso"] is None for r in (total, *filas)):
            raise unrecognised_page("El libro del IPC no trae todas las ponderaciones")
        if nivel == "division" and len(filas) != _DIVISIONES:
            raise unrecognised_page(f"El libro del IPC trae {len(filas)} divisiones, no 13")
        for mes, publicado in total["indices"].items():
            if any(mes not in r["indices"] for r in filas):
                raise unrecognised_page(f"Al libro del IPC le faltan índices de {mes}")
            suma = math.fsum(r["peso"] * r["indices"][mes] for r in filas)
            if abs(suma / total["peso"] - publicado) > 1e-6:
                raise unrecognised_page(
                    f"Con las ponderaciones del INEC no se obtiene el IPC publicado de {mes}"
                )


async def _leer_libro(url: str, patron: str) -> dict[str, dict[str, Any]]:
    archivos = (await list_zip_contents(url))["members"]
    nombres = [a["name"] for a in archivos if re.search(patron, a["name"])]
    if len(nombres) != 1:
        raise unrecognised_page(f"El .zip del IPC no trae un solo libro para este dominio ({url})")
    return leer_hoja(await read_zip_member(url, nombres[0], max_rows=2000, sheet="1.Índice"))


async def _mensual(ciudad: str) -> dict[str, Any]:
    guardado = _mensual_cache.get(ciudad)
    if guardado is not None:
        return guardado
    try:
        pagina = await inec_client.get_publicacion_files(PAGINA_URL)
        url = next(
            (
                a["url"]
                for a in pagina["archivos"]
                if re.search(r"/Tabulados_y_series_historicas_Excel\w*\.zip$", a["url"])
            ),
            None,
        )
        if url is None:
            raise unrecognised_page("La página del IPC no enlaza los tabulados en Excel")
        dominio = re.escape(_DOMINIOS[ciudad])
        rubros = await _leer_libro(url, rf"_ind_var_{dominio}_CCIF_[^/]*\.xlsx$")
        comprobar(rubros)
    except Exception as exc:
        guardado = _mensual_cache.serve_stale(ciudad, exc)
        if guardado is None:
            raise
        return guardado
    resultado = {"url": url, "rubros": rubros}
    _mensual_cache.set(ciudad, resultado)
    return resultado


async def _empalme(ciudad: str) -> dict[str, dict[str, Any]]:
    guardado = _empalme_cache.get(ciudad)
    if guardado is not None:
        return guardado
    dominio = re.escape(_DOMINIOS[ciudad])
    try:
        rubros = await _leer_libro(_EMPALME_URL, rf"_ind_var_emp_{dominio}_CCIF_[^/]*\.xlsx$")
    except Exception as exc:
        guardado = _empalme_cache.serve_stale(ciudad, exc)
        if guardado is None:
            raise
        return guardado
    _empalme_cache.set(ciudad, rubros)
    return rubros


async def get_ipc(ciudad: str) -> dict[str, Any]:
    """Weights and indices of one domain since July 2025, by CCIF code.

    Weights are percentages of that domain's basket: INEC states them as a
    share of the national one.
    """
    async with _lock:
        mensual = await _mensual(ciudad)
        empalme = await _empalme(ciudad)
    total = mensual["rubros"][_TOTAL]
    rubros = {}
    for codigo, r in mensual["rubros"].items():
        previos = empalme.get(codigo, {"indices": {}})["indices"]
        rubros[codigo] = {
            **r,
            "peso": r["peso"] / total["peso"] * 100,
            "indices": {
                **{m: v for m, v in previos.items() if PRIMER_MES <= m < BASE_NUEVA},
                **r["indices"],
            },
        }
    meses = sorted(rubros[_TOTAL]["indices"])
    # A code without one of these months would drop out of a basket unnoticed.
    for codigo, r in rubros.items():
        if set(r["indices"]) != set(meses):
            raise unrecognised_page(f"Al rubro {codigo} del IPC le faltan meses")
    return {"rubros": rubros, "meses": meses, "urls": [mensual["url"], _EMPALME_URL]}


def leer_historica(tabla: dict[str, Any]) -> dict[str, float]:
    """The national total by month, from a sheet of one row per year."""
    if [month_number(h) for h in tabla["headers"][1:]] != list(range(1, 13)):
        raise unrecognised_page("La serie histórica del IPC no trae las columnas esperadas")
    return {
        f"{fila[0]}-{mes:02d}": valor
        for fila in tabla["rows"]
        if re.fullmatch(r"\d{4}", fila[0])
        for mes, celda in enumerate(fila[1:], 1)
        if (valor := _numero(celda)) is not None
    }


def extender(historica: dict[str, float], empalmada: dict[str, float]) -> dict[str, float]:
    """The earlier months on the scale of the spliced series.

    Both are INEC's and differ by one factor, which every shared month must give.
    """
    comunes = [m for m in empalmada if m in historica]
    if not comunes:
        raise unrecognised_page("La serie histórica del IPC no coincide con la empalmada")
    factor = empalmada[comunes[0]] / historica[comunes[0]]
    if any(abs(empalmada[m] / historica[m] / factor - 1) > 1e-9 for m in comunes):
        raise unrecognised_page("La serie histórica del IPC no coincide con la empalmada")
    previos = {m: v * factor for m, v in historica.items() if m < comunes[0]}
    return {**previos, **empalmada}


async def _historica() -> dict[str, float]:
    guardado = _historica_cache.get("nacional")
    if guardado is not None:
        return guardado
    try:
        archivos = (await list_zip_contents(_HISTORICA_URL))["members"]
        nombres = [
            a["name"] for a in archivos if re.search(r"SERIE HISTORICA IPC[^/]*\.xls$", a["name"])
        ]
        if len(nombres) != 1:
            raise unrecognised_page("El .zip del IPC de junio de 2026 no trae la serie histórica")
        serie = leer_historica(
            await read_zip_member(_HISTORICA_URL, nombres[0], max_rows=200, sheet="1. ÍNDICE")
        )
    except Exception as exc:
        guardado = _historica_cache.serve_stale("nacional", exc)
        if guardado is None:
            raise
        return guardado
    _historica_cache.set("nacional", serie)
    return serie


async def get_total(ciudad: str, desde: str) -> dict[str, Any]:
    """The all-items index of one domain by month, back to `desde` if INEC has it.

    INEC's spliced workbook starts in 2005; only the national index goes further.
    """
    async with _lock:
        mensual = await _mensual(ciudad)
        previos = (await _empalme(ciudad)).get(_TOTAL, {"indices": {}})["indices"]
        previos = {m: v for m, v in previos.items() if m < BASE_NUEVA}
        urls = [mensual["url"], _EMPALME_URL]
        if ciudad == "nacional" and previos and desde < min(previos):
            previos = extender(await _historica(), previos)
            urls.append(_HISTORICA_URL)
    indices = {**previos, **mensual["rubros"][_TOTAL]["indices"]}
    meses = sorted(indices)
    # A missing month would shift an annual average unnoticed.
    if meses != meses_entre(meses[0], meses[-1]):
        raise unrecognised_page("A la serie del IPC le faltan meses")
    return {"indices": {m: indices[m] for m in meses}, "urls": urls}


def meses_entre(primero: str, ultimo: str) -> list[str]:
    inicio, fin = (int(m[:4]) * 12 + int(m[5:]) - 1 for m in (primero, ultimo))
    return [f"{n // 12}-{n % 12 + 1:02d}" for n in range(inicio, fin + 1)]


_PERIODO_MONTO_RE = re.compile(r"(\d{4})(?:-(0[1-9]|1[0-2])|-T([1-4]))?", re.IGNORECASE)


def meses_del_periodo(periodo: str) -> list[str]:
    """The months an amount is about: '2026-11', '2026-T3' or '2025'."""
    m = _PERIODO_MONTO_RE.fullmatch(periodo)
    if m is None:
        raise ValueError(f"'{periodo}' no es un periodo: usa AAAA, AAAA-MM o AAAA-T1 a AAAA-T4.")
    anio, mes, trimestre = m[1], m[2], m[3]
    if mes:
        return [periodo]
    if trimestre:
        ultimo = int(trimestre) * 3
        return meses_entre(f"{anio}-{ultimo - 2:02d}", f"{anio}-{ultimo:02d}")
    return meses_entre(f"{anio}-01", f"{anio}-12")


def leer_montos(montos: dict[str, float], precios_de: str = "") -> tuple[dict[str, float], str]:
    """(amounts by period in order, period whose prices to use), checked.

    The period is "ULTIMO" for the last month published.
    """
    limpio: dict[str, float] = {}
    for clave, monto in montos.items():
        periodo = clave.strip().upper()
        if periodo in limpio:
            raise ValueError(f"El periodo {periodo} está dos veces.")
        if not math.isfinite(monto):
            raise ValueError(f"El monto de '{clave}' debe ser un número.")
        limpio[periodo] = float(monto)
    if not limpio:
        raise ValueError('montos necesita al menos un periodo, como {"2015": 354, "2025": 470}.')
    # By last month; of two that end together, the longer one first.
    periodos = sorted(limpio, key=lambda p: (meses_del_periodo(p)[-1], meses_del_periodo(p)[0]))
    base = precios_de.strip().upper() or periodos[-1]
    for periodo in [*periodos, *([base] if base != "ULTIMO" else [])]:
        if meses_del_periodo(periodo)[0] < PRIMER_MES_DOLAR:
            raise ValueError(
                f"{periodo} es anterior a la dolarización de enero de 2000: esos montos estaban "
                "en sucres y esta herramienta solo compara dólares."
            )
    return {p: limpio[p] for p in periodos}, base


def _indice_del_periodo(indices: dict[str, float], periodo: str) -> float:
    """The index of a period: the plain average of its months, all of them needed."""
    meses = meses_del_periodo(periodo)
    primero, ultimo = next(iter(indices)), next(reversed(indices))
    if meses[0] < primero:
        raise ValueError(
            f"El IPC de este lugar empieza en {primero}. El nacional llega a {PRIMER_MES_DOLAR}."
        )
    if meses[-1] > ultimo:
        raise ValueError(
            f"El INEC todavía no publica el IPC completo de {periodo}: su último mes es {ultimo}."
        )
    return math.fsum(indices[m] for m in meses) / len(meses)


def valores_reales(
    indices: dict[str, float], montos: dict[str, float], base: str
) -> dict[str, Any]:
    """Amounts from leer_montos at the prices of `base`: monto * IPC(base) / IPC(period)."""
    if base == "ULTIMO":
        base = next(reversed(indices))
    indice_base = _indice_del_periodo(indices, base)
    periodos = list(montos)
    filas = []
    for periodo in periodos:
        indice = _indice_del_periodo(indices, periodo)
        factor = indice_base / indice
        filas.append(
            {
                "periodo": periodo,
                "monto_nominal": montos[periodo],
                "indice": round(indice, 6),
                "factor": round(factor, 6),
                "monto_real": round(montos[periodo] * factor, 4),
            }
        )
    return {
        "precios_de": base,
        "indice_base": round(indice_base, 6),
        "filas": filas,
        "cambio": _cambio(indices, montos),
    }


def _cambio(indices: dict[str, float], montos: dict[str, float]) -> dict[str, Any] | None:
    """Nominal, price and real change from the first period to the last."""
    if len(montos) < 2:
        return None
    primero, ultimo = next(iter(montos)), next(reversed(montos))
    precios = _indice_del_periodo(indices, ultimo) / _indice_del_periodo(indices, primero)
    # A percent change from or to a negative amount has no meaning.
    nominal = (
        montos[ultimo] / montos[primero] if montos[primero] > 0 and montos[ultimo] >= 0 else None
    )
    return {
        "desde": primero,
        "hasta": ultimo,
        "nominal_pct": None if nominal is None else round((nominal - 1) * 100, 4),
        "precios_pct": round((precios - 1) * 100, 4),
        "real_pct": None if nominal is None else round((nominal / precios - 1) * 100, 4),
    }


def un_anio_antes(mes: str) -> str:
    return f"{int(mes[:4]) - 1}{mes[4:]}"


def elegir_meses(meses: list[str], periodo: str, desde: str) -> tuple[str, str]:
    """(from, to) for the comparison; a year apart unless `desde` says otherwise."""
    hasta = periodo.strip() or meses[-1]
    inicio = desde.strip() or (un_anio_antes(hasta) if hasta in meses else "")
    for nombre, mes in (("periodo", hasta), ("desde", inicio)):
        if mes not in meses:
            raise ValueError(
                f"{nombre}='{mes}' no está disponible: usa AAAA-MM entre {meses[0]} y {meses[-1]}."
            )
    if inicio >= hasta:
        raise ValueError(f"desde ({inicio}) debe ser anterior a periodo ({hasta}).")
    return inicio, hasta


def leer_gasto(gasto: dict[str, float], rubros: dict[str, dict[str, Any]]) -> dict[str, float]:
    """The spending by valid CCIF code, with nothing counted twice."""
    limpio: dict[str, float] = {}
    for clave, monto in gasto.items():
        codigo = clave.strip()
        if len(codigo) == 1:  # "4" for division "04"
            codigo = codigo.zfill(2)
        if codigo not in rubros or codigo == _TOTAL:
            divisiones = "; ".join(
                f"{c} {r['nombre']}" for c, r in rubros.items() if r["nivel"] == "division"
            )
            raise ValueError(
                f"'{clave}' no es una división ni un grupo del IPC. Divisiones: {divisiones}. "
                "Los grupos (como 041, alquiler) están en ipc_ponderaciones(nivel='grupo')."
            )
        if not math.isfinite(monto) or monto < 0:
            raise ValueError(f"El gasto de '{clave}' debe ser un número de cero o más.")
        if codigo in limpio:
            raise ValueError(f"El rubro {codigo} está dos veces; suma los dos montos.")
        limpio[codigo] = float(monto)
    for codigo in limpio:
        if len(codigo) == 3 and codigo[:2] in limpio:
            raise ValueError(
                f"El grupo {codigo} ya está dentro de la división {codigo[:2]}: da la división "
                "completa o sus grupos, no ambos."
            )
    if not math.fsum(limpio.values()):
        raise ValueError("gasto necesita al menos un monto mayor que cero.")
    return limpio


def costo(cantidades: dict[str, float], rubros: dict[str, dict[str, Any]], mes: str) -> float:
    return math.fsum(q * rubros[c]["indices"][mes] for c, q in cantidades.items())


def _variacion(antes: float, ahora: float) -> float:
    return (ahora / antes - 1) * 100


def indice_personal(
    ipc: dict[str, Any], gasto: dict[str, float] | None, periodo: str = "", desde: str = ""
) -> dict[str, Any]:
    """Price change of one basket between two months, beside the official index.

    `gasto` is at the prices of `periodo`. Without it the basket is INEC's own,
    whose weights already are quantities at base-year prices.
    """
    rubros, meses = ipc["rubros"], ipc["meses"]
    inicio, fin = elegir_meses(meses, periodo, desde)
    oficial = {c: r["peso"] for c, r in rubros.items() if r["nivel"] == "division"}
    montos = None if gasto is None else leer_gasto(gasto, rubros)
    if montos is None:
        cantidades = oficial
    else:
        cantidades = {c: g / rubros[c]["indices"][fin] for c, g in montos.items() if g}

    antes, ahora = (costo(cantidades, rubros, m) for m in (inicio, fin))
    total = rubros[_TOTAL]["indices"]
    personal = _variacion(antes, ahora)
    publicada = _variacion(total[inicio], total[fin])
    recalculada = _variacion(costo(oficial, rubros, inicio), costo(oficial, rubros, fin))
    detalle = []
    for codigo, q in cantidades.items():
        i0, i1 = (rubros[codigo]["indices"][m] for m in (inicio, fin))
        detalle.append(
            {
                "codigo": codigo,
                "nombre": rubros[codigo]["nombre"],
                "gasto": None if montos is None else montos[codigo],
                "peso_pct": round(q * i1 / ahora * 100, 2),
                "peso_ipc_pct": round(rubros[codigo]["peso"], 2),
                "variacion_pct": round(_variacion(i0, i1), 4),
                "aporte_pp": round(q * (i1 - i0) / antes * 100, 4),
            }
        )
    detalle.sort(key=lambda d: -abs(d["aporte_pp"]))
    return {
        "desde": inicio,
        "hasta": fin,
        "inflacion_personal_pct": round(personal, 4),
        "inflacion_oficial_pct": round(publicada, 4),
        "diferencia_pp": round(personal - publicada, 4),
        "rubros": detalle,
        "serie": [
            {
                "periodo": m,
                "indice_personal": round(costo(cantidades, rubros, m) / antes * 100, 4),
                "indice_oficial": round(total[m] / total[inicio] * 100, 4),
            }
            for m in meses
            if inicio <= m <= fin
        ],
        "verificacion": {
            "con_ponderaciones_oficiales_pct": round(recalculada, 4),
            "publicado_pct": round(publicada, 4),
            "brecha_pp": round(recalculada - publicada, 4),
        },
    }


def clear_caches() -> None:
    _mensual_cache.clear()
    _empalme_cache.clear()
    _historica_cache.clear()
