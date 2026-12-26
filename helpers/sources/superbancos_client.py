"""Client for the Superintendencia de Bancos' statistics portal
(superbancos.gob.ec/estadisticas/portalestudios/), a WordPress site distinct
from the institutional site (/bancos/). No CKAN organization exists for this
source and there is no "datos abiertos" section anywhere on the domain.

Twelve sections are scraped here. The first four have page-specific
parsing, all sharing the same TablePress-based table markup (Elementor +
the "TablePress" plugin), except the calendar which uses a small "feature
list" widget instead:

- boletines_financieros: monthly financial bulletins (/bancos/).
- servicios_financieros: cards, ATMs, non-bank correspondents, offices
  (/servicios-financieros/).
- informacion_historica: comparative annual behavior of public banks/CFN/
  BanEcuador/Banco de Desarrollo, plus Reporte de Estabilidad Financiera
  (/informacion-historica/).
- calendario_estadistico: 1-2 current-year publication calendars, linked
  from the portal home page footer.

boletines_financieros also merges in the years the static table misses,
via the site's "WP Cloud Plugin — Share-one-Drive" widget
(wp-content/plugins/onedrive) that lazy-loads recent years from a OneDrive
folder client-side. That widget's AJAX protocol WAS reverse-engineered
2026-08-30 by driving it in a real browser and capturing the request it
fires: POST wp-admin/admin-ajax.php, action=shareonedrive-get-filelist,
with listtoken/account_id/drive_id (from the widget's data-* attributes)
and _ajax_nonce (from the page's inline `ShareoneDrive_vars.refresh_nonce`)
-- all four values are embedded in the page's own static HTML, so no
browser or session/cookie is needed to replicate it (verified with a bare
httpx.post, no cookies). The download URLs it returns are themselves a
same-site admin-ajax.php proxy (action=shareonedrive-download), not
short-lived Microsoft Graph signed URLs -- they are stable, confirmed by
requesting the same URL twice. See _wpcp_list_year_folders/_wpcp_get_filelist
below.

servicios_financieros embeds *three* separate OneDrive widgets (distinct
listtoken per widget), extended 2026-08-31 via _wpcp_servicios_financieros_recientes/
_wpcp_crawl_tree, a generalization of the boletines logic for trees of
unknown depth: "Estadísticas Generales" (the richest -- 9 numbered
categories, each organized by year; this is the "Estadísticas Puntos de
Atención" consolidation the page's own text says superseded the static
tables from mayo 2021), "Solicitudes de Servicios Financieros, Canales y
Medios de Pago" (service registration form templates, not statistics),
and "Resoluciones de Servicios Financieros, Tarjetas y Canales"
(regulatory resolutions -- this was the roadmap's long-standing
"Resoluciones y Circulares, AJAX-blocked" item). Unlike
boletines_financieros' flat "Año NNNN" folders, the root call here
already returns the FULL tree flattened with parent pointers (confirmed
live), so the crawler queries every node it reveals rather than assuming
one level of nesting, and tags each result's "grupo" with the full
breadcrumb path (categories repeat child folder names like "Otros Años"
across multiple branches, so the bare name alone would collide).
informacion_historica has no such widget at all. Do not describe
boletines_financieros' or servicios_financieros' coverage as
complete/unbounded -- both now span their static archive tables plus
every OneDrive folder found live, which is still whatever the portal has
actually uploaded, not a guarantee of month-by-month completeness.

A second real bug was caught the same way as the data-name one below,
by inspecting live output rather than trusting the regex match count:
the "entry_link" display anchor's class depends on whether OneDrive can
preview the file inline (entry_action_download for non-previewable types
like ZIP; ilightbox-group for previewable ones like XLSX/PDF -- most of
servicios_financieros' files are XLSX). A regex anchored to one class
variant silently dropped ~35% of real files with a logged-but-easy-to-miss
warning per entry. Fixed by targeting the OTHER anchor every file entry
has regardless of type: a dedicated download-button
(class='entry_action_download ', no "entry_link" prefix) whose own
"download='...'" attribute gives the filename with extension directly.

The eight sections added 2026-11-04 (indicadores_solidez, volumen_credito,
boletines_series, boletines_otras_entidades, cartera_depositos,
finanzas_verdes, seguridad_social, estudios) go through one generic path,
_pagina_generica: every TablePress table plus every OneDrive widget on each
of the section's pages, crawled to full depth (the widget tree is lazy, so
grandchild folders only appear in their parent's response), with grupo
prefixed by the page label and the widget's heading (an Elementor heading,
or on estudios-y-analisis the title of the "advanced tabs" panel holding
the widget). Mapped live 2026-11-04 (docs/RESEARCH.md § Trigésimo sexta
pasada). Left out on purpose: /visualizadores/ (Power BI embeds only) and
the balances-generales/patrimonio-tecnico pages, which are PrimeFaces query
forms on appweb.superbancos.gob.ec whose download sits behind a reCAPTCHA
(checked 2026-11-04), so they are out of scope.

The same day the plugin started answering 200 with an empty body unless the
AJAX call carries the site's Origin (or the page as Referer), which had
silently cut both older OneDrive-backed sections back to their static
tables; _wpcp_get_filelist now sends both.

Files are never downloaded here — only metadata and the direct URL, same
pattern as helpers/sources/sipa_client.py (some boletines are 5+ MB ZIPs, well over
this project's 5 MB cap). The OneDrive download-proxy URLs are the one
exception to "URL carries the file extension" -- format is derived from
the file name instead for those entries.
"""

from __future__ import annotations

import asyncio
import logging
import re
from html import unescape
from typing import Any
from urllib.parse import urlparse

import httpx

