import pytest

from helpers.geo_proxy import (
    GEOBLOCKED_TOOLS,
    ensure_source_available,
    explicit_hidden_tools,
    get_geo_hosts,
    hidden_tools,
    proxy_for,
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("ECUADOR_MCP_GEO_PROXY", raising=False)
    monkeypatch.delenv("ECUADOR_MCP_GEO_HOSTS", raising=False)
    monkeypatch.delenv("ECUADOR_MCP_HIDE_TOOLS", raising=False)


def test_no_proxy_configured_means_direct():
    assert proxy_for("https://www.datosabiertos.gob.ec/api/3/action/x") is None


def test_listed_host_and_subdomain_use_proxy(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_GEO_PROXY", "socks5://127.0.0.1:1080")
    assert proxy_for("https://www.datosabiertos.gob.ec/a") == "socks5://127.0.0.1:1080"
    assert proxy_for("https://anda.inec.gob.ec/anda5/") == "socks5://127.0.0.1:1080"
    assert proxy_for("https://info.desarrollohumano.gob.ec/index.php/x") == (
        "socks5://127.0.0.1:1080"
    )


def test_unlisted_host_stays_direct(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_GEO_PROXY", "socks5://127.0.0.1:1080")
    assert proxy_for("https://srienlinea.sri.gob.ec/") is None
    assert proxy_for("https://notdatosabiertos.gob.ec/") is None


def test_gob_ec_and_censo_are_listed_without_catching_every_gob_ec_host(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_GEO_PROXY", "socks5://127.0.0.1:1080")
    assert proxy_for("https://www.gob.ec/api/v1/tramites") == "socks5://127.0.0.1:1080"
    assert (
        proxy_for("https://www.censoecuador.gob.ec/data-y-resultados/") == "socks5://127.0.0.1:1080"
    )
    assert proxy_for("https://www.ecuadorencifras.gob.ec/") is None


def test_hosts_override(monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_GEO_PROXY", "http://p:3128")
    monkeypatch.setenv("ECUADOR_MCP_GEO_HOSTS", "Example.ec, other.ec")
    assert get_geo_hosts() == ("example.ec", "other.ec")
    assert proxy_for("https://x.example.ec/") == "http://p:3128"
    assert proxy_for("https://www.datosabiertos.gob.ec/") is None


def test_geoblocked_tools_hidden_only_when_flag_set_without_proxy(monkeypatch):
    monkeypatch.delenv("ECUADOR_MCP_HIDE_GEOBLOCKED", raising=False)
    assert hidden_tools() == frozenset()

    monkeypatch.setenv("ECUADOR_MCP_HIDE_GEOBLOCKED", "1")
    assert hidden_tools() == GEOBLOCKED_TOOLS

    # With an egress in the region the sources work again.
    monkeypatch.setenv("ECUADOR_MCP_GEO_PROXY", "socks5://127.0.0.1:1080")
    assert hidden_tools() == frozenset()


def test_explicit_hidden_tools_parses_commas_and_whitespace(monkeypatch):
    assert explicit_hidden_tools() == frozenset()

    monkeypatch.setenv(
        "ECUADOR_MCP_HIDE_TOOLS", " search_contratos,get_contrato_info\n get_resumen_compras , "
    )

    assert explicit_hidden_tools() == {
        "search_contratos",
        "get_contrato_info",
        "get_resumen_compras",
    }


def test_explicit_hidden_tools_work_without_the_geoblocked_flag(monkeypatch):
    # A host that reaches some sources names only the tools that cannot work there.
    monkeypatch.setenv("ECUADOR_MCP_HIDE_TOOLS", "search_contratos")
    assert hidden_tools() == {"search_contratos"}

    # With the geoblocked flag as well, both sets apply.
    monkeypatch.setenv("ECUADOR_MCP_HIDE_GEOBLOCKED", "1")
    assert hidden_tools() == GEOBLOCKED_TOOLS | {"search_contratos"}


def test_superbancos_archive_uses_opt_in_geo_proxy(monkeypatch):
    url = "https://www.superbancos.gob.ec/estadisticas/portalestudios/bancos/"
    assert proxy_for(url) is None
    monkeypatch.setenv("ECUADOR_MCP_GEO_PROXY", "socks5://127.0.0.1:1080")
    assert proxy_for(url) == "socks5://127.0.0.1:1080"
    assert proxy_for("https://www.superbancos.gob.ec.evil.example/") is None
    assert proxy_for("https://notwww.superbancos.gob.ec/") is None
    # INAMHI's geoportal also fails from Bogotá; do not route it needlessly.
    assert proxy_for("https://geoservicios.inamhi.gob.ec/geoserver/wms") is None


@pytest.fixture
def _hosted(monkeypatch):
    monkeypatch.delenv("ECUADOR_MCP_ORIGIN", raising=False)
    monkeypatch.delenv("ECUADOR_MCP_PEERS", raising=False)
    monkeypatch.setenv("ECUADOR_MCP_HIDE_GEOBLOCKED", "1")


def test_blocked_source_is_rejected_on_a_hosted_copy(_hosted):
    with pytest.raises(ValueError, match="nacional"):
        ensure_source_available("ckan", "nacional", "cuenca")
    ensure_source_available("ckan", "iadb", "cuenca")


def test_blocked_source_is_rejected_when_routing_is_active(monkeypatch):
    monkeypatch.delenv("ECUADOR_MCP_HIDE_GEOBLOCKED", raising=False)
    monkeypatch.setenv("ECUADOR_MCP_ORIGIN", "render")
    monkeypatch.setenv("ECUADOR_MCP_PEERS", "oracle=https://example.test/mcp")
    with pytest.raises(ValueError, match="minedec"):
        ensure_source_available("archivos", "minedec", "otro")


def test_blocked_source_is_allowed_without_a_switch_or_with_a_proxy(monkeypatch):
    monkeypatch.delenv("ECUADOR_MCP_HIDE_GEOBLOCKED", raising=False)
    monkeypatch.delenv("ECUADOR_MCP_ORIGIN", raising=False)
    ensure_source_available("ckan", "nacional", "cuenca")
    monkeypatch.setenv("ECUADOR_MCP_HIDE_GEOBLOCKED", "1")
    monkeypatch.setenv("ECUADOR_MCP_GEO_PROXY", "socks5://127.0.0.1:1080")
    ensure_source_available("ckan", "nacional", "cuenca")


def test_ckan_client_rejects_nacional_before_any_request(_hosted):
    from helpers.sources import ckan_client

    with pytest.raises(ValueError, match="cuenca"):
        ckan_client.site_url("nacional")
    assert ckan_client.site_url("iadb")


def test_search_archivos_rejects_minedec_before_any_request(_hosted):
    import asyncio

    from tools import search_archivos

    with pytest.raises(ValueError, match="minedec_bases"):
        asyncio.run(search_archivos._search("minedec_bases", "", 10, 0))
