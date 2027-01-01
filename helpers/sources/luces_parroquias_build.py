"""Build night lights by parish, pixel by pixel: helpers/data/luces_parroquias*.json.

Run it by hand to add a year (a few minutes and about 0.7 GB of traffic for the
whole series); the server only reads the two files it writes (annual and monthly):

    uv run python -m helpers.sources.luces_parroquias_build CACHE_DIR

Rasters: World Bank "Light Every Night" monthly VIIRS composites on the public
bucket s3://globalnightlight (cloud-optimised BigTIFF, 15 arc-seconds, about
460 m, 3-4 GB each). Only the tiles that hold parish pixels are read, with
HTTP Range requests; no file is ever downloaded whole. `avg_rade9` is the
month's mean radiance and `n_cf` the cloud-free observations behind it (0 means
no observation, not darkness). The stray-light corrected variant is used. A
pixel's year is the median of its observed months (see `anual`); 2017-10 and
2017-11 were published without `n_cf` and are skipped. A month of the monthly
file is the sum over the pixels observed that month, with the same floor.

Boundaries: OCHA's COD-AB on HDX, which is INEC's parish layer (1040 parishes,
2017 edition). A pixel belongs to the parish that holds its centre.

CACHE_DIR keeps the boundaries and each month's parish pixels, so a rerun only
fetches new months.
"""

import argparse
import json
import math
import struct
import sys
import zipfile
import zlib
from array import array
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from functools import partial
from itertools import compress, pairwise
from pathlib import Path

import httpx
from pypdf.filters import LZWDecode

BUCKET = "https://globalnightlight.s3.amazonaws.com/"
LIMITES_URL = (
    "https://data.humdata.org/dataset/ab3c7592-3b0c-41cd-999a-2919a6b243f2/resource/"
    "51ef1668-c404-4473-b994-ca6696344526/download/ecu_admin_boundaries.geojson.zip"
)
SALIDA = Path(__file__).resolve().parents[1] / "data" / "luces_parroquias.json"
SALIDA_MENSUAL = SALIDA.with_name("luces_parroquias_mensual.json")
# The layer's codes from before La Concordia and Sevilla Don Bosco were recoded.
_RECODIFICADAS = {f"0808{n}": f"2302{n}" for n in (50, 51, 52, 53)} | {"140157": "141350"}
# 15 arc-second grid shared by every composite: upper-left corner and pixel size.
X0, Y0, PASO = -180.00208333335, 75.00208333335, 1 / 240
TESELA = 256
UMBRAL = 0.5  # nW/cm²/sr; picked against the canton series, see luces_parroquias.py
_HUECO_MAXIMO = 64 * 1024  # tiles closer than this in the file share one request

Anillos = list[list[list[float]]]
# (tile number) -> offsets inside the tile, in the order the pixels are stored.
Teselas = dict[int, list[int]]


def filas_de_pixeles(anillos: Anillos) -> list[tuple[int, int, int]]:
    """(row, first column, past-the-last column) of the pixels whose centre is inside.

    Even-odd rule over every ring, so holes and multipolygons need no special case.
    """
    cortes: dict[int, list[float]] = {}
    for anillo in anillos:
        for (x1, y1, *_), (x2, y2, *_) in pairwise(anillo):
            if y1 == y2:
                continue
            # Rows whose centre latitude lies in [min(y), max(y)).
            primera = math.floor((Y0 - max(y1, y2)) / PASO - 0.5) + 1
            ultima = math.floor((Y0 - min(y1, y2)) / PASO - 0.5)
            for fila in range(primera, ultima + 1):
                y = Y0 - (fila + 0.5) * PASO
                cortes.setdefault(fila, []).append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    tramos = []
    for fila, xs in sorted(cortes.items()):
        xs.sort()
        for oeste, este in zip(xs[::2], xs[1::2], strict=True):
            desde = math.ceil((oeste - X0) / PASO - 0.5)
            hasta = math.ceil((este - X0) / PASO - 0.5)
            if hasta > desde:
                tramos.append((fila, desde, hasta))
    return tramos


