"""The yearly SERCOP database: build from a small OCDS file, read by the tool.

Release shapes are trimmed from the real 2021 and 2026 files; institutions,
people and IDs are invented.
"""

import gzip
import json
import sqlite3

import httpx
import pytest
from mcp.server.mcpserver import MCPServer

from helpers.geo_proxy import hidden_tools
from helpers.sources import sercop_bulk, sercop_bulk_build, sercop_client
from tools.get_resumen_compras import register_get_resumen_compras_tool

RUC = "1799999990001"
UPDATED = "2026-11-09"


def _usd(amount, currency="USD"):
    return {"amount": amount, "currency": currency}


def _award(n, amount, supplier=("EC-RUC-0999999990001-55", "ACME S.A.")):
    award = {"id": f"{n}-X", "suppliers": [{"id": supplier[0], "name": supplier[1]}]}
    return award if amount is None else {**award, "value": _usd(amount)}


def _release(code, month, awards=(), buyer=(f"EC-RUC-{RUC}-77", "MUNICIPIO DE EJEMPLO"), **extra):
    ocid = f"ocds-5wno2w-{code}"
    release = {
        "ocid": ocid,
        "tag": ["compiled"],
        "date": f"2021-{month:02d}-15T00:00:00-05:00",
        "buyer": {"id": buyer[0], "name": buyer[1]},
        "tender": {"status": "complete", "procurementMethodDetails": "Menor Cuantía"},
        **extra,
    }
    return {**release, "awards": list(awards)} if awards else release


def _filler():
    """One procedure and one catalogue order a month, so no month is a gap."""
    other = ("EC-RUC-0888888880001", "JUNTA DE IMEJEMPLO")
    for month in range(1, 13):
        yield _release(f"MC-F-{month}", month, buyer=other)
        yield _release(f"CE-F-{month}", month, buyer=other)


def _write(path, releases):
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in releases)
    return path


@pytest.fixture
def build(tmp_path, monkeypatch):
    monkeypatch.setenv("ECUADOR_MCP_DATA_DIR", str(tmp_path / "data"))

    def _build(releases, updated=UPDATED):
        source = _write(tmp_path / "2021.jsonl.gz", releases)
        return sercop_bulk_build.build_from_file(source, 2021, updated)

    return _build


async def _call(**args):
    server = MCPServer("test")
    register_get_resumen_compras_tool(server)
    result = await server.call_tool("get_resumen_compras", {"year": 2021, **args})
    return result.content[0].text


async def test_totals_come_from_awards_grouped_by_ruc(build):
    catalogue = {
        "tender": {
            "status": "complete",
            "procurementMethodDetails": "Catálogo electrónico - Mejor oferta en el convenio X-1, A",
        }
    }
    count = build(
        [
            *_filler(),
            # Several awards are several lots: they add up. The contract value
            # is a real kind of typo in the source and must not be used.
            _release(
                "MC-1",
                3,
                [_award(1, 100.25), _award(2, 50, ("EC-RUC-0999999990001-9", "ACME S.A."))],
                contracts=[{"id": "9", "awardID": "1-X", "value": _usd(180000000)}],
                planning={"budget": {"amount": _usd(200)}},
            ),
            # Same RUC with the unit code run into it, and another spelling.
            _release(
                "CE-1", 4, [_award(3, 11.2)], (f"EC-RUC-{RUC}86-5", "GAD EJEMPLO"), **catalogue
            ),
            # Not awarded: counted, and its estimate adds nothing.
            _release("MC-2", 5, tender={"status": "active", "value": _usd(999)}),
        ]
    )

    payload = json.loads(await _call(comprador="Municipio Ejemplo", format="json"))
    text = await _call(comprador=RUC)

    assert count == 27
    (buyer,) = payload["compradores"]
    assert (buyer["ruc"], buyer["procesos"], buyer["procesos_con_monto"]) == (RUC, 3, 2)
    assert buyer["comprador"] == "MUNICIPIO DE EJEMPLO"
    assert buyer["otros_nombres"] == ["GAD EJEMPLO"]
    assert buyer["monto_total"] == payload["monto_total"] == 161.45
    assert buyer["presupuesto_total"] == 200
    assert buyer["por_tipo"] == [
        {"tipo": "Menor Cuantía", "procesos": 1, "monto": 150.25},
        {"tipo": "Catálogo electrónico - Mejor oferta", "procesos": 1, "monto": 11.2},
        {"tipo": "(sin tipo publicado)", "procesos": 1, "monto": None},
    ]
    assert buyer["proveedores"] == [{"proveedor": "ACME S.A.", "procesos": 2, "monto": 161.45}]
    assert payload["origen"] == "archivo_anual"
    assert payload["parcial"] is False
    assert payload["url_fuente"].endswith("/publication/110")
    assert "Monto adjudicado: USD 161.45 (2 procesos con monto)" in text
    assert "actualizado el 2026-11-09; último proceso del 2021-12-15" in text
    assert "También figura como: GAD EJEMPLO" in text
    assert "(sin tipo publicado): 1 · sin monto" in text
    assert "PARCIAL" not in text


