"""What five official sources publish about one canton, one function per source.

Each function returns ``estado``: ``ok`` with the figures, or ``sin_dato`` when
the source answered and does not list the canton. A source that cannot be read
raises. Figures are the published ones: no rates or estimates are added, except
the year-on-year change of the employees.

Checked live on 2026-12-31:

- **IESS** (Power BI, ``afiliados_activos_cantonal``): 222 cantons by month since
  January 2018. June 2018 is missing at the source.
- **SRI** ("Recaudación por impuesto, provincia y cantón", one XLSX replaced every
  month, January to the latest month of one year). The first sheet is a pivot
  table: a province's row and then its cantons, with nothing but the order telling
  them apart, and eleven names (Loja, Bolívar, Pichincha...) are both a province
  and a canton. ``_leer_recaudacion`` uses the sums: a province's row equals the
  cantons below it. It also lists USD 18.93 under "Esmeraldas, La Concordia", a
  canton that belongs to Santo Domingo since 2013; that row is left out.
- **INEC** ("Justicia y crimen", one ZIP): homicides by canton and month since
  2014, with the official canton code. CKAN has the same registry with more
  detail, but answers only from Ecuador; this file answers from anywhere. It is
  months behind (on that day it stopped in February 2026).
- **NASA POWER** and the 2022 census: see nasa_power_client and geo_data.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Any

from helpers.cache import TtlCache
from helpers.ecuador_time import today_ecuador
from helpers.geo_data import POBLACION_NOTA, canton_centroide, list_cantones
from helpers.remote_zip import list_zip_contents, read_zip_member
from helpers.sources import inec_client, nasa_power_client, sri_client, sut_powerbi_client
from helpers.text_utils import month_number, strip_accents

_CENSO_URL = "https://www.censoecuador.gob.ec/resultados-censo/"

_IESS_INDICADOR = "afiliados_activos_cantonal"
_IESS_URL = "https://www.iess.gob.ec/visor-cantonal-afiliados-activos/"
_IESS_ANIO = "CALENDARIO.Fecha [Año]"
_IESS_MES = "CALENDARIO.Mes"
_IESS_PROVINCIA = "PROVINCIAS.Provincia"
_IESS_CANTON = "FC_AFILIADOS_ACT_VIS_AFI_RES.Cantón"
_IESS_REGIMEN = "FC_AFILIADOS_ACT_VIS_AFI_RES.FC_AFI_REGIMEN_NIVEL_2"
_IESS_DEPENDENCIA = "Con Relacion De Dependencia"
_IESS_MEDIDA = "Medidas.Número Afiiados [medida]"  # spelled like this at the source

_INEC_POST = 13292  # "Justicia y crimen"
_INEC_HOJA = "2.homicidios_canton"
# Complaints to the Fiscalía (SIAF), one sheet per kind of robbery.
_ROBOS = {
    "personas": "6.robo_personas",
    "autopartes": "7.robo_autopartes",
    "motos": "8.robo_motos",
    "carros": "9.robo_carros",
    "domicilios": "10.robo_domicilio",
    "unidades_economicas": "11.robo_unidadesEc",
}
# 022026_Cifras_Seguridad.zip: month and year of the last data
_INEC_ZIP_RE = re.compile(r"/(\d{2})(\d{4})_cifras_seguridad[^/]*\.zip$", re.IGNORECASE)

_MAX_FILAS = 1000

# Parsed tables of the SRI and the INEC, and the IESS's canton names.
_tablas = TtlCache(ttl_seconds=21600.0, max_entries=4, persist="ficha_canton")


def _clave(nombre: str) -> str:
    """A name without accents, parentheses, spaces or punctuation."""
    return re.sub(r"[^a-z0-9]", "", strip_accents(re.sub(r"\(.*?\)", "", nombre)))


# Names a source uses that differ from cantones.json in more than punctuation.
_ALIAS = {
    _clave(nombre): codigo
    for nombre, codigo in {
        "El Empalme": "0908",
        "Coronel Marcelino Maridueña": "0923",
        "General Antonio Elizalde": "0927",
        "Chahuarpamba": "1105",
        "Distrito Metropolitano de Quito": "1701",
        "Francisco de Orellana": "2201",
    }.items()
}


@lru_cache(maxsize=1)
def _codigos() -> dict[tuple[str, str], str]:
    provincias = {c["codigo"]: _clave(c["provincia"]) for c in list_cantones()}
    return {
        (provincias[c["codigo"]], _clave(c["nombre"])): c["codigo"] for c in list_cantones()
    } | {(provincias[codigo], alias): codigo for alias, codigo in _ALIAS.items()}


def codigo_canton(provincia: str, nombre: str) -> str | None:
    """INEC code of a canton as a source writes it, or None if it is not one."""
    return _codigos().get((_clave(provincia), _clave(nombre)))


def cantones_llamados(nombre: str) -> list[dict[str, Any]]:
    """Cantons with exactly this name, including the names the sources use."""
    clave = _clave(nombre)
    codigos = {codigo for (_, otra), codigo in _codigos().items() if clave and otra == clave}
    return [c for c in list_cantones() if c["codigo"] in codigos]


async def _con_cache(clave: str, leer: Callable[[], Awaitable[dict[str, Any]]]) -> dict[str, Any]:
    """A table from the cache, read again when it expires; the last good copy if that fails."""
    tabla = _tablas.get(clave)
    if tabla is None:
        try:
            tabla = await leer()
        except Exception as exc:
            tabla = _tablas.serve_stale(clave, exc)
            if tabla is None:
                raise
        else:
            _tablas.set(clave, tabla)
    return tabla


def _sin_dato(base: dict[str, Any], detalle: str) -> dict[str, Any]:
    return {"estado": "sin_dato", **base, "detalle": detalle}


# ---------------------------------------------------------------- population


async def poblacion(canton: dict[str, Any]) -> dict[str, Any]:
    base = {"fuente": "INEC, Censo de Población y Vivienda", "url_fuente": _CENSO_URL}
    if not canton.get("poblacion"):
        return _sin_dato(base, "El Censo 2022 no publica este cantón por separado.")
    return {
        "estado": "ok",
        **base,
        "periodo": "2022",
        "habitantes": canton["poblacion"],
        "viviendas": canton["viviendas"],
        "nota": POBLACION_NOTA.split(" Fuente:")[0],
    }


# --------------------------------------------------------------- formal jobs


async def _leer_nombres_iess() -> dict[str, list[str]]:
    result = await sut_powerbi_client.query_indicador(
        _IESS_INDICADOR, [_IESS_PROVINCIA, _IESS_CANTON], limite=_MAX_FILAS, fuente="iess"
    )
    nombres = {}
    for fila in result["filas"]:
        provincia, nombre = fila[_IESS_PROVINCIA], fila[_IESS_CANTON]
        if provincia and nombre and (codigo := codigo_canton(provincia, nombre)):
            nombres[codigo] = [provincia, nombre]
    if not nombres:
        raise ValueError("El visor cantonal del IESS no devolvió la lista de cantones.")
    return nombres


async def empleo_formal(canton: dict[str, Any]) -> dict[str, Any]:
    """Employees affiliated to the IESS in the latest month, and every other affiliate.

    The headline is "Con Relacion De Dependencia": the total also holds voluntary
    affiliates and unpaid home work, 14% of it in November 2026, and far more in
    some rural cantons.
    """
    base = {"fuente": "IESS, visor cantonal de afiliados activos", "url_fuente": _IESS_URL}
    nombres = await _con_cache("iess_nombres", _leer_nombres_iess)
    if canton["codigo"] not in nombres:
        return _sin_dato(
            base,
            "El visor cantonal del IESS no tiene este cantón. Los más nuevos sí están en "
            'query_sut_indicador(fuente="iess", indicador="afiliados_activos").',
        )
    provincia, nombre = nombres[canton["codigo"]]
    result = await sut_powerbi_client.query_indicador(
        _IESS_INDICADOR,
        [_IESS_ANIO, _IESS_MES, _IESS_REGIMEN, _IESS_MEDIDA],
        filtros={_IESS_PROVINCIA: provincia, _IESS_CANTON: nombre},
        limite=_MAX_FILAS,
        fuente="iess",
    )
    if result["truncado"]:
        raise ValueError("El visor del IESS devolvió la serie del cantón incompleta.")
    serie: dict[str, dict[str, int]] = {}
    for fila in result["filas"]:
        if fila[_IESS_MEDIDA] is not None:
            mes = f"{int(fila[_IESS_ANIO])}-{month_number(fila[_IESS_MES]):02d}"
            serie.setdefault(mes, {})[fila[_IESS_REGIMEN]] = int(fila[_IESS_MEDIDA])
    if not serie:
        return _sin_dato(base, "El visor del IESS no devolvió afiliados para este cantón.")
    if not any(_IESS_DEPENDENCIA in regimenes for regimenes in serie.values()):
        raise ValueError(f"El visor del IESS ya no tiene el régimen «{_IESS_DEPENDENCIA}».")
    ultimo = max(serie)
    empleados = serie[ultimo].get(_IESS_DEPENDENCIA, 0)
    datos: dict[str, Any] = {
        "estado": "ok",
        **base,
        "periodo": ultimo,
        "con_relacion_de_dependencia": empleados,
        "afiliados_activos": sum(serie[ultimo].values()),
        "por_regimen": serie[ultimo],
    }
    previo = f"{int(ultimo[:4]) - 1}{ultimo[4:]}"
    if antes := serie.get(previo, {}).get(_IESS_DEPENDENCIA):
        datos["un_anio_antes"] = {"periodo": previo, "con_relacion_de_dependencia": antes}
        datos["variacion_anual_pct"] = round((empleados / antes - 1) * 100, 1)
    return {
        **datos,
        "nota": (
            "Cuenta a las personas en el cantón de la sucursal de su empleador, no donde viven. "
            "`afiliados_activos` suma además a los trabajadores sin relación de dependencia, los "
            "voluntarios y el trabajo no remunerado del hogar; no incluye el Seguro Social "
            "Campesino."
        ),
    }


# ------------------------------------------------------------ tax collection


def _numero(celda: str) -> float:
    return float(celda) if celda.strip() else 0.0


def leer_recaudacion(tabla: dict[str, Any]) -> dict[str, Any]:
    """Collection by canton code and month, from the first sheet of the SRI's XLSX."""
    cambio = "El archivo de recaudación por cantón del SRI cambió de formato"
    headers = [h.strip() for h in tabla["headers"]]
    meses = {i: int(h[:2]) for i, h in enumerate(headers) if re.match(r"\d{2}_", h)}
    total_col = next((i for i, h in enumerate(headers) if h.startswith("Total")), None)
    preamble = tabla.get("preamble") or []
    anio = next(
        (int(m[1]) for linea in preamble if (m := re.match(r"ENERO\b.*?\b(20\d{2})\b", linea))),
        None,
    )
    filtros = [linea for linea in preamble if "|" in linea and "(" in linea]
    if (
        not meses
        or total_col is None
        or anio is None
        or list(meses.values()) != list(range(1, len(meses) + 1))
    ):
        raise ValueError(f"{cambio}: no se reconocen los meses o el año.")
    # The pivot keeps whatever filter it was saved with: "Grupo_Impuesto | (Todas)".
    if len(filtros) < 3 or any("(Todas)" not in linea for linea in filtros):
        raise ValueError(f"{cambio}: la tabla no trae todos los impuestos.")

    provincias = {_clave(c["provincia"]) for c in list_cantones()} | {"sindomicilioasignado"}
    cantones: dict[str, dict[str, Any]] = {}
    provincia, pendiente, nacional, suma, version = "", 0.0, None, 0.0, None
    for fila in tabla["rows"]:
        nombre = fila[0].strip()
        if nombre.startswith("Total"):
            nacional = _numero(fila[total_col])
        elif nombre.startswith("Versión"):
            version = nombre
        if not nombre or nacional is not None:
            continue
        total = _numero(fila[total_col])
        if abs(pendiente) < 1 and _clave(nombre) in provincias:
            provincia, pendiente = nombre, total
            continue
        pendiente -= total
        suma += total
        valores = [_numero(fila[i]) for i in meses]
        if abs(sum(valores) - total) > 1:
            raise ValueError(f"{cambio}: los meses de {nombre} no suman su total.")
        if codigo := codigo_canton(provincia, nombre):
            cantones[codigo] = {"total": round(total, 2), "ultimo_mes": round(valores[-1], 2)}
    if nacional is None or abs(pendiente) > 1 or abs(suma - nacional) > 1 or len(cantones) < 200:
        raise ValueError(f"{cambio}: los cantones no suman el total nacional.")
    return {
        "anio": anio,
        "meses": len(meses),
        "version": version,
        "nacional": round(nacional, 2),
        "cantones": cantones,
    }