def repartir(
    parroquias: dict[str, Anillos], columnas: int = 86400
) -> tuple[Teselas, dict[str, list[int]]]:
    """Which pixels to read, and which of them (by position) each parish owns.

    Positions run tile by tile in ascending tile number, the order `leer_mes` returns.
    """
    por_tesela: dict[int, list[tuple[int, str]]] = {}
    ancho = math.ceil(columnas / TESELA)
    vistos: set[tuple[int, int]] = set()
    for codigo, anillos in parroquias.items():
        for fila, desde, hasta in filas_de_pixeles(anillos):
            for columna in range(desde, hasta):
                if (fila, columna) in vistos:  # overlapping boundaries: first one wins
                    continue
                vistos.add((fila, columna))
                tesela = fila // TESELA * ancho + columna // TESELA
                dentro = fila % TESELA * TESELA + columna % TESELA
                por_tesela.setdefault(tesela, []).append((dentro, codigo))
    teselas: Teselas = {}
    duenos: dict[str, list[int]] = {codigo: [] for codigo in parroquias}
    posicion = 0
    for tesela in sorted(por_tesela):
        teselas[tesela] = []
        for dentro, codigo in sorted(por_tesela[tesela]):
            teselas[tesela].append(dentro)
            duenos[codigo].append(posicion)
            posicion += 1
    return teselas, duenos


def _rango(cliente: httpx.Client, url: str, inicio: int, largo: int) -> bytes:
    respuesta = cliente.get(url, headers={"Range": f"bytes={inicio}-{inicio + largo - 1}"})
    if respuesta.status_code != 206:
        raise ValueError(f"{url}: sin lectura parcial (HTTP {respuesta.status_code}).")
    return respuesta.content


def _indice(cliente: httpx.Client, url: str) -> dict[int, int]:
    """Where a little-endian BigTIFF keeps its first image's tile offsets and sizes."""
    cabecera = _rango(cliente, url, 0, 1024)
    if cabecera[:4] != b"II+\x00":
        raise ValueError(f"{url}: no es un BigTIFF.")
    (ifd,) = struct.unpack_from("<Q", cabecera, 8)
    (entradas,) = struct.unpack_from("<Q", cabecera, ifd)
    etiquetas = {}
    for n in range(entradas):
        etiqueta, tipo, cuantos = struct.unpack_from("<HHQ", cabecera, ifd + 8 + 20 * n)
        formato = {3: "<H", 4: "<I", 16: "<Q"}.get(tipo)
        if formato:  # for an array this is the file offset where it starts
            if cuantos > 1:
                formato = "<Q"
            (etiquetas[etiqueta],) = struct.unpack_from(formato, cabecera, ifd + 20 + 20 * n)
    # LZW without predictor, in 256 x 256 tiles: what every composite uses.
    if (etiquetas[259], etiquetas.get(317, 1), etiquetas[322], etiquetas[323]) != (5, 1, 256, 256):
        raise ValueError(f"{url}: compresión o teselado distinto del esperado.")
    return etiquetas


def leer_teselas(cliente: httpx.Client, url: str, numeros: list[int]) -> dict[int, bytes]:
    """The decompressed bytes of some tiles (numbered row by row), and nothing else."""
    etiquetas = _indice(cliente, url)
    primero, cuantos = numeros[0], numeros[-1] - numeros[0] + 1
    posiciones = struct.unpack(
        f"<{cuantos}Q", _rango(cliente, url, etiquetas[324] + 8 * primero, 8 * cuantos)
    )
    largos = struct.unpack(
        f"<{cuantos}Q", _rango(cliente, url, etiquetas[325] + 8 * primero, 8 * cuantos)
    )
    donde = {n: (posiciones[n - primero], largos[n - primero]) for n in numeros}
    grupos: list[list[int]] = []
    for n in sorted(numeros, key=lambda n: donde[n][0]):
        if grupos and donde[n][0] - sum(donde[grupos[-1][-1]]) < _HUECO_MAXIMO:
            grupos[-1].append(n)
        else:
            grupos.append([n])
    teselas = {}
    for grupo in grupos:
        inicio = donde[grupo[0]][0]
        bloque = _rango(cliente, url, inicio, sum(donde[grupo[-1]]) - inicio)
        for n in grupo:
            desde, largo = donde[n]
            teselas[n] = LZWDecode.decode(bloque[desde - inicio : desde - inicio + largo])
    return teselas