async def test_missing_months_make_the_summary_partial(build):
    def is_gap(release):
        catalogue = "-CE-" in release["ocid"]
        return release["date"][5:7] == "06" or (catalogue and release["date"][5:7] == "11")

    build([*(r for r in _filler() if not is_gap(r)), _release("MC-1", 3, [_award(1, 10)])])

    payload = json.loads(await _call(comprador=RUC, format="json"))
    text = await _call(comprador=RUC)

    assert payload["parcial"] is True
    assert payload["cobertura"]["procedimientos"]["meses_sin_datos"] == [6]
    assert payload["cobertura"]["catalogo_electronico"]["meses_sin_datos"] == [6, 11]
    assert "PARCIAL: el archivo no trae datos de procedimientos en los meses 6." in text
    assert "órdenes de catálogo electrónico en los meses 6, 11." in text


async def test_a_file_from_its_own_year_is_partial_without_blaming_later_months(build):
    build([r for r in _filler() if r["date"] < "2021-09"], updated="2021-09-01")

    payload = json.loads(await _call(comprador="imejemplo", format="json"))

    assert payload["parcial"] is True
    assert payload["cobertura"]["procedimientos"]["meses_sin_datos"] == []
    assert "el año no había terminado" in await _call(comprador="imejemplo")


def test_nearly_empty_months_are_flagged():
    # Procedures of the 2021 file: November holds 216 against a median near 1,500.
    counts = {1: 183, 2: 567, 3: 1512, 4: 1780, 5: 1671, 7: 1698, 8: 1469, 9: 1251}
    counts |= {10: 898, 11: 216, 12: 5484}

    assert sercop_bulk.coverage_gaps(counts, 12) == ([6], [1, 11])


async def test_amounts_that_cannot_be_added_are_left_out(build):
    joint = {
        **_award(3, 30),
        "suppliers": [{"id": "ID-1", "name": "A"}, {"id": "ID-2", "name": "B"}],
    }
    build(
        [
            _release("MC-1", 1, [_award(1, None)]),
            _release("MC-2", 1, [{**_award(2, None), "value": _usd(70, "EUR")}]),
            _release("MC-3", 1, [joint, joint]),  # the same award id twice
        ]
    )

    (buyer,) = sercop_bulk.summarize_buyer(RUC, 2021)["compradores"]

    assert (buyer["procesos"], buyer["procesos_con_monto"], buyer["monto_total"]) == (3, 1, 30)
    assert buyer["proveedores"][0] == {"proveedor": "A + B", "procesos": 1, "monto": 30}


def test_names_match_by_word_start_and_acronym(build):
    build(
        [
            _release(
                "MC-1", 1, buyer=(f"EC-RUC-{RUC}", "INSTITUTO ECUATORIANO DE SEGURIDAD SOCIAL")
            ),
            _release("MC-2", 1, buyer=("EC-RUC-0888888880001", "JUNTA DE IMEJEMPLO")),
        ]
    )

    assert sercop_bulk.summarize_buyer("Ejemplo", 2021)["compradores"] == []
    assert sercop_bulk.summarize_buyer("IESS", 2021)["compradores"][0]["ruc"] == RUC


async def test_an_unknown_buyer_says_so_and_a_supplier_id_is_not_stored(build, tmp_path):
    build([_release("MC-1", 1, [_award(1, 5)])])

    text = await _call(comprador="Prefectura de Ejemplo")

    assert "Ningún comprador del archivo coincide" in text
    assert f"- MUNICIPIO DE EJEMPLO (RUC {RUC})" in text
    assert b"0999999990001" not in (tmp_path / "data" / "sercop_ocds_2021.sqlite3").read_bytes()