from helpers.cache import TtlCache
from helpers.csv_reader import download_bytes
from helpers.http_client import base_client, os_trust_client
from helpers.logging import MAIN_LOGGER_NAME
from helpers.tls import should_retry_with_os_trust
from helpers.user_agent import USER_AGENT

logger = logging.getLogger(MAIN_LOGGER_NAME)

_BASE = "https://www.superbancos.gob.ec/estadisticas/portalestudios"

_SECCIONES: list[dict[str, str]] = [
    {
        "seccion": "boletines_financieros",
        "nombre": "Boletines Financieros Mensuales (1997-2008 estático + años recientes vía OneDrive)",
        "url": f"{_BASE}/bancos/",
    },
    {
        "seccion": "servicios_financieros",
        "nombre": (
            "Servicios Financieros — tarjetas, oficinas, cajeros, corresponsales "
            "(estático hasta ~abril 2021) + Estadísticas Generales/Solicitudes/"
            "Resoluciones vía OneDrive (más recientes)"
        ),
        "url": f"{_BASE}/servicios-financieros/",
    },
    {
        "seccion": "informacion_historica",
        "nombre": (
            "Información Histórica — comportamiento financiero anual "
            "(banca pública/CFN/BanEcuador/Banco de Desarrollo) y "
            "Reporte de Estabilidad Financiera"
        ),
        "url": f"{_BASE}/informacion-historica/",
    },
    {
        "seccion": "calendario_estadistico",
        "nombre": "Calendario Estadístico (año vigente y anterior)",
        "url": f"{_BASE}/",
    },
    {
        "seccion": "indicadores_solidez",
        "nombre": (
            "Indicadores de Solidez Financiera — un XLSX acumulado por año con "
            "series mensuales desde enero 2003: balance, PyG, CAMEL, morosidad, "
            "liquidez, solvencia y tablas FSI del FMI (~9 MB)"
        ),
        "url": f"{_BASE}/volumen-de-credito-2/",
    },
    {
        "seccion": "volumen_credito",
        "nombre": "Volumen de Crédito — mensual 2021 en adelante y por género (ZIP de 4-27 MB)",
        "url": f"{_BASE}/volumen-de-credito/",
    },
    {
        "seccion": "boletines_series",
        "nombre": (
            "Boletines de Series Mensuales — un archivo acumulado por año y tipo "
            "de entidad (bancos privados, públicas, sociedades financieras, "
            "grupos financieros, oficinas en el exterior, casas de cambio, "
            "almaceneras, CTH)"
        ),
        "url": f"{_BASE}/boletines-de-series-mensuales/",
        "paginas": [
            ("Bancos privados", f"{_BASE}/bancos-2/"),
            ("Instituciones públicas", f"{_BASE}/instituciones-publicas-2/"),
            ("Sociedades financieras", f"{_BASE}/sociedades-financieras-2/"),
            (
                "Grupos financieros",
                f"{_BASE}/boletines-financieros-mensuales/grupos-financieros-2/",
            ),
            (
                "Oficinas subsidiarias en el exterior",
                f"{_BASE}/boletines-de-series-mensuales/oficinas-subsidiarias-en-el-exterior/",
            ),
            ("Casas de cambio", f"{_BASE}/boletines-financieros-mensuales/casas-de-cambio-2/"),
            ("Almaceneras", f"{_BASE}/almaceneras-2/"),
            ("Compañías de titularización hipotecaria (CTH)", f"{_BASE}/cth-2/"),
        ],
    },
    {
        "seccion": "boletines_otras_entidades",
        "nombre": (
            "Boletines Financieros Mensuales de otras entidades — públicas, "
            "sociedades financieras, grupos financieros, oficinas en el exterior, "
            "casas de cambio, almaceneras (estático 2000-2021 + OneDrive)"
        ),
        "url": f"{_BASE}/boletines-financieros-mensuales/",
        "paginas": [
            ("Instituciones públicas", f"{_BASE}/instituciones-publicas/"),
            ("Sociedades financieras", f"{_BASE}/sociedades-financieras/"),
            (
                "Grupos financieros",
                f"{_BASE}/boletines-financieros-mensuales/grupos-financieros/",
            ),
            (
                "Oficinas subsidiarias en el exterior",
                f"{_BASE}/boletines-financieros-mensuales/oficinas-subsidiarias-en-el-exterior-2/",
            ),
            ("Casas de cambio", f"{_BASE}/boletines-financieros-mensuales/casas-de-cambio/"),
            ("Almaceneras", f"{_BASE}/almaceneras-2-2/"),
        ],
    },
    {
        "seccion": "cartera_depositos",
        "nombre": (
            "Cartera y Depósitos (CAPCOL) — captaciones y colocaciones de bancos "
            "privados (2014+), instituciones públicas (2016+) y sociedades "
            "financieras (2021)"
        ),
        "url": f"{_BASE}/captaciones-y-colocaciones-capcol/",
        "paginas": [
            ("Bancos privados", f"{_BASE}/capcol-bancos/"),
            ("Instituciones públicas", f"{_BASE}/capcol-instituciones-publicas/"),
            ("Sociedades financieras", f"{_BASE}/capcol-sociedades-financieras/"),
        ],
    },
    {
        "seccion": "finanzas_verdes",
        "nombre": "Finanzas Verdes — un ZIP por año, 2023 en adelante",
        "url": f"{_BASE}/finanzas-verdes/",
    },
    {
        "seccion": "seguridad_social",
        "nombre": (
            "Sistema de Seguridad Social — estadísticas de IESS, ISSFA, ISSPOL, "
            "SCPN y fondos complementarios (2018+), y series, fondos y boletín "
            "mensual del BIESS (2017+)"
        ),
        "url": f"{_BASE}/sistema-de-seguridad-social/",
        "paginas": [
            ("Estadísticas generales", f"{_BASE}/estadisticas-generales-seguridad-social/"),
            ("Banco del IESS (BIESS)", f"{_BASE}/informacion-banco-del-iess/"),
        ],
    },
    {
        "seccion": "estudios",
        "nombre": (
            "Estudios y Análisis — ~300 PDF 2012 en adelante: boletines de "
            "inclusión financiera, reportes de estabilidad, análisis Dupont, de "
            "cosechas y de matrices de transición, comportamiento crediticio "
            "sectorial, interconexiones, pruebas de tensión, memorias"
        ),
        "url": f"{_BASE}/estudios-y-analisis/",
    },
]
_SECCIONES_BY_KEY = {s["seccion"]: s for s in _SECCIONES}
# The first four sections keep their own page-specific parsing; the rest go
# through _pagina_generica.
_LEGACY_SECCIONES = {
    "boletines_financieros",
    "servicios_financieros",
    "informacion_historica",
    "calendario_estadistico",
}

