import httpx
import pytest

from helpers.sources import eeq_client as eeq
from tools import search_archivos as sa

_DOC = "/documents/d/empresa-electrica-quito"


def _tabs(group: str, panels: dict[str, str]) -> str:
    """A Liferay tab group: the buttons first, then one panel per tab."""
    buttons = "".join(
        f'<button class="nav-link" id="tab{n}-{group}" role="tab"><span>{label}</span></button>'
        for n, label in enumerate(panels, 1)
    )
    bodies = "".join(
        f'<div class="tab-panel-item" id="tabPanel{n}-{group}">{body}</div>'
        for n, body in enumerate(panels.values(), 1)
    )
    return buttons + bodies


def _link(href: str, text: str) -> str:
    return f'<a href="{href}">{text}</a>'


# Labels and link texts as the page carried them on 2026-12-26.
_REPORTS = f'<a href="{_DOC}/certificado">Cumplimientos tributarios</a>' + _tabs(
    "otex",
    {
        "2018": _link(
            "/documents/1/2/INFORME+RENDICIO%CC%81N+DE+CUENTAS+2018.pdf/ab-12", "Difusión"
        ),
        "2025": _tabs(
            "rrwi",
            {
                "FASE 1": _link(f"{_DOC}/eeq-gpl-2026-0151-me", "Descargar"),
                "FASE 2": "<p>Informe consolidado de Rendición de Cuentas.</p>"
                + _link(f"{_DOC}/informe_2025_vf", "Descargar"),
                "FASE 4": "<p>Entrega del formulario al CPCCS</p>"
                + _link(f"{_DOC}/informe-de-rendicion-de-cuentas-eeq-2025", "Descargar"),
            },
        ),
    },
)
_MONTHLY = _tabs(
    "ncbp",
    {
        "Ene.": _link(f"{_DOC}/g-1", "G - PRESUPUESTO DE LA INSTITUCIÓN (55 KB)")
        + _link(f"{_DOC}/b2", "B2 - DISTRIBUTIVO DEL PERSONAL (1306 KB)"),
        # No leading slash, and a link the site left empty.
        "Feb.": _link(_DOC[1:] + "/g-2", "G - PRESUPUESTO DE LA INSTITUCIÓN")
        + _link("{&quot;es_ES&quot;:&quot;&quot;}", "I - PROCESOS DE CONTRATACIONES"),
    },
)


@pytest.fixture(autouse=True)
def _fresh():
    eeq._cache.clear()


def test_reports_keep_year_and_kind_and_drop_paperwork():
    items = eeq.parse_reports(_REPORTS)

    assert [(a["anio"], a["tipo"], a["formato"]) for a in items] == [
        (2025, "informe", "DESCONOCIDO"),
        (2025, "formulario", "DESCONOCIDO"),
        (2018, "informe", "PDF"),
    ]


async def test_monthly_files_take_their_month_from_the_tab(httpx_mock, monkeypatch):
    monkeypatch.setitem(sa._UNPAGINATED, "eeq", eeq.search_archivos)
    httpx_mock.add_response(url=eeq._REPORTS_URL, text=_REPORTS)
    httpx_mock.add_response(url=f"{eeq._SITE}/es/transparencia-2022", text=_MONTHLY)

    result = await sa._search("eeq", "presupuesto 2022", limit=10, offset=0)

    assert [(a["periodo"], a["url"]) for a in result["archivos"]] == [
        ("2022-02", f"{eeq._SITE}{_DOC}/g-2"),
        ("2022-01", f"{eeq._SITE}{_DOC}/g-1"),
    ]


async def test_a_page_without_files_is_reported_and_all_failed_raises(httpx_mock):
    httpx_mock.add_response(url=eeq._REPORTS_URL, text=_REPORTS)
    httpx_mock.add_response(url=f"{eeq._SITE}/es/transparencia-2022", text="En mantenimiento")

    result = await eeq.search_archivos("2022")

    assert result["paginas_fallidas"] == [f"{eeq._SITE}/es/transparencia-2022"]

    eeq._cache.clear()
    httpx_mock.add_exception(httpx.ConnectError("down"), is_reusable=True)
    with pytest.raises(httpx.ConnectError):
        await eeq.search_archivos("2025")