@pytest.mark.parametrize("damage", ["truncated", "wrong_year", "repeated_ocid"])
def test_a_failed_build_keeps_the_previous_database(build, tmp_path, damage):
    build([_release("MC-1", 1, [_award(1, 5)])])
    bad = _write(tmp_path / "bad.gz", [_release("MC-2", 1), _release("MC-2", 1)])
    if damage == "truncated":
        bad.write_bytes(bad.read_bytes()[:-12])
    year = 2022 if damage == "wrong_year" else 2021

    with pytest.raises((EOFError, ValueError, sqlite3.IntegrityError)):
        sercop_bulk_build.build_from_file(bad, year, UPDATED)

    assert sercop_bulk.summarize_buyer(RUC, 2021)["monto_total"] == 5
    assert [p.name for p in (tmp_path / "data").iterdir()] == ["sercop_ocds_2021.sqlite3"]


@pytest.mark.parametrize("case", ["no_database", "with_query", "corrupt", "old_schema"])
async def test_the_live_search_answers_when_the_file_cannot(build, monkeypatch, case):
    if case != "no_database":
        build([_release("MC-1", 1, [_award(1, 5)])])
    path = sercop_bulk.db_path(2021)
    if case == "corrupt":
        path.write_bytes(b"no es una base" * 500)
    if case == "old_schema":
        conn = sqlite3.connect(path)
        conn.execute("UPDATE meta SET valor='0' WHERE clave='version'")
        conn.commit()
        conn.close()
    calls = []

    async def live(buyer, year, query="", desde="", hasta=""):
        calls.append((buyer, year, query))
        return {
            "comprador": buyer,
            "year": year,
            "total_en_fuente": 0,
            "procesos_leidos": 0,
            "parcial": False,
            "paginas_fallidas": [],
            "monto_total": 0.0,
            "procesos_con_monto": 0,
            "compradores": [],
            "otros_compradores": 0,
        }

    monkeypatch.setattr(sercop_client, "summarize_buyer", live)
    query = "vialidad" if case == "with_query" else ""

    text = await _call(comprador="Ejemplo", query=query)

    assert calls == [("Ejemplo", 2021, query)]
    assert "Procesos leídos: 0 de 0" in text


def test_download_keeps_the_gzip_and_returns_the_file_date(httpx_mock, tmp_path):
    body = gzip.compress(b"{}\n")
    httpx_mock.add_response(
        url="https://data.open-contracting.org/en/publication/110/download?name=2021.jsonl.gz",
        status_code=302,
        headers={"location": "https://fastly.data.open-contracting.org/x/2021.jsonl.gz"},
    )
    httpx_mock.add_response(
        url="https://fastly.data.open-contracting.org/x/2021.jsonl.gz",
        stream=httpx.ByteStream(body),
        # 03:36 UTC is still the previous day in Ecuador.
        headers={"last-modified": "Tue, 10 Nov 2026 03:36:00 GMT"},
    )

    assert sercop_bulk_build.download(2021, tmp_path / "f.gz") == "2026-11-09"
    assert (tmp_path / "f.gz").read_bytes() == body


async def test_dates_narrow_the_summary_and_the_largest_process_is_listed(build):
    build(
        [
            *_filler(),
            _release("MC-1", 3, [_award(1, 900)]),
            _release("MC-2", 7, [_award(2, 10)]),
            # The largest budget, not awarded yet.
            _release("LICO-3", 8, planning={"budget": {"amount": _usd(5000)}}),
        ]
    )

    summary = sercop_bulk.summarize_buyer(RUC, 2021, "2021-07-01", "2021-08-31")
    [buyer] = summary["compradores"]
    assert (buyer["procesos"], buyer["monto_total"]) == (2, 10)
    assert [p["ocid"] for p in buyer["procesos_mayores"]] == [
        "ocds-5wno2w-LICO-3",
        "ocds-5wno2w-MC-2",
    ]
    assert "en esas fechas" in await _call(comprador=RUC, desde="2021-01-01", hasta="2021-01-31")


def test_a_host_that_cannot_reach_sercop_offers_the_summary_once_a_file_is_built(
    build, monkeypatch
):
    monkeypatch.setenv("ECUADOR_MCP_HIDE_GEOBLOCKED", "1")
    assert "get_resumen_compras" in hidden_tools()
    build([*_filler()])
    assert "get_resumen_compras" not in hidden_tools()
    assert "search_contratos" in hidden_tools()