def claves_mensuales(cliente: httpx.Client) -> tuple[dict[str, tuple[str, str]], set[str]]:
    """Month (YYYYMM) -> object keys of (avg_rade9, n_cf), Suomi NPP before NOAA-20.

    Also the months published without `n_cf`, which cannot be used.
    """
    claves: set[str] = set()
    parametros = {"list-type": "2", "prefix": "composites/"}
    while True:
        texto = cliente.get(BUCKET, params=parametros).text
        claves.update(c.split("<")[0] for c in texto.split("<Key>")[1:])
        if "<NextContinuationToken>" not in texto:
            break
        token = texto.split("<NextContinuationToken>")[1].split("<")[0]
        parametros["continuation-token"] = token
    meses: dict[str, tuple[str, str]] = {}
    sin_conteo: set[str] = set()
    # "j01_..." sorts before "npp_...", so NPP overwrites it when both exist.
    for clave in sorted(claves):
        if "slcorr" not in clave or not clave.endswith("avg_rade9.tif"):
            continue
        conteo = clave.replace("avg_rade9", "n_cf")
        anio_mes = clave.split("/")[1].split("_")[1]
        if conteo in claves:
            meses[anio_mes] = (clave, conteo)
        else:  # 2017-10 and 2017-11
            sin_conteo.add(anio_mes)
    return meses, sin_conteo - set(meses)


def leer_mes(
    claves: tuple[str, str], teselas: Teselas, cliente: httpx.Client
) -> tuple[array, array]:
    """Radiance and cloud-free count of every parish pixel in one month."""
    valores, conteos = array("f"), array("H")
    destinos: tuple[array, array] = (valores, conteos)
    for clave, destino in zip(claves, destinos, strict=True):
        datos = leer_teselas(cliente, BUCKET + clave, sorted(teselas))
        for numero, dentro in sorted(teselas.items()):
            crudo = datos[numero]
            # Counts are 16-bit in most months and 8-bit in some.
            tipo = "f" if destino.typecode == "f" else "B" if len(crudo) == TESELA**2 else "H"
            completa = array(tipo, crudo)
            destino.extend(completa[i] for i in dentro)
    return valores, conteos


def _guardar_mes(cache: Path, teselas: Teselas, mes: tuple[str, tuple[str, str]]) -> str:
    anio_mes, claves = mes
    archivo = cache / f"{anio_mes}.bin"
    if not archivo.exists():
        with httpx.Client(timeout=120, transport=httpx.HTTPTransport(retries=4)) as cliente:
            valores, conteos = leer_mes(claves, teselas, cliente)
        parcial = archivo.with_suffix(".tmp")
        parcial.write_bytes(zlib.compress(valores.tobytes() + conteos.tobytes(), 1))
        parcial.replace(archivo)
    return anio_mes


def cargar_mes(cache: Path, anio_mes: str) -> tuple[array, array]:
    datos = zlib.decompress((cache / f"{anio_mes}.bin").read_bytes())
    corte = len(datos) * 4 // 6  # 4 bytes of radiance and 2 of count per pixel
    return array("f", datos[:corte]), array("H", datos[corte:])


