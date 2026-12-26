import pytest

from helpers.sources import combustibles_client as client

# Layout text of the PDFs, trimmed; the prices are invented. It keeps what the
# real ones do: a second table with another IVA rate and dates, a table with no
# sector heading, a public price without IVA, and both decimal styles.
_LAYOUT = """
              PRECIOS DE VENTA EN TERMINAL PARA LAS COMERCIALIZADORAS
PERIODO DE VIGENCIA: DEL 12 DE DICIEMBRE DE 2026 AL 11 DE ENERO DE 2027
DECRETOS EJECUTIVOS No. 308
                              Unidad de      PRECIO EN TERMINAL
        PRODUCTO               medida     (Incluye el  15% del I.V.A.)
                              SECTORES PESQUERO Y ATUNERO
DESEL 2 PESQUERO              Galones            $ 1.500000
GAS LICUADO DE PETROLEO (G.L.P.) TAXIS    Kilogramos    $ 0,250000
MDO 1 (MARINE GASOIL)         Toneladas          $ 1,234.500000
PRODUCTO NUEVO                Barriles           $ 9.000000
DECRETO EJECUTIVO No. 467
PERIODO DE VIGENCIA: A PARTIR DEL 01 DE JULIO DE 2022
                              Unidad de      PRECIO DE VENTA AL
        PRODUCTO               medida          PUBLICO
DIESEL PLACA INTERNACIONAL    Galones            $ 3,000000
"""

_VIGENTES_HTML = """
<a href="/wp-content/uploads/menu.pdf">Fuera del contenido</a>
<section id="postcontent">
<a href="https://www.eppetroecuador.ec/auto.pdf">Automotriz &#8211; Pesquero </a>
<a href="https://www.eppetroecuador.ec/?p=20421">Otros</a>
</section>
"""
_HISTORICO_HTML = """
<section id="postcontent"><table>
<tr><td><strong>Año</strong></td><td><strong>Mes</strong></td></tr>
<tr><td><strong>2026</strong></td><td><a href="/ene26.pdf">Enero</a></td>
<td><a href="/feb26.pdf">Febrero</a></td></tr>
<tr><td><strong>2025</strong></td><td><p><a href="/may25.pdf">Mayo</a></p>
<p><a href="/download.php?id=1">Mayo (3)</a></p></td></tr>
</table></section>
"""


def _fila(producto: str, precio: float) -> dict:
    return {
        "producto": producto,
        "sector": "AUTOMOTRIZ",
        "precio": precio,
        "unidad": "USD/galón",
        "vigencia": "V",
    }


@pytest.fixture(autouse=True)
def clear_cache():
    client._cache.clear()
    yield
    client._cache.clear()


@pytest.fixture
def pages(httpx_mock):
    httpx_mock.add_response(url=client.HISTORICO_URL, html=_HISTORICO_HTML)
    return httpx_mock


def test_parse_carries_sector_iva_and_dates_per_table(monkeypatch):
    class Page:
        def extract_text(self, extraction_mode):
            return _LAYOUT

    monkeypatch.setattr(client, "PdfReader", lambda _: type("R", (), {"pages": [Page()]}))

    leido = client.parse_precios(b"")

    diesel, glp, mdo, publico = leido["precios"]
    assert (diesel["producto"], diesel["precio"]) == ("DIESEL 2 PESQUERO", 1.5)
    assert (diesel["sector"], diesel["iva_incluido_pct"]) == ("PESQUERO Y ATUNERO", 15)
    assert (diesel["vigencia_desde"], diesel["vigencia_hasta"]) == ("2026-12-12", "2027-01-11")
    assert (glp["precio"], glp["unidad"]) == (0.25, "USD/kg")
    assert (mdo["precio"], mdo["unidad"]) == (1234.5, "USD/tonelada")
    # The new table must not inherit the previous sector or IVA.
    assert (publico["sector"], publico["iva_incluido_pct"]) == (None, None)
    assert publico["tipo_precio"] == "de venta al público"
    assert (publico["vigencia_desde"], publico["vigencia_hasta"]) == ("2022-07-01", None)
    assert leido["no_leidas"] == ["PRODUCTO NUEVO Barriles $ 9.000000"]


@pytest.mark.parametrize(
    ("texto", "fechas"),
    [
        ("DEL 24 AL 30 DE DICIEMBRE DE 2026", ("2026-12-24", "2026-12-30")),
        ("DEL 12 JUNIO AL 11 DE JULIO DE 2024", ("2024-06-12", "2024-07-11")),
        ("DEL 12 DE DICIEMBRE AL 11 DE ENERO DE 2023", ("2022-12-12", "2023-01-11")),
        ("ENERO 2018", ("2018-01-01", "2018-01-31")),
        ("HASTA NUEVO AVISO", (None, None)),
    ],
)
def test_validity_dates(texto, fechas):
    assert client._fechas(texto) == fechas


@pytest.mark.asyncio
async def test_in_force_joins_segments_and_latest_month_without_repeats(pages, monkeypatch):
    pages.add_response(url=client.VIGENTES_URL, html=_VIGENTES_HTML)
    por_url = {
        "auto.pdf": [_fila("EXTRA", 2.0)],
        "feb26.pdf": [_fila("EXTRA", 2.0), _fila("SUPER", 3.0)],
    }

    async def read(url):
        return {"precios": por_url[url.rsplit("/", 1)[-1]], "no_leidas": []}

    monkeypatch.setattr(client, "_read", read)

    result = await client.get_precios()

    assert [(p["producto"], p["documento"]) for p in result["precios"]] == [
        ("EXTRA", "Automotriz – Pesquero"),
        ("SUPER", "Febrero 2026"),
    ]


@pytest.mark.asyncio
async def test_month_without_the_product_is_named(pages, monkeypatch):
    async def read(url):
        return {"precios": [_fila("EXTRA" if "ene26" in url else "SUPER", 2.0)], "no_leidas": []}

    monkeypatch.setattr(client, "_read", read)

    result = await client.get_precios(anio=2026, query="extra")

    assert [p["documento"] for p in result["precios"]] == ["Enero 2026"]
    assert "Febrero 2026" in result["aviso"]


@pytest.mark.asyncio
async def test_unreadable_document_is_reported_not_dropped(pages):
    pages.add_response(url=f"{client._BASE}may25.pdf", content=b"no es un pdf")
    pages.add_response(url=f"{client._BASE}download.php?id=1", status_code=404)

    with pytest.raises(ValueError, match=r"No se pudo leer.*may25\.pdf"):
        await client.get_precios(anio=2025, mes=5)


@pytest.mark.asyncio
async def test_period_outside_the_history_states_the_range(pages):
    with pytest.raises(ValueError, match="2025-05 a 2026-02"):
        await client.get_precios(anio=2017, mes=1)


@pytest.mark.asyncio
async def test_page_without_its_table_is_an_error(httpx_mock):
    httpx_mock.add_response(url=client.HISTORICO_URL, html="<html>mantenimiento</html>")

    with pytest.raises(ValueError, match="mantenimiento"):
        await client.get_precios()
