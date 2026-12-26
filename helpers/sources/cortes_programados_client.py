"""Client for the planned-maintenance outage notices of three distributors,
documented in docs/RESEARCH.md § Distribuidoras — cortes de mantenimiento
vigentes y archivo de crisis (Trigésimo quinta pasada, re-checked
2026-10-26).

Unlike the EEQ and Centrosur crisis archives (one PDF per schedule), these
are routine maintenance notices, one per job:

- Emelnorte (Imbabura, Carchi, north of Pichincha): WordPress category 7
  "Trabajos Programados", ~310 posts since April 2024. The body is plain
  text: a motive heading, then `FECHA(S):`, `HORA: DE 08:00 A 10:00` and
  `SECTORES AFECTADOS:`. Large jobs (substation maintenance) publish the
  schedule only as images; those notices come back with the image links
  and no rows.
- ElecGalápagos: WordPress categories 77/78/79 (San Cristóbal, Santa Cruz,
  Isabela), ~350 posts since December 2021, almost daily. One `Fecha:` and
  then one block per job: `De 09H00 a 12H00`, `Sector(es):`, `Instituciones
  afectadas:` and the motive.
- EEASA (Tungurahua, Pastaza, part of Napo and Morona Santiago): the page
  moved to `/trabajos-programados/` (the old `/suspensiones-programadas/`
  is a 404 served as 200). Server-rendered cards (`Fecha / Horario / Sector
  / Motivo`) for the coming days only; `wp-json` needs authorization, so
  there is no archive.

Each notice is one `archivo` for get_cortes_horarios: the WordPress post id
for Emelnorte and ElecGalápagos, `vigentes` for EEASA's single page.
"""

from __future__ import annotations

import asyncio
import json
import re
from html import unescape
from typing import Any

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.http_client import retry
from helpers.text_utils import strip_accents as _strip

_POSTS = 100

_FUENTES: dict[str, dict[str, Any]] = {
    "emelnorte": {
        "source": "Emelnorte — Trabajos Programados (Imbabura, Carchi, norte de Pichincha)",
        "url": (
            "https://www.emelnorte.com/wp-json/wp/v2/posts?categories=7"
            f"&per_page={_POSTS}&_fields=id,date,link,title,content,categories"
        ),
    },
    "elecgalapagos": {
        "source": "ElecGalápagos — Mantenimientos Programados (San Cristóbal, Santa Cruz, Isabela)",
        "url": (
            "https://www.elecgalapagos.com.ec/wp-json/wp/v2/posts?categories=77,78,79"
            f"&per_page={_POSTS}&_fields=id,date,link,title,content,categories"
        ),
    },
    "eeasa": {
        "source": "EEASA — Trabajos Programados (Tungurahua, Pastaza, Napo, Morona Santiago)",
        "url": "https://www.eeasa.com.ec/trabajos-programados/",
    },
}
_ISLAS = {77: "San Cristóbal", 78: "Santa Cruz", 79: "Isabela"}

# New notices land several times a week; half an hour keeps a day's
# questions on one fetch without missing a same-day notice for long.
_cache = TtlCache(ttl_seconds=1800.0, max_entries=8)
_locks: dict[str, asyncio.Lock] = {}