# Section pages change a few times a year at most (a new archived year, a
# new calendar). max_entries matches the fixed key space.
_files_cache = TtlCache(
    ttl_seconds=21600.0, max_entries=len(_SECCIONES), persist="superbancos_secciones"
)
# Listings with parts missing because a page or folder failed: kept briefly,
# so a flaky portal is not crawled again on every call, and apart from
# _files_cache, so they never replace the last complete copy.
_parciales_cache = TtlCache(ttl_seconds=300.0, max_entries=len(_SECCIONES))
_fetch_lock = asyncio.Lock()

_TAG_RE = re.compile(r"<[^>]+>")
_KNOWN_FORMATS = {"XLSX", "XLSB", "XLS", "CSV", "PDF", "ZIP", "RAR", "DOCX", "DOC"}

_TABLE_RE = re.compile(r'<table id="tablepress-\d+"[^>]*>(?P<body>.*?)</table>', re.DOTALL)
_ROW_RE = re.compile(r"<tr[^>]*>(?P<row>.*?)</tr>", re.DOTALL)
_CELL_RE = re.compile(r"<(?:td|th)(?P<attrs>[^>]*)>(?P<cell>.*?)</(?:td|th)>", re.DOTALL)
_LINK_RE = re.compile(r'<a\s+href="(?P<url>[^"]+)"[^>]*>(?P<label>.*?)</a>', re.DOTALL)
_COLSPAN_RE = re.compile(r'colspan="\d+"')
_PERIODO_RE = re.compile(r"^año\b", re.IGNORECASE)

# Matched directly on the anchor text rather than a specific containing
# widget: the two calendar links observed live sit in two different
# Elementor widgets (an "icon-box" for the current year, a "feature-list"
# for the previous one) with no shared wrapper markup.
_CALENDARIO_RE = re.compile(
    r'<a\s+href="(?P<url>[^"]+)"[^>]*>\s*(?P<label>Calendario\s+Estad[ií]stico[^<]*?)\s*</a>',
    re.IGNORECASE,
)

# --- OneDrive widget ("WP Cloud Plugin — Share-one-Drive") ---
# The widget's own container div carries these as single-quoted HTML
# attributes (double quotes everywhere else on the site); the nonce lives
# in a separate inline <script> as a JSON-ish var, double-quoted as usual.
_WPCP_TOKEN_RE = re.compile(r"data-token='([0-9a-f]{32})'")
_WPCP_ACCOUNT_RE = re.compile(r"data-account-id='([0-9a-f-]{36})'")
_WPCP_DRIVE_RE = re.compile(r"data-drive-id='([^']+)'")
# WordPress nonces are 10 hex characters. This was \d+ until 2026-09-27,
# which only matched while the page's nonce happened to be all digits: the
# widget then looked absent and both sections silently fell back to their
# static tables (boletines_financieros: 13 files instead of ~224).
_WPCP_NONCE_RE = re.compile(r'"refresh_nonce":"([0-9a-f]+)"')
_WPCP_YEAR_FOLDER_RE = re.compile(r"^Año \d{4}$")
_WPCP_HEADING_RE = re.compile(r'<h3 class="elementor-heading-title[^"]*">(?P<heading>[^<]*)</h3>')
_ANY_HEADING_RE = re.compile(r"<h[2-4][^>]*>(?P<heading>[^<]{3,120})</h[2-4]>")
# Essential Addons "advanced tabs": the tab titles sit together in a nav
# list and the panels follow in the same order, so a widget inside a panel
# is titled by the nav entry with the panel's index (estudios-y-analisis
# has two such tab sets holding 8 of its 10 widgets).
_TABS_RE = re.compile(r'class="eael-advance-tabs')
_TAB_TITLE_RE = re.compile(r'<span class="eael-tab-title[^"]*"\s*>(?P<title>[^<]*)</span>')
_TAB_PANEL_RE = re.compile(r'class="clearfix eael-tab-content-item')

_WPCP_AJAX_URL = f"{_BASE}/wp-admin/admin-ajax.php"
_WPCP_CONCURRENCY = 4
# estudios-y-analisis is the largest tree (~60 folders); the cap only
# guards against a runaway tree.
_WPCP_MAX_FOLDERS = 400