def anual(meses: list[tuple[array, array]]) -> tuple[list[float], list[int]]:
    """Each pixel's year: the median of its cloud-free months, and how many there were.

    The median drops short-lived lights (fires, flashes, a bad month). Below
    UMBRAL it is set to zero: that is the sensor's background, which otherwise
    adds up to a large false total over big unlit parishes. A pixel never
    observed in the year is NaN.
    """
    anio, observados = [], []
    valores = zip(*(v for v, _ in meses), strict=True)
    conteos = zip(*(n for _, n in meses), strict=True)
    for del_pixel, vistos in zip(valores, conteos, strict=True):
        s = sorted(compress(del_pixel, vistos))
        k = len(s)
        mediana = (s[(k - 1) // 2] + s[k // 2]) / 2 if k else math.nan
        anio.append(0.0 if mediana < UMBRAL else mediana)
        observados.append(k)
    return anio, observados


def mensual(mes: tuple[array, array], pixeles: list[int]) -> tuple[float | None, int]:
    """One parish's month: radiance summed over the observed pixels, and their percent."""
    valores, conteos = mes
    vistos = [valores[i] for i in pixeles if conteos[i]]
    if not vistos:
        return None, 0
    suma = sum(v for v in vistos if v >= UMBRAL)
    return round(suma, 1 if suma < 100 else None), round(100 * len(vistos) / len(pixeles))


def _escribir(archivo: Path, datos: dict) -> None:
    archivo.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"{archivo}: {archivo.stat().st_size} bytes", file=sys.stderr)


def _parroquias(cache: Path) -> dict[str, Anillos]:
    archivo = cache / "adm3.zip"
    if not archivo.exists():
        with httpx.Client(timeout=600, follow_redirects=True) as cliente:
            archivo.write_bytes(cliente.get(LIMITES_URL).raise_for_status().content)
    with zipfile.ZipFile(archivo) as comprimido:
        capa = json.loads(comprimido.read("ecu_admin3.geojson"))
    parroquias = {}
    for feature in capa["features"]:
        codigo = feature["properties"]["adm3_srcid"].removeprefix("EC")
        geometria = feature["geometry"]
        poligonos = geometria["coordinates"]
        if geometria["type"] == "Polygon":
            poligonos = [poligonos]
        parroquias[_RECODIFICADAS.get(codigo, codigo)] = [a for p in poligonos for a in p]
    return parroquias


def main() -> None:
    argumentos = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    argumentos.add_argument("cache", type=Path, help="carpeta de trabajo")
    argumentos.add_argument("--procesos", type=int, default=8)
    opciones = argumentos.parse_args()
    cache = opciones.cache
    cache.mkdir(parents=True, exist_ok=True)

    parroquias = _parroquias(cache)
    teselas, duenos = repartir(parroquias)
    with httpx.Client(timeout=60) as cliente:
        meses, sin_conteo = claves_mensuales(cliente)
    with ProcessPoolExecutor(opciones.procesos) as grupo:
        for hecho in grupo.map(partial(_guardar_mes, cache, teselas), sorted(meses.items())):
            print(hecho, file=sys.stderr)

    # The last year may be partial: `meses_con_compuesto` says how many it has.
    anios = sorted({int(m[:4]) for m in meses})
    series: dict[str, list[list[float | None]]] = {codigo: [] for codigo in duenos}
    por_mes: dict[str, dict[str, list]] = {c: {"suma": [], "cobertura": []} for c in duenos}
    meses_por_anio = {}
    for anio in anios:
        del_anio = sorted(m for m in meses if m.startswith(str(anio)))
        meses_por_anio[anio] = len(del_anio)
        leidos = [cargar_mes(cache, m) for m in del_anio]
        medianas, observados = anual(leidos)
        for codigo, pixeles in duenos.items():
            for mes in leidos:
                suma, cobertura = mensual(mes, pixeles)
                por_mes[codigo]["suma"].append(suma)
                por_mes[codigo]["cobertura"].append(cobertura)
            vistos = [medianas[i] for i in pixeles if observados[i]]
            if not vistos:
                series[codigo].append([None, None, 0.0, 0.0])
                continue
            series[codigo].append(
                [
                    # Pixels never observed are left out: the coverage says how many.
                    round(sum(vistos), 1),
                    sum(v > 0 for v in vistos),
                    round(100 * len(vistos) / len(pixeles), 1),
                    round(sum(observados[i] for i in pixeles) / len(vistos), 1),
                ]
            )
        print(anio, file=sys.stderr)

    # Every calendar month up to the last one published, and why some are empty.
    ultimo = max(meses)
    sin_dato = {
        f"{a}-{m:02d}": "publicado sin conteo de observaciones sin nubes"
        if f"{a}{m:02d}" in sin_conteo
        else "sin compuesto en la fuente"
        for a in anios
        for m in range(1, 13)
        if f"{a}{m:02d}" <= ultimo and f"{a}{m:02d}" not in meses
    }
    mensuales = {
        "meses": [f"{m[:4]}-{m[4:]}" for m in sorted(meses)],
        "sin_dato": sin_dato,
        "parroquias": dict(sorted(por_mes.items())),
    }
    _escribir(SALIDA_MENSUAL, mensuales)
    salida = {
        "generado": datetime.now(UTC).date().isoformat(),
        "anios": anios,
        "meses_con_compuesto": meses_por_anio,
        "columnas": ["suma", "pixeles_con_luz", "cobertura_pct", "meses_observados"],
        "umbral": UMBRAL,
        "parroquias": {
            codigo: {"pixeles": len(duenos[codigo]), "serie": series[codigo]}
            for codigo in sorted(series)
        },
    }
    _escribir(SALIDA, salida)


if __name__ == "__main__":
    main()