_TAG_RE = re.compile(r"<[^>]+>")
_SHORTCODE_RE = re.compile(r"\[/?vc_[^\]]*\]")
_HORA_RE = re.compile(
    r"(?:de\s+)?(\d{1,2})\s*[:hH]\s*(\d{2})\s*(?:a|hasta|[-–—])\s*(\d{1,2})\s*[:hH]\s*(\d{2})",
    re.IGNORECASE,
)
_HORA_SOLA_RE = re.compile(
    r"^\s*\d{1,2}\s*[:hH]\s*\d{2}\s*(?:a|hasta|[-–—])\s*\d{1,2}\s*[:hH]\s*\d{2}\s*$", re.IGNORECASE
)
# A line that opens a job although its time has a typo ("De 14H30 a 16H0");
# matched without accents and in lower case.
_HORA_ERRATA_RE = re.compile(
    r"^(?:de|desde)\s+(?:las\s+)?\d{1,2}"
    r"(?:\s*[:h](?![a-z]).*\d|\s*(?:a|hasta|[-–—])\s*(?:las\s+)?\d{1,2}\s*[:h](?![a-z]))"
    r"|^\d{1,2}\s*[:h][\dho:\s]*(?:a|hasta|[-–—])[\dho:\s]*$"
)
_HORA_PUNTO_RE = re.compile(r"(\d{1,2})\s*[:hH]\s*(\d{2})")
_DIA_RE = re.compile(r"^(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b")
_IMG_RE = re.compile(r'<a href="(https?://[^"]+\.(?:png|jpe?g|webp))"', re.IGNORECASE)
# An <img> on its own; the one inside a link to an image is only its thumbnail.
_IMG_ENLACE_RE = re.compile(
    _IMG_RE.pattern + r"[^>]*>.*?</a>",
    re.IGNORECASE | re.DOTALL,
)
_IMG_SUELTA_RE = re.compile(
    r'<img[^>]+?src="(https?://[^"?]+\.(?:png|jpe?g|webp)(?:\?[^"]*)?)"', re.IGNORECASE
)
_EEASA_CARD_RE = re.compile(r'<div class="card-body">(.*?)</div>', re.DOTALL)
# The page heading: with it and no cards there are no notices; without it the
# answer is a 404 or maintenance page served as 200.
_EEASA_PAGE_RE = re.compile(r"eeasa-page-title[^>]*>\s*Trabajos Programados", re.IGNORECASE)
_EEASA_FIELD_RE = re.compile(r"<strong>\s*([^<:]+):\s*</strong>(.*?)</(?:h5|p)>", re.DOTALL)


def _lines(html: str) -> list[str]:
    text = unescape(_TAG_RE.sub("\n", _SHORTCODE_RE.sub("", html)))
    lines: list[str] = []
    for line in text.split("\n"):
        line = " ".join(line.split())
        if not line:
            continue

        # "FECHAS" and ": lunes 15 de junio" can land on separate lines.
        if line.startswith(":") and lines:
            lines[-1] += line
        else:
            lines.append(line)
    return lines


def _horarios(text: str) -> list[str]:
    return [f"{int(a):02d}:{b}-{int(c):02d}:{d}" for a, b, c, d in _HORA_RE.findall(text)]


def _imagenes(html: str) -> list[str]:
    sueltas = _IMG_SUELTA_RE.findall(_IMG_ENLACE_RE.sub("", html))
    return sorted({*_IMG_RE.findall(html), *sueltas})


def _abre_trabajo(line: str) -> bool:
    """Whether the line is a job's time line, readable or with a typo."""
    texto = _strip(line)
    if _horarios(line):
        return texto.startswith(("de ", "desde ")) or bool(_HORA_SOLA_RE.match(line))
    return bool(_HORA_ERRATA_RE.match(texto))


def _label(line: str, *labels: str) -> str | None:
    """The value after `LABEL:` when the line starts with one of the labels
    and a colon (accent/case-insensitive), "" when the value is on the next
    line. "Sector Gruta del Socavón" has no colon, so it is a value."""
    head, colon, value = line.partition(":")
    if not colon:
        return None
    key = _strip(head)
    # Optional plural "s" ("FECHAS", "Sectores") and stray spaces before ":".
    if any(key.rstrip("s ") == label or key.startswith(label) for label in labels):
        return value.strip()
    return None


_ETIQUETAS_SECTORES = ("sector", "sectores", "sectores afectados")