# The filelist response's "html" field uses the same single-quoted-attribute
# style as the widget container. Split-then-search-per-chunk, same pattern
# as helpers/sources/sipa_client.py's accordion-item parsing, rather than one
# monolithic regex across an <a> tag that itself contains other quoted
# attributes in an unpredictable order.
#
# Every file entry has (at least) two download-ish anchors: an
# "entry_link" one whose class varies by whether OneDrive can preview the
# file inline (entry_action_download for non-previewable types like ZIP;
# ilightbox-group for previewable ones like XLSX/PDF -- confirmed live on
# servicios_financieros, where most files are XLSX), and a second,
# dedicated download-button anchor (class='entry_action_download ', note
# the leading space before the closing quote, no "entry_link" prefix)
# that's present and identically shaped across every file type observed.
# Targeting the entry_link anchor first meant a class-variant regex would
# need to chase every file type Superbancos ever uses; targeting the
# always-present download-button anchor instead needs only one pattern.
# Its own "download='...'" attribute gives the filename WITH extension
# directly -- simpler than the entry_link anchor's data-name, and not the
# outer <div class='entry file' data-name='...'> a few chars earlier,
# which is missing the extension (confirmed live) and silently broke
# format detection for every OneDrive entry until caught by inspecting
# real output, not just by the regex matching successfully.
#
# By 2026-12-25 the plugin had added role='listitem' before the class and
# stopped listing subfolders in "tree", which now holds only the path to the
# current folder: subfolders are entries of the "html" like the files. With the
# old patterns several sections came out empty or short with no warning.
_WPCP_FILE_ENTRY_SPLIT_RE = re.compile(r"<div\b[^>]*?\bclass='entry\s+file\b[^']*'")
_WPCP_FOLDER_ENTRY_RE = re.compile(
    r"<div\b[^>]*?\bclass='entry\s+folder\b[^']*'[^>]*?\bdata-id='(?P<id>[^']+)'"
    r"[^>]*?\bdata-name='(?P<name>[^']*)'"
)
_WPCP_FILE_LINK_RE = re.compile(
    r"<a class='entry_action_download '\s+href='(?P<url>[^']+)'"
    r"[^>]*?download='(?P<name>[^']*)'"
)
_WPCP_FILE_MODIFIED_RE = re.compile(
    r"<div class='entry-info-modified-date entry-info-metadata'>(?P<modified>[^<]*)</div>"
)
_WPCP_FILE_SIZE_RE = re.compile(
    r"<div class='entry-info-size entry-info-metadata'>(?P<size>[^<]*)</div>"
)


def _clean(text: str) -> str:
    return unescape(_TAG_RE.sub("", text)).strip()


def _clean_formato(url: str) -> str:
    ext = url.rsplit(".", 1)[-1].upper() if "." in url.rsplit("/", 1)[-1] else ""
    return ext if ext in _KNOWN_FORMATS else "DESCONOCIDO"


def _is_superbancos_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == "superbancos.gob.ec" or host.endswith(".superbancos.gob.ec")


def _formato_from_name(name: str) -> str:
    """Same as _clean_formato but keyed off a file name, not a URL -- the
    OneDrive download-proxy URL never carries the file's real extension."""
    ext = name.rsplit(".", 1)[-1].upper() if "." in name else ""
    return ext if ext in _KNOWN_FORMATS else "DESCONOCIDO"


_WIDGET_ILEGIBLE = "carpetas de OneDrive (no se pudo leer el widget)"


def _warn_if_widget_unparsed(html: str, fallos: list[str] | None = None) -> None:
    """A page with no widget is normal; a widget we can't parse is a markup
    change that would otherwise just shrink the results to the static
    tables, so say so in the log."""
    if "ShareoneDrive" in html:
        logger.warning(
            "Superbancos: la página tiene el widget de OneDrive pero no se "
            "pudieron leer sus parámetros (¿cambió el HTML?); se devuelven "
            "solo las tablas estáticas."
        )
        if fallos is not None:
            fallos.append(_WIDGET_ILEGIBLE)


def _extract_wpcp_params(html: str, fallos: list[str] | None = None) -> dict[str, str] | None:
    """Pull the OneDrive widget's identifying params out of a section
    page's static HTML. Returns None if the page has no such widget (or,
    on a page with more than one, of the wrong widget) -- both mean "no
    OneDrive data available here", not an error."""
    token_m = _WPCP_TOKEN_RE.search(html)
    account_m = _WPCP_ACCOUNT_RE.search(html)
    drive_m = _WPCP_DRIVE_RE.search(html)
    nonce_m = _WPCP_NONCE_RE.search(html)
    if not (token_m and account_m and drive_m and nonce_m):
        _warn_if_widget_unparsed(html, fallos)
        return None
    return {
        "listtoken": token_m.group(1),
        "account_id": account_m.group(1),
        "drive_id": drive_m.group(1),
        "nonce": nonce_m.group(1),
    }


def _tab_title(html: str, pos: int) -> str | None:
    """Title of the tab panel holding position pos, or None when pos is not
    inside a tab set (or a heading sits between the last panel and pos,
    meaning the tab set ended before it)."""
    starts = [m.start() for m in _TABS_RE.finditer(html)]
    previous = [s for s in starts if s < pos]
    if not previous:
        return None
    start = previous[-1]
    end = next((s for s in starts if s > start), len(html))
    panels = [m.start() for m in _TAB_PANEL_RE.finditer(html, start, end)]
    inside = [i for i, p in enumerate(panels) if p < pos]
    if not panels or not inside:
        return None
    if _ANY_HEADING_RE.search(html, panels[inside[-1]], pos) and inside[-1] == len(panels) - 1:
        return None
    titles = [_clean(m.group("title")) for m in _TAB_TITLE_RE.finditer(html, start, panels[0])]
    index = inside[-1]
    return titles[index] if index < len(titles) else None