async def _leer_recaudacion() -> dict[str, Any]:
    pagina = await sri_client.search_estadisticas_recaudacion("provincia y canton")
    url = next((a["url"] for a in pagina["archivos"] if a["format"] == "XLSX"), None)
    if url is None:
        raise ValueError("La página del SRI ya no enlaza la recaudación por provincia y cantón.")
    tabla = leer_recaudacion(await read_zip_member(url, "", max_rows=_MAX_FILAS, sheet="1"))
    return {**tabla, "url_archivo": url}


async def recaudacion(canton: dict[str, Any]) -> dict[str, Any]:
    base = {
        "fuente": "SRI, recaudación por impuesto, provincia y cantón",
        "url_fuente": sri_client.SRI_ESTADISTICAS_URL,
    }
    tabla = await _con_cache("sri_recaudacion", _leer_recaudacion)
    base["url_archivo"] = tabla["url_archivo"]
    fila = tabla["cantones"].get(canton["codigo"])
    if fila is None:
        return _sin_dato(base, "La tabla del SRI no tiene este cantón.")
    ultimo = f"{tabla['anio']}-{tabla['meses']:02d}"
    return {
        "estado": "ok",
        **base,
        "periodo": f"{tabla['anio']}-01 a {ultimo}",
        "recaudacion_usd": fila["total"],
        "ultimo_mes": {"periodo": ultimo, "recaudacion_usd": fila["ultimo_mes"]},
        "version": tabla["version"],
        "nota": (
            "Dólares corrientes, todos los impuestos, solo los meses de `periodo`. "
            "El SRI asigna cada pago al "
            "domicilio fiscal del contribuyente (su matriz), no al lugar de la venta o del trabajo: "
            "los cantones con sedes de empresas grandes salen altos. Cifras sujetas a revisión."
        ),
    }