def _parse_emelnorte(post: dict[str, Any]) -> dict[str, Any]:
    html = post["content"]["rendered"]
    lines = _lines(html)
    motivo: list[str] = []
    campos: dict[str, list[str]] = {}
    trabajos: list[dict[str, list[str]]] = []
    actual: str | None = None
    for line in lines:
        for clave, etiquetas in (
            ("fecha", ("fecha",)),
            ("hora", ("hora",)),
            ("sectores", ("sectores afectados", "sector")),
        ):
            value = _label(line, *etiquetas)
            if value is not None:
                # "Sector Sur: La Merced" inside the list is one more sector,
                # not a new label that replaces the ones already read.
                if clave == actual == "sectores":
                    sola = _strip(line.partition(":")[0]).strip() in _ETIQUETAS_SECTORES
                    if texto := (value if sola else line):
                        campos[actual].append(texto)
                    break
                # One notice can list several jobs, each with its own HORA and
                # sectors (11318, 2026-12-18); a repeated label starts the next
                # one, which keeps the date until it prints another.
                if clave in campos and clave != "sectores" and "hora" in campos:
                    trabajos.append(campos)
                    campos = {"fecha": campos.get("fecha", [])}
                actual = clave
                campos[actual] = [value] if value else []
                break
        else:
            if actual is None:
                motivo.append(line)
            elif not line.startswith("Pedimos disculpas") and line != "DIRECCIÓN DE DISTRIBUCIÓN":
                campos.setdefault(actual, []).append(line)

    if "hora" not in campos:
        return {"filas": [], "imagenes": _imagenes(html), "motivo": " ".join(motivo) or None}

    trabajos.append(campos)
    return {
        "filas": [
            {
                "pagina": 1,
                "fecha_texto": " ".join(t.get("fecha", [])),
                "horario": _horarios(" ".join(t.get("hora", []))),
                "sectores": " ".join(
                    s for s in t.get("sectores", []) if not s.startswith("Pedimos disculpas")
                ),
                "motivo": " ".join(motivo).strip('“”" ') or None,
            }
            for t in trabajos
        ],
        "imagenes": [],
    }