def _extract_all_wpcp_widgets(html: str, fallos: list[str] | None = None) -> list[dict[str, Any]]:
    """Like _extract_wpcp_params, but for a page with more than one OneDrive
    widget (servicios_financieros has three, distinct listtoken per widget,
    confirmed live). account_id/drive_id are pulled from a window right
    after each widget's own data-token (they're on the same container div,
    in that order) rather than page-wide, so each widget gets its own
    values instead of accidentally reusing the first widget's. The nonce
    is shared page-wide (one inline ShareoneDrive_vars script for the whole
    page), unlike the per-widget token/account/drive.

    Each entry also carries "heading": the nearest
    <h3 class="elementor-heading-title...">...</h3> found before the
    widget in the page -- None if none precedes it (the page's first
    widget, confirmed live to sit under a generic "Estadísticas Generales"
    heading rather than no heading at all, but treat this defensively
    since page structure can change)."""
    nonce_m = _WPCP_NONCE_RE.search(html)
    if nonce_m is None:
        _warn_if_widget_unparsed(html, fallos)
        return []
    nonce = nonce_m.group(1)

    headings = list(_WPCP_HEADING_RE.finditer(html))
    widgets = []
    for token_m in _WPCP_TOKEN_RE.finditer(html):
        window = html[token_m.end() : token_m.end() + 800]
        account_m = _WPCP_ACCOUNT_RE.search(window)
        drive_m = _WPCP_DRIVE_RE.search(window)
        if not (account_m and drive_m):
            if fallos is not None:
                fallos.append(_WIDGET_ILEGIBLE)
            continue
        heading = _tab_title(html, token_m.start())
        if heading is None:
            for h in headings:
                if h.start() >= token_m.start():
                    break
                heading = _clean(h.group("heading"))
        if heading is None:
            for h in _ANY_HEADING_RE.finditer(html, 0, token_m.start()):
                heading = _clean(h.group("heading"))
        widgets.append(
            {
                "listtoken": token_m.group(1),
                "account_id": account_m.group(1),
                "drive_id": drive_m.group(1),
                "nonce": nonce,
                "heading": heading,
            }
        )
    return widgets


async def _wpcp_get_filelist(
    params: dict[str, str], folder_id: str, page_url: str
) -> dict[str, Any]:
    """POST the OneDrive widget's own AJAX action and return its parsed
    JSON ({"tree": [...], "html": "...", ...}). folder_id="" lists the
    widget's root (both its immediate subfolders, in "tree", and any files
    directly in the root, in "html")."""
    data = {
        "id": folder_id,
        "drive_id": params["drive_id"],
        "listtoken": params["listtoken"],
        "account_id": params["account_id"],
        "sort": "name:desc",
        "action": "shareonedrive-get-filelist",
        "_ajax_nonce": params["nonce"],
        "mobile": "false",
        "query": "",
        "page_url": page_url,
    }
    # Since about October 2026 the plugin answers 200 with an empty body
    # unless the request carries the site's Origin or the page as Referer,
    # as a browser's XHR does.
    headers = {
        "User-Agent": USER_AGENT,
        "Origin": "https://www.superbancos.gob.ec",
        "Referer": page_url,
        "X-Requested-With": "XMLHttpRequest",
    }
    try:
        async with base_client(_WPCP_AJAX_URL, headers=headers) as session:
            resp = await session.post(_WPCP_AJAX_URL, data=data, timeout=30.0)
            resp.raise_for_status()
            return _with_html_folders(resp.json(), folder_id)
    except httpx.ConnectError as exc:
        if not should_retry_with_os_trust(exc, _WPCP_AJAX_URL):
            raise
        async with os_trust_client(_WPCP_AJAX_URL, headers=headers) as session:
            resp = await session.post(_WPCP_AJAX_URL, data=data, timeout=30.0)
            resp.raise_for_status()
            return _with_html_folders(resp.json(), folder_id)


def _with_html_folders(result: dict[str, Any], folder_id: str) -> dict[str, Any]:
    """The filelist answer with the subfolders of its "html" added to "tree"."""
    tree = list(result.get("tree") or [])
    known = {node.get("id") for node in tree}
    parent = result.get("lastFolder") or folder_id or "raiz"
    for match in _WPCP_FOLDER_ENTRY_RE.finditer(result.get("html") or ""):
        if match["id"] not in known:
            known.add(match["id"])
            tree.append({"id": match["id"], "text": _clean(match["name"]), "parent": parent})
    return {**result, "tree": tree}


def _parse_wpcp_files(html_fragment: str, seccion: str) -> list[dict[str, Any]]:
    archivos = []
    for chunk in _WPCP_FILE_ENTRY_SPLIT_RE.split(html_fragment)[1:]:
        link_m = _WPCP_FILE_LINK_RE.search(chunk)
        if link_m is None:
            logger.warning(
                "Superbancos sección %s (OneDrive): entrada de archivo no "
                "matcheó el patrón esperado de link/nombre.",
                seccion,
            )
            continue
        url = link_m.group("url")
        if not _is_superbancos_url(url):
            logger.warning(
                "Superbancos sección %s (OneDrive): descartado link con dominio inesperado (%s).",
                seccion,
                url,
            )
            continue
        name = _clean(link_m.group("name"))
        modified_m = _WPCP_FILE_MODIFIED_RE.search(chunk)
        size_m = _WPCP_FILE_SIZE_RE.search(chunk)
        archivos.append(
            {
                "grupo": None,
                "periodo": None,
                "titulo": name,
                "descripcion": "",
                "modificado": _clean(modified_m.group("modified")) if modified_m else "",
                "tamano": _clean(size_m.group("size")) if size_m else "",
                "url": url,
                "formato": _formato_from_name(name),
            }
        )
    return archivos