# ----------------------------------------------------------------- homicides


def leer_homicidios(tabla: dict[str, Any]) -> dict[str, Any]:
    """Counts by canton code and month, from one of the INEC's canton sheets."""
    cambio = "La tabla por cantón del INEC (cifras de seguridad) cambió de formato"
    headers = tabla["headers"]
    meses = [(i, h[:7]) for i, h in enumerate(headers) if re.match(r"20\d{2}-\d{2}-", h)]
    columna = next((i for i, h in enumerate(headers) if "digo cant" in h.lower()), None)
    if not meses or columna is None:
        raise ValueError(f"{cambio}: no se reconocen los meses o el código de cantón.")
    conocidos = {c["codigo"] for c in list_cantones()}
    cantones: dict[str, list[int]] = {}
    nacional: list[int] | None = None
    for fila in tabla["rows"]:
        codigo = fila[columna].strip().zfill(4)
        if fila[0].startswith("Total"):
            nacional = [int(_numero(fila[i])) for i, _ in meses]
        elif codigo in conocidos:
            cantones[codigo] = [int(_numero(fila[i])) for i, _ in meses]
    if nacional is None or [sum(mes) for mes in zip(*cantones.values(), strict=True)] != nacional:
        raise ValueError(f"{cambio}: los cantones no suman el total nacional.")
    return {"meses": [mes for _, mes in meses], "cantones": cantones}