def _parse_elecgalapagos(post: dict[str, Any]) -> dict[str, Any]:
    html = post["content"]["rendered"]
    lines = _lines(html)
    isla = next((_ISLAS[c] for c in post.get("categories") or [] if c in _ISLAS), None)
    fecha = ""
    filas: list[dict[str, Any]] = []

    def nueva_fila(horario: list[str], texto: str = "") -> None:
        filas.append(
            {
                "pagina": 1,
                "fecha_texto": fecha,
                "horario": horario,
                "zona": isla,
                "sectores": "",
                "instituciones": None,
                "motivo": None,
            }
        )
        if not horario and texto:
            filas[-1]["nota"] = f"Hora no reconocida; el aviso dice «{texto}»."

    def asignar(clave: str, value: str) -> None:
        nonlocal fecha
        if clave in ("fecha", "fecha_inicio"):
            fecha = value
        elif clave == "hora":
            nueva_fila(_horarios(value), value)
        elif clave == "hora_inicio":
            nueva_fila([])
            filas[-1]["_inicio"] = value
        elif clave == "hora_fin" and filas:
            texto_inicio = filas[-1].pop("_inicio", "") or ""
            inicio = _HORA_PUNTO_RE.search(texto_inicio)
            fin = _HORA_PUNTO_RE.search(value)
            if inicio and fin:
                filas[-1]["horario"] = [
                    f"{int(inicio[1]):02d}:{inicio[2]}-{int(fin[1]):02d}:{fin[2]}"
                ]
            elif not filas[-1]["horario"]:
                filas[-1]["nota"] = (
                    f"Hora no reconocida; el aviso dice «{texto_inicio}» a «{value}»."
                )
        elif clave == "fecha_fin" and filas:
            filas[-1]["fecha_fin"] = value
        elif clave == "fecha_fin":
            fecha = f"{fecha} al {value}"
        elif clave == "sectores" and filas and filas[-1]["sectores"]:
            # A second sector without a time line in between: showing it under
            # the previous job's hours, or in place of its sector, would be wrong.
            nueva_fila([])
            filas[-1]["sectores"] = value
            filas[-1]["nota"] = (
                "El aviso no trae una hora reconocible para este sector; "
                "puede ser la de la fila anterior."
            )
        elif filas:
            filas[-1][clave] = value

    # Three layouts: "De 09H00 a 12H00" opening each job (2025 on),
    # "Hora:" / "Sector:" / "Actividades:" labels, or "Hora de inicio/fin"
    # for jobs that run overnight. A label with nothing after the colon, or
    # a date cut after the weekday ("Viernes,"), continues on the next line.
    etiquetas = (
        ("fecha_inicio", "fecha de inicio"),
        ("fecha_fin", "fecha de fin"),
        ("hora_inicio", "hora de inicio"),
        ("hora_fin", "hora de fin"),
        ("fecha", "fecha"),
        ("hora", "hora"),
        ("sectores", "sector"),
        ("instituciones", "instituciones"),
        ("motivo", "actividades"),
    )
    pendiente: str | None = None
    previo = ""
    for line in lines:
        clave, value = next(
            ((k, v) for k, label in etiquetas if (v := _label(line, label)) is not None),
            (None, None),
        )
        if pendiente:
            # The next line is the value, unless the label was left blank and
            # that line is another label or the next job's time.
            es_hora = pendiente.startswith("hora")
            if clave in (None, pendiente) and (es_hora or not _abre_trabajo(line)):
                asignar(pendiente, f"{previo} {line}".strip())
                pendiente, previo = None, ""
                continue
            if es_hora or previo:
                asignar(pendiente, previo)
            pendiente, previo = None, ""

        if clave is not None:
            if not value or (clave.startswith("fecha") and value.endswith(",")):
                pendiente, previo = clave, value or ""
            else:
                asignar(clave, value)
            continue

        # The oldest layout drops the labels: "Viernes 14/08/2026", then
        # "08H00 a 12H00" on its own line.
        if _abre_trabajo(line):
            nueva_fila(_horarios(line), line)
        elif _DIA_RE.match(_strip(line)) and len(line) < 60:
            fecha = line
        elif filas:
            filas[-1]["motivo"] = " ".join(filter(None, (filas[-1]["motivo"], line)))
    for fila in filas:
        inicio = fila.pop("_inicio", None)
        if inicio:
            fila["nota"] = f"El aviso no trae la hora de fin; la de inicio dice «{inicio}»."
    if not filas:
        return {"filas": [], "imagenes": _imagenes(html)}
    return {"filas": filas, "imagenes": []}


def _parse_eeasa(html: str) -> list[dict[str, Any]]:
    filas = []
    for card in _EEASA_CARD_RE.findall(html):
        campos = {
            _strip(k): " ".join(unescape(_TAG_RE.sub(" ", v)).replace("ü", " ").split())
            for k, v in _EEASA_FIELD_RE.findall(card)
        }
        if "fecha" not in campos:
            continue
        filas.append(
            {
                "pagina": 1,
                "fecha_texto": campos["fecha"],
                "horario": _horarios(campos.get("horario", "")),
                "sectores": campos.get("sector", ""),
                "motivo": campos.get("motivo"),
            }
        )
    return filas


async def _fetch(distribuidora: str) -> Any:
    cached = _cache.get(distribuidora)
    if cached is not None:
        return cached
    lock = _locks.setdefault(distribuidora, asyncio.Lock())
    async with lock:
        cached = _cache.get(distribuidora)
        if cached is not None:
            return cached
        # One dropped connection (seen 2026-12-17 on EEASA, fine on the next
        # call) should not fail the whole request.
        content, truncated = await retry(
            lambda: download_bytes(_FUENTES[distribuidora]["url"]),
            label=f"cortes {distribuidora}",
        )
        if truncated:
            raise ValueError(f"La respuesta de {distribuidora} superó el límite de descarga.")
        text = content.decode("utf-8", errors="replace")
        if distribuidora == "eeasa":
            data = _parse_eeasa(text)
            if not data and (_EEASA_CARD_RE.search(text) or not _EEASA_PAGE_RE.search(text)):
                raise ValueError(
                    "La página de Trabajos Programados de EEASA no trae la lista de avisos "
                    "(¿mantenimiento o cambio de diseño?). No significa que no haya cortes."
                )
        else:
            try:
                data = json.loads(text)
            except json.JSONDecodeError as e:
                # Seen 2026-11-10 on the GitHub runner: Emelnorte's WordPress
                # answered the posts API with HTTP 202 and an empty body (a
                # bot challenge for datacenter IPs) while the same URL
                # returned JSON from a home connection.
                raise ValueError(
                    f"El sitio de {distribuidora} devolvió una respuesta vacía o "
                    "no válida en lugar de la lista de avisos (posible bloqueo "
                    "de bots); reintenta en unos minutos."
                ) from e
        _cache.set(distribuidora, data)
        return data