async def _wpcp_boletines_recientes(
    html: str, page_url: str, seccion: str, fallos: list[str] | None = None
) -> list[dict[str, Any]]:
    """Boletines Financieros' OneDrive widget: one "Año NNNN" subfolder per
    year under the root, each holding that year's files directly (no
    further nesting) -- confirmed by driving the real widget in a browser.
    Returns [] (never raises) if the page has no widget or the AJAX call
    fails, so a portal-side change here degrades to "static tables only"
    instead of breaking the whole section; what could not be read is added
    to ``fallos`` so the listing is declared incomplete."""
    fallos = [] if fallos is None else fallos
    params = _extract_wpcp_params(html, fallos)
    if params is None:
        return []
    try:
        root = await _wpcp_get_filelist(params, "", page_url)
    except Exception:
        logger.warning(
            "Superbancos sección %s: no se pudo listar la raíz del widget OneDrive.",
            seccion,
            exc_info=True,
        )
        fallos.append("carpetas de OneDrive (años recientes)")
        return []

    year_folders = [
        node for node in root.get("tree") or [] if _WPCP_YEAR_FOLDER_RE.match(node.get("text", ""))
    ]
    archivos = list(_parse_wpcp_files(root.get("html") or "", seccion))
    for folder in year_folders:
        try:
            year_result = await _wpcp_get_filelist(params, folder["id"], page_url)
        except Exception:
            logger.warning(
                "Superbancos sección %s: no se pudo listar la carpeta OneDrive '%s'.",
                seccion,
                folder.get("text"),
                exc_info=True,
            )
            fallos.append(f"carpeta {folder['text']}")
            continue
        for archivo in _parse_wpcp_files(year_result.get("html") or "", seccion):
            archivo["grupo"] = folder["text"]
            archivos.append(archivo)
    return archivos


def _wpcp_node_path(by_id: dict[str, dict[str, Any]], node_id: str) -> str:
    """Full breadcrumb for one tree node, e.g. "4. Estadísticas de
    Tarjetas (crédito, débito, prepago) (A12) / Otros Años" -- needed
    because a bare node name like "Otros Años" repeats under multiple
    categories in servicios_financieros' deeper trees (confirmed live:
    at least 5 categories each have their own "Otros Años" child), unlike
    boletines_financieros' flat "Año NNNN" folders where the name alone
    was already unambiguous."""
    parts = []
    node = by_id.get(node_id)
    while node is not None:
        text = node.get("text")
        if text and text != "Inicio":
            parts.append(text)
        parent_id = node.get("parent")
        node = by_id.get(parent_id) if parent_id not in (None, "#") else None
    return " / ".join(reversed(parts))


async def _wpcp_crawl_tree(
    params: dict[str, str], page_url: str, seccion: str, fallos: list[str] | None = None
) -> list[dict[str, Any]]:
    """Generic OneDrive-widget crawler for a tree of unknown depth --
    unlike _wpcp_boletines_recientes' flat "Año NNNN" special case, this
    queries every node the root call reveals (root call returns the
    entire tree already flattened with parent pointers, not just
    immediate children -- confirmed live), since a category folder can
    hold files directly as well as have subfolders. Concurrent, not
    sequential: servicios_financieros' three widgets combine for ~40
    folder queries, and this result is cached for 6h afterward, but the
    first call shouldn't serialize that many round trips one at a time.
    Same graceful-degradation contract as _wpcp_boletines_recientes --
    never raises, a single folder failing just means that folder's files
    are missing from the result (and named in ``fallos``), not the whole
    section failing."""
    fallos = [] if fallos is None else fallos
    try:
        root = await _wpcp_get_filelist(params, "", page_url)
    except Exception:
        logger.warning(
            "Superbancos sección %s: no se pudo listar la raíz del widget OneDrive.",
            seccion,
            exc_info=True,
        )
        fallos.append(f"carpetas de OneDrive de '{params.get('heading') or 'la página'}'")
        return []

    by_id: dict[str, dict[str, Any]] = {}
    archivos = list(_parse_wpcp_files(root.get("html") or "", seccion))

    # The tree is lazy: grandchild folders only appear in the response for
    # their parent (capcol-bancos' year folders hold CAPTACIONES and
    # COLOCACIONES subfolders), so every response's tree is merged and any
    # node not yet listed is queued, level by level.
    def merge(tree: list[dict[str, Any]]) -> list[dict[str, Any]]:
        nuevos = []
        for node in tree:
            if node.get("id") and node["id"] not in by_id:
                by_id[node["id"]] = node
                if node.get("parent") not in (None, "#"):
                    nuevos.append(node)
        return nuevos

    pending = merge(root.get("tree") or [])
    visited = 0
    sem = asyncio.Semaphore(_WPCP_CONCURRENCY)

    async def listar(node_id: str) -> dict[str, Any]:
        async with sem:
            try:
                return await _wpcp_get_filelist(params, node_id, page_url)
            except (httpx.HTTPStatusError, httpx.TimeoutException):
                # The admin-ajax endpoint answers the odd 502 or stalls
                # under a burst of folder listings; one retry after a pause.
                await asyncio.sleep(2.0)
                return await _wpcp_get_filelist(params, node_id, page_url)

    while pending and visited < _WPCP_MAX_FOLDERS:
        batch = pending[: _WPCP_MAX_FOLDERS - visited]
        visited += len(batch)
        results = await asyncio.gather(*(listar(n["id"]) for n in batch), return_exceptions=True)
        pending = []
        for node, result in zip(batch, results, strict=True):
            if isinstance(result, BaseException):
                logger.warning(
                    "Superbancos sección %s: no se pudo listar la carpeta OneDrive '%s'.",
                    seccion,
                    node.get("text"),
                    exc_info=result,
                )
                fallos.append(f"carpeta {_wpcp_node_path(by_id, node['id'])}")
                continue
            pending.extend(merge(result.get("tree") or []))
            path = _wpcp_node_path(by_id, node["id"])
            for archivo in _parse_wpcp_files(result.get("html") or "", seccion):
                archivo["grupo"] = path
                archivos.append(archivo)
    if pending:
        logger.warning(
            "Superbancos sección %s: se alcanzó el tope de %d carpetas OneDrive.",
            seccion,
            _WPCP_MAX_FOLDERS,
        )
        fallos.append(f"{len(pending)} carpetas más allá del tope de {_WPCP_MAX_FOLDERS}")
    return archivos