async def _archivo_seguridad() -> tuple[str, str, str]:
    """URL of the newest security ZIP, its workbook and the page that links it."""
    publicacion = await inec_client.get_publicacion_files(_INEC_POST)
    zips = [(m, a["url"]) for a in publicacion["archivos"] if (m := _INEC_ZIP_RE.search(a["url"]))]
    if not zips:
        raise ValueError(
            "La página «Justicia y crimen» del INEC ya no enlaza las cifras de seguridad."
        )
    url = max(zips, key=lambda z: (z[0][2], z[0][1]))[1]
    miembros = (await list_zip_contents(url))["members"]
    xlsx = next((m["name"] for m in miembros if m["name"].lower().endswith(".xlsx")), None)
    if xlsx is None:
        raise ValueError("El archivo de cifras de seguridad del INEC ya no trae un .xlsx.")
    return url, xlsx, publicacion["url"]


async def _leer_homicidios() -> dict[str, Any]:
    url, xlsx, pagina = await _archivo_seguridad()
    tabla = leer_homicidios(await read_zip_member(url, xlsx, max_rows=_MAX_FILAS, sheet=_INEC_HOJA))
    return {**tabla, "url_archivo": url, "url_fuente": pagina}


async def _leer_robos() -> dict[str, Any]:
    url, xlsx, pagina = await _archivo_seguridad()
    hojas = {
        tipo: leer_homicidios(await read_zip_member(url, xlsx, max_rows=_MAX_FILAS, sheet=hoja))
        for tipo, hoja in _ROBOS.items()
    }
    return {"hojas": hojas, "url_archivo": url, "url_fuente": pagina}