async def search(distribuidora: str, query: str = "") -> dict[str, Any]:
    """List the utility's latest notices (EEASA: its one page of current
    notices), filtered by free text against the title and body."""
    fuente = _FUENTES[distribuidora]
    data = await _fetch(distribuidora)
    q = _strip(query)
    if distribuidora == "eeasa":
        archivos = [
            {
                "archivo": "vigentes",
                "titulo": f"Trabajos programados vigentes ({len(data)} aviso(s))",
                "fecha": None,
                "url": fuente["url"],
            }
        ]
        if q and not any(q in _strip(f"{f['fecha_texto']} {f['sectores']}") for f in data):
            archivos = []
        total = 1
    else:
        archivos = [
            {
                "archivo": str(p["id"]),
                "titulo": unescape(p["title"]["rendered"]),
                "fecha": p["date"][:10],
                "url": p["link"],
            }
            for p in data
            if not q or q in _strip(f"{p['title']['rendered']} {p['content']['rendered']}")
        ]
        total = len(data)
    return {
        "total": len(archivos),
        "total_en_archivo": total,
        "source": fuente["source"],
        "url_fuente": fuente["url"],
        "archivos": archivos,
    }


async def get_horarios(distribuidora: str, archivo: str, query: str = "") -> dict[str, Any]:
    """Rows of one notice: date, time blocks, sectors and motive."""
    fuente = _FUENTES[distribuidora]
    data = await _fetch(distribuidora)
    nota = None
    formato = "texto"
    if distribuidora == "eeasa":
        filas, url, imagenes = data, fuente["url"], []
        if not filas:
            nota = "La página de EEASA no lista avisos vigentes en este momento."
    else:
        post = next((p for p in data if str(p["id"]) == archivo.strip()), None)
        if post is None:
            raise ValueError(
                f"Aviso '{archivo}' no está entre los {len(data)} más recientes de "
                f"{distribuidora}; usa un archivo de search_cortes."
            )
        parser = _parse_emelnorte if distribuidora == "emelnorte" else _parse_elecgalapagos
        parsed = parser(post)
        filas, url, imagenes = parsed["filas"], post["link"], parsed["imagenes"]
        if not filas and imagenes:
            formato = "imagen"
            motivo = f" ({parsed['motivo']})" if parsed.get("motivo") else ""
            nota = (
                f"No se reconoció un horario en el texto del aviso{motivo}; parece publicado solo "
                "como imagen. No significa que no haya cortes: revisa los enlaces de `imagenes`."
            )
        elif not filas:
            formato = "ilegible"
            nota = (
                "No se reconoció ningún horario en este aviso (¿cambió el formato?); no significa "
                "que no haya cortes. Revísalo en su enlace."
            )

    q = _strip(query)
    matched = [
        f
        for f in filas
        if not q or q in _strip(f"{f['sectores']} {f.get('zona') or ''} {f.get('motivo') or ''}")
    ]
    return {
        "total": len(matched),
        "total_en_archivo": len(filas),
        "paginas": 1,
        "url": url,
        "formato": formato,
        "nota": nota,
        "imagenes": imagenes,
        "filas": matched,
    }