async def _wpcp_servicios_financieros_recientes(
    html: str, page_url: str, seccion: str, fallos: list[str] | None = None
) -> list[dict[str, Any]]:
    """servicios_financieros embeds three separate OneDrive widgets (one
    per heading), confirmed live 2026-08-31: "Estadísticas Generales" (the
    richest -- 9 numbered categories each with year-organized files, this
    is the "Estadísticas Puntos de Atención" consolidation the page's own
    text says superseded the static tables from mayo 2021), "Solicitudes
    de Servicios Financieros, Canales y Medios de Pago" (service
    registration form templates, not statistics), and "Resoluciones de
    Servicios Financieros, Tarjetas y Canales" (regulatory resolutions --
    this is the "Resoluciones y Circulares" the roadmap had marked
    AJAX-blocked). Each widget's files get a grupo prefixed with its own
    heading so results from different widgets never collide even where
    their internal folder names repeat (e.g. "Otros Años" under multiple
    categories in different widgets)."""
    archivos: list[dict[str, Any]] = []
    for widget in _extract_all_wpcp_widgets(html, fallos):
        heading = widget.get("heading") or "Sin encabezado"
        widget_archivos = await _wpcp_crawl_tree(widget, page_url, seccion, fallos)
        for archivo in widget_archivos:
            archivo["grupo"] = f"{heading} / {archivo['grupo']}" if archivo["grupo"] else heading
        archivos.extend(widget_archivos)
    return archivos


def _require_listing(html: str, url: str) -> None:
    """Raise when a page has neither tables nor a OneDrive widget: that is a
    maintenance page or a redesign, not a section without files."""
    if (
        not _TABLE_RE.search(html)
        and "ShareoneDrive" not in html
        and not _WPCP_TOKEN_RE.search(html)
    ):
        raise ValueError(
            f"La página {url} no trae tablas ni carpetas de archivos (mantenimiento o cambio "
            "de diseño). Reintenta más tarde."
        )


async def _pagina_generica(
    label: str | None, url: str, seccion: str, fallos: list[str]
) -> list[dict[str, Any]]:
    """One page of a newer section: its TablePress tables plus every
    OneDrive widget on it, crawled to full depth. grupo is prefixed with
    the page label (multi-page sections) and the widget's heading."""
    content, truncated = await download_bytes(url)
    if truncated:
        raise ValueError(f"La página de {url} superó el límite de descarga.")
    html = content.decode("utf-8", errors="replace")
    _require_listing(html, url)
    archivos = _parse_tablepress_archivos(html, seccion)
    propios: list[str] = []
    for widget in _extract_all_wpcp_widgets(html, propios):
        heading = widget.get("heading")
        for archivo in await _wpcp_crawl_tree(widget, url, seccion, propios):
            partes = [p for p in (heading, archivo["grupo"]) if p]
            archivo["grupo"] = " / ".join(partes) or None
            archivos.append(archivo)
    fallos.extend(f"{label} / {f}" if label else f for f in propios)
    if label:
        for archivo in archivos:
            archivo["grupo"] = f"{label} / {archivo['grupo']}" if archivo["grupo"] else label
    return archivos