async def robos(canton: dict[str, Any]) -> dict[str, Any]:
    """Robbery complaints by year and kind."""
    base = {"fuente": "INEC, Cifras de Seguridad (noticias del delito de la Fiscalía, SIAF)"}
    tabla = await _con_cache("inec_robos", _leer_robos)
    base |= {"url_fuente": tabla["url_fuente"], "url_archivo": tabla["url_archivo"]}
    anios: dict[str, dict[str, int]] = {}
    meses: list[str] = []
    for tipo, hoja in tabla["hojas"].items():
        valores = hoja["cantones"].get(canton["codigo"])
        if valores is None:
            return _sin_dato(base, "Las tablas del INEC no tienen este cantón.")
        meses = hoja["meses"]
        for mes, valor in zip(meses, valores, strict=True):
            anio = anios.setdefault(mes[:4], {"anio": int(mes[:4]), "meses": 0, "total": 0})
            if tipo == next(iter(_ROBOS)):
                anio["meses"] += 1
            anio[tipo] = anio.get(tipo, 0) + valor
            anio["total"] += valor
    return {
        "estado": "ok",
        **base,
        "periodo": f"{meses[0]} a {meses[-1]}",
        "por_anio": list(anios.values()),
        "nota": (
            "Denuncias registradas en la Fiscalía, no robos ocurridos: muchos no se denuncian. "
            "Solo los seis tipos de robo de mayor incidencia (no incluye extorsión ni estafa). "
            "Un año con menos de 12 `meses` está incompleto."
        ),
    }


async def homicidios(canton: dict[str, Any]) -> dict[str, Any]:
    """Homicides by year, and the months published of the current one."""
    base = {"fuente": "INEC, Cifras de Seguridad (registro del Ministerio del Interior)"}
    tabla = await _con_cache("inec_homicidios", _leer_homicidios)
    base |= {"url_fuente": tabla["url_fuente"], "url_archivo": tabla["url_archivo"]}
    valores = tabla["cantones"].get(canton["codigo"])
    if valores is None:
        return _sin_dato(base, "La tabla del INEC no tiene este cantón.")
    anios: dict[str, dict[str, int]] = {}
    for mes, valor in zip(tabla["meses"], valores, strict=True):
        anio = anios.setdefault(mes[:4], {"anio": int(mes[:4]), "meses": 0, "homicidios": 0})
        anio["meses"] += 1
        anio["homicidios"] += valor
    return {
        "estado": "ok",
        **base,
        "periodo": f"{tabla['meses'][0]} a {tabla['meses'][-1]}",
        "por_anio": list(anios.values()),
        "nota": (
            "Homicidios intencionales según el cantón donde ocurrieron. Un año con menos de 12 "
            "`meses` está incompleto: no lo compares con uno entero. En cantones pequeños un solo "
            "caso cambia mucho la cifra."
        ),
    }


# ------------------------------------------------------------------- climate


async def clima(canton: dict[str, Any]) -> dict[str, Any]:
    """Rain and temperature of the last 12 months NASA has published."""
    base = {
        "fuente": "NASA POWER (satélite y modelo, no estaciones)",
        "url_fuente": "https://power.larc.nasa.gov/",
    }
    centro = canton_centroide(canton["codigo"])
    if centro is None:
        return _sin_dato(
            base,
            "Sin centroide en la tabla local: usa get_clima_nasa_power con latitud y longitud.",
        )
    serie = await nasa_power_client.get_clima(
        centro["latitud"], centro["longitud"], desde=str(today_ecuador().year - 2)
    )
    filas = [
        f for f in serie["registros"] if f["lluvia"] is not None and f["temperatura"] is not None
    ][-12:]
    if not filas:
        return _sin_dato(base, "NASA POWER no devolvió datos para este punto.")
    resumen = nasa_power_client.summarize(filas, ["lluvia", "temperatura"], "mensual")
    # Monthly answers have named only MERRA2, the final product. GEOSIT is the provisional one.
    provisional = (
        " Ojo: NASA mezcla aquí meses provisionales, con lluvia muy por encima de la real."
        if "GEOSIT" in (serie["fuentes_datos"] or [])
        else ""
    )
    return {
        "estado": "ok",
        **base,
        "periodo": f"{filas[0]['periodo']} a {filas[-1]['periodo']}",
        "meses": len(filas),
        "lluvia_mm": resumen["lluvia"]["acumulado_mm"],
        "temperatura_media_c": resumen["temperatura"]["media"],
        "punto": serie["punto"],
        "nota": (
            "Valor de una celda de decenas de km en el centro geométrico del cantón, a la altitud "
            "de `punto.elevacion_m`. Si la ciudad está más alta o más baja, su temperatura es "
            "otra. La lluvia puede quedarse corta frente a las estaciones del INAMHI." + provisional
        ),
    }