def _dedup(archivos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Same file listed twice (two widgets on estudios-y-analisis point at
    the same folder): keep the first."""
    seen: set[str] = set()
    unicos = []
    for archivo in archivos:
        if archivo["url"] in seen:
            continue
        seen.add(archivo["url"])
        unicos.append(archivo)
    return unicos


def list_secciones() -> list[dict[str, str]]:
    """The fixed Superbancos statistics sections."""
    return [{k: v for k, v in s.items() if k != "paginas"} for s in _SECCIONES]


def _parse_tablepress_archivos(html: str, seccion: str) -> list[dict[str, Any]]:
    """Parse every TablePress table in html into a flat list of archivos.

    Handles two header styles observed live: a <thead><th colspan=...> row,
    and a plain <td colspan=...> row inside <tbody> with no <thead> at all
    -- both are treated as a "grupo" (section) label that carries forward
    until the next one. A cell with no link whose text starts with "Año" is
    treated as that row's "periodo" label instead of a data entry (the
    Información Histórica tables put the year in column 1 and months as
    links in the following columns; other tables put the year directly in
    the link text and never trigger this branch).
    """
    archivos = []
    current_grupo: str | None = None
    for table_m in _TABLE_RE.finditer(html):
        body = table_m.group("body")
        for row_m in _ROW_RE.finditer(body):
            row = row_m.group("row")
            current_periodo: str | None = None
            for cell_m in _CELL_RE.finditer(row):
                attrs = cell_m.group("attrs")
                cell = cell_m.group("cell")
                link_m = _LINK_RE.search(cell)

                if link_m is None:
                    text = _clean(cell)
                    if not text:
                        continue
                    if _COLSPAN_RE.search(attrs):
                        current_grupo = text
                    elif _PERIODO_RE.match(text):
                        current_periodo = text
                    continue

                url = link_m.group("url")
                if not _is_superbancos_url(url):
                    logger.warning(
                        "Superbancos sección %s: descartado link con dominio "
                        "inesperado (%s) — posible enlace roto en la página fuente.",
                        seccion,
                        url,
                    )
                    continue
                titulo = _clean(link_m.group("label")) or _clean(cell)
                descripcion = _clean(cell[link_m.end() :])
                archivos.append(
                    {
                        "grupo": current_grupo,
                        "periodo": current_periodo,
                        "titulo": titulo,
                        "descripcion": descripcion,
                        "url": url,
                        "formato": _clean_formato(url),
                    }
                )
    return archivos


def _parse_calendario(html: str) -> list[dict[str, Any]]:
    archivos = []
    for m in _CALENDARIO_RE.finditer(html):
        label = _clean(m.group("label"))
        url = m.group("url")
        if not _is_superbancos_url(url):
            logger.warning(
                "Superbancos calendario_estadistico: descartado link con dominio inesperado (%s).",
                url,
            )
            continue
        archivos.append(
            {
                "grupo": None,
                "periodo": None,
                "titulo": label,
                "descripcion": "",
                "url": url,
                # No extension in the URL (a download-monitor redirect); the
                # real Content-Type is XLSX despite the page styling it as
                # a PDF download icon -- confirmed live, not assumed here.
                "formato": _clean_formato(url),
            }
        )
    return archivos


async def get_seccion_archivos(seccion: str) -> dict[str, Any]:
    """
    Fetch one Superbancos section page and list its direct download links.

    Args:
        seccion: One of the keys from list_secciones().
    """
    info = _SECCIONES_BY_KEY.get(seccion)
    if info is None:
        valid = ", ".join(sorted(_SECCIONES_BY_KEY))
        raise ValueError(f"Sección '{seccion}' no reconocida. Válidas: {valid}")

    cached = _files_cache.get(seccion) or _parciales_cache.get(seccion)
    if cached is not None:
        return cached
    try:
        return await _fetch_seccion_fresh(seccion, info)
    except Exception as exc:
        stale = _files_cache.serve_stale(seccion, exc)
        if stale is None:
            raise
        return {
            **stale,
            "descripcion": (
                "AVISO: el portal no respondió ahora; esta es la última copia completa "
                "guardada y puede faltarle lo publicado desde entonces."
            ),
        }


def _nota_incompleto(fallos: list[str]) -> str:
    unicos = list(dict.fromkeys(fallos))
    partes = "; ".join(unicos[:10])
    if len(unicos) > 10:
        partes += f"; y {len(unicos) - 10} más"
    return (
        "AVISO: listado INCOMPLETO. No se pudo leer: "
        f"{partes}. Que un archivo no aparezca aquí no significa que no exista; "
        "reintenta en unos minutos o revisa la página."
    )


def _guardar(seccion: str, result: dict[str, Any], fallos: list[str]) -> dict[str, Any]:
    """Cache a listing, declaring it incomplete when part of it failed."""
    if not fallos:
        if result["archivos"]:
            _files_cache.set(seccion, result)
        return result
    if not result["archivos"]:
        # Nothing was read: an error, not an empty section.
        raise RuntimeError(
            f"No se pudo leer la sección '{seccion}' del portal de la "
            f"Superintendencia de Bancos ({len(fallos)} fallo(s): {fallos[0]})."
        )
    result = {**result, "descripcion": _nota_incompleto(fallos), "incompleto": fallos}
    _parciales_cache.set(seccion, result)
    return result


async def _fetch_seccion_fresh(seccion: str, info: dict[str, Any]) -> dict[str, Any]:
    async with _fetch_lock:
        cached = _files_cache.get(seccion) or _parciales_cache.get(seccion)
        if cached is not None:
            return cached

        fallos: list[str] = []
        logger.info("Descargando página de sección Superbancos: %s", seccion)
        if seccion not in _LEGACY_SECCIONES:
            paginas = info.get("paginas") or [(None, info["url"])]
            archivos = []
            for label, url in paginas:
                try:
                    archivos.extend(await _pagina_generica(label, url, seccion, fallos))
                except Exception:
                    if len(paginas) == 1:
                        raise
                    logger.warning(
                        "Superbancos sección %s: no se pudo leer %s.", seccion, url, exc_info=True
                    )
                    fallos.append(f"página {label}")
            result = {
                "seccion": seccion,
                "nombre": info["nombre"],
                "url": info["url"],
                "nota": (
                    "Muchos archivos de esta sección pasan de 5 MB: descárgalos "
                    "directamente, no con download_resource."
                ),
                "archivos": _dedup(archivos),
            }
            return _guardar(seccion, result, fallos)

        content, truncated = await download_bytes(info["url"])
        if truncated:
            raise ValueError(f"La página de {info['url']} superó el límite de descarga.")
        html = content.decode("utf-8", errors="replace")

        if seccion == "calendario_estadistico":
            archivos = _parse_calendario(html)
            if not archivos:
                raise ValueError(
                    f"La página {info['url']} no trae el calendario estadístico "
                    "(mantenimiento o cambio de diseño). Reintenta más tarde."
                )
        else:
            _require_listing(html, info["url"])
            archivos = _parse_tablepress_archivos(html, seccion)
            if seccion == "boletines_financieros":
                archivos = archivos + await _wpcp_boletines_recientes(
                    html, info["url"], seccion, fallos
                )
            elif seccion == "servicios_financieros":
                archivos = archivos + await _wpcp_servicios_financieros_recientes(
                    html, info["url"], seccion, fallos
                )

        result = {
            "seccion": seccion,
            "nombre": info["nombre"],
            "url": info["url"],
            "archivos": archivos,
        }
        return _guardar(seccion, result, fallos)
