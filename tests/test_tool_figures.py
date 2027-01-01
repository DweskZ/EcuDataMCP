"""The text answer and the structured payload of the tools that quote figures.

Text is the default format and what an assistant repeats, yet these tools'
text builders ran in no test: an amount divided by 100 or a missing award
value passed the whole suite. Each test feeds a payload in the source's shape
and checks the figures in both outputs. People and companies are invented.
"""

from __future__ import annotations

import json

import pytest
from mcp.server.mcpserver import MCPServer

from helpers.cache import TtlCache
from helpers.sources import (
    arconel_anda_client,
    arconel_reportes_client,
    bce_client,
    bce_iem_client,
    cepalstat_client,
    contraloria_client,
    ember_client,
    gobec_client,
    igepn_client,
    sercop_client,
    sgr_client,
)
from tools import register_tools

_CKAN = "https://www.datosabiertos.gob.ec/api/3/action"


@pytest.fixture(scope="module")
def server():
    mcp = MCPServer("test")
    register_tools(mcp)
    return mcp


@pytest.fixture
def ask(server):
    """Call a tool both ways; return (text, structured payload)."""

    async def call(name: str, **args) -> tuple[str, dict]:
        text = await server.call_tool(name, args)
        data = await server.call_tool(name, {**args, "format": "json"})
        payload = json.loads(data.content[0].text)
        assert payload.keys() == data.structured_content.keys()
        return text.content[0].text, payload

    return call


def _stub(monkeypatch, module, name: str, value) -> None:
    async def fake(*args, **kwargs):
        return value

    monkeypatch.setattr(module, name, fake)


# -- SERCOP ---------------------------------------------------------------------


async def test_contract_amounts(ask, monkeypatch):
    release = {
        "buyer": {"name": "GAD DE PRUEBA", "id": "EC-RUC-0000000000001"},
        "tender": {"title": "Vía rural", "value": {"amount": 1250000.5, "currency": "USD"}},
        "awards": [
            {
                "title": "Lote 1",
                "value": {"amount": 987654.32, "currency": "USD"},
                "suppliers": [{"name": "CONSTRUCTORA INVENTADA S.A."}],
            }
        ],
        "contracts": [{"title": "Contrato 1", "value": {"amount": 0, "currency": "USD"}}],
    }
    _stub(monkeypatch, sercop_client, "get_contract_record", {"releases": [release]})

    text, data = await ask("get_contrato_info", ocid="ocds-prueba-1")

    assert "Valor estimado: 1,250,000.50 USD" in text
    assert "Monto: 987,654.32 USD" in text
    assert "Monto: 0.00 USD" in text  # a published zero is a figure, not a gap
    assert "Proveedor: CONSTRUCTORA INVENTADA S.A." in text
    assert data["tender"]["value"]["amount"] == 1250000.5
    assert data["awards"][0]["value"]["amount"] == 987654.32


async def test_contract_search_reports_the_total_and_the_year(ask, monkeypatch):
    row = {
        "ocid": "ocds-prueba-1",
        "title": "Medicinas",
        "buyerName": "HOSPITAL DE PRUEBA",
        "date": "2024-03-05",
    }
    result = {"total": 1234, "page": 1, "pages": 124, "data": [row], "_resolved_year": 2024}
    _stub(monkeypatch, sercop_client, "search_contracts", result)

    text, data = await ask("search_contratos", query="medicinas", year=2024)

    assert "año 2024" in text and "Total: 1234 | Página 1/124" in text
    assert "Comprador: HOSPITAL DE PRUEBA" in text
    assert (data["total"], data["year"], data["results"][0]["ocid"]) == (
        1234,
        2024,
        "ocds-prueba-1",
    )


# -- BCE ------------------------------------------------------------------------


async def test_bce_indicator_first_and_last_values(ask, monkeypatch):
    result = {
        "grupo": "Riesgo País",
        "id_grupo": 7,
        "frecuencia": "Mensual",
        "unidad": "Puntos básicos",
        "desde": "2026-10",
        "hasta": "2026-11",
        "periodos": ["Oct 2026", "Nov 2026"],
        "series": [{"label": "EMBI", "valores": {"Oct 2026": 576.0, "Nov 2026": 587.25}}],
    }
    _stub(monkeypatch, bce_client, "get_indicador", result)

    text, data = await ask("get_indicador_bce", id_grupo=7)

    assert "Unidad: Puntos básicos" in text
    assert "Oct 2026: 576.0  →  Nov 2026: 587.25" in text
    assert data["series"][0]["valores"]["Nov 2026"] == 587.25


_IEM_TABLE = {
    "titulo": "Balanza Comercial",
    "table_id": "iem-323",
    "url": "https://contenido.bce.fin.ec/IEM-323.xlsx",
    "sha256": "abc",
    "boletin_anio": 2026,
    "boletin_mes": 11,
}


async def test_iem_wide_table_values_and_unit(ask, monkeypatch):
    result = {
        "source": "BCE",
        "tabla": _IEM_TABLE,
        "formato": "series_ancho",
        "unidad_tabla": "Millones de USD FOB",
        "periodos": ["2026-09", "2026-10"],
        "bloques": [
            {
                "unidad": "Total",
                "series": [{"nombre": "Saldo", "valores": {"2026-09": 310.4, "2026-10": -26.0}}],
                "truncada": True,
            }
        ],
    }
    _stub(monkeypatch, bce_iem_client, "get_table", result)

    text, data = await ask("get_bce_iem_table", table_id="iem-323")

    assert "Unidad (según la hoja): Millones de USD FOB" in text
    assert "Saldo: 2026-09: 310.4 | 2026-10: -26.0" in text
    assert "[Series adicionales no mostradas]" in text
    assert data["bloques"][0]["series"][0]["valores"]["2026-10"] == -26.0
    assert data["metadatos"]["fecha_publicacion"] == "2026-11"


async def test_iem_long_table_rows_and_truncation(ask, monkeypatch):
    result = {
        "source": "BCE",
        "tabla": _IEM_TABLE,
        "formato": "tabla_larga",
        "encabezados": ["Período", "Índice"],
        "filas": [["2024-01", "36.4"]],
        "filas_totales": 12,
        "truncada": True,
    }
    _stub(monkeypatch, bce_iem_client, "get_table", result)

    text, data = await ask("get_bce_iem_table", table_id="iem-323")

    assert "2024-01 | 36.4" in text
    assert "12 filas coincidentes" in text
    assert "no declarada" in text  # a table without a unit says so
    assert data["filas"] == [["2024-01", "36.4"]]


def _month_table(header, first_label: str = "Enero"):
    import openpyxl

    sheet = openpyxl.Workbook().active
    for row in [header, [2024, first_label, 1.5], [None, "Febrero", 2.5]]:
        sheet.append(row)
    return sheet


def test_iem_year_and_month_columns_merge_only_under_a_blank_header():
    merged = bce_iem_client._extract_long_table(
        _month_table(["Período", None, "Índice"]), "", "", 20
    )
    assert merged["encabezados"] == ["Período", "Índice"]
    assert merged["filas"] == [["2024-01", "1.5"], ["2024-02", "2.5"]]

    # A named column is the source's own ("Mes de corte"): it must stay.
    named = bce_iem_client._extract_long_table(
        _month_table(["Período", "Corte", "Índice"]), "", "", 20
    )
    assert "Corte" in named["encabezados"]


# -- electricity ----------------------------------------------------------------


async def test_arconel_annual_file_figures_and_blanks(ask, monkeypatch):
    data = {
        "columnas": ["Empresa", "Mes", "Suma de Pérdidas (MWh)"],
        "filas": [["Empresa Quito", "Ene", 21345.67], ["Empresa Quito", "Feb", None]],
        "filas_totales": [["Total general", None, 21345.67]],
        "filas_hoja": 3,
        "pivote": False,
        "url_descarga": "https://anda.inec.gob.ec/x.xls",
    }
    _stub(monkeypatch, arconel_anda_client, "_load", data)

    text, payload = await ask("get_estadistica_electrica", archivo="perdidas", empresa="quito")

    assert "2 fila(s); mostrando 2 desde 0" in text
    assert "Suma de Pérdidas (MWh)" in text
    assert "Empresa Quito | Ene | 21345.67" in text
    assert "no sumar" not in text and payload["total_filas_totales"] == 0
    assert "no está publicada, no es 0" in text
    assert payload["filas"][0][2] == 21345.67 and payload["filas"][1][2] is None


async def test_arconel_report_says_when_it_is_incomplete(ask, monkeypatch):
    result = {
        "tipo": "Balance Energía",
        "anio": 2023,
        "mes": 3,
        "grupo": "todos",
        "completo": False,
        "total_filas": 30,
        "paginas_leidas": 1,
        "paginas_total": 6,
        "columnas": ["Distribuidora", "Energía Disponible (MWh)"],
        "filas": [{"d": f"CNEL {i}", "e": 1000.5 + i} for i in range(30)],
        "url_fuente": "https://reportes.arconel.gob.ec",
    }
    _stub(monkeypatch, arconel_reportes_client, "get_arconel_reporte", result)

    text, data = await ask("get_arconel_reporte", tipo="Balance Energía", anio=2023, mes=3)

    assert "2023-03" in text and "1 de 6 páginas (INCOMPLETO" in text
    assert "CNEL 24 | 1024.5" in text and "CNEL 25" not in text
    assert "... y 5 filas más" in text
    assert len(data["filas"]) == 30


# -- other figures ----------------------------------------------------------------


async def test_cepalstat_values_projections_and_notes(ask, monkeypatch):
    result = {
        "indicator_id": 1,
        "metadata": {"indicator_name": "Pobreza", "unit": "Porcentaje", "theme": "T", "area": "A"},
        "pais_filtrado": "Ecuador",
        "total_registros": 101,
        "registros": [{"valor": "25.7", "Años": "2024", "notas_ids": [9]}]
        + [{"valor": "24.1", "Años": "2030", "proyeccion": True}] * 100,
        "notas": [{"id": 9, "description": "Cifra preliminar"}],
    }
    _stub(monkeypatch, cepalstat_client, "get_indicador", result)

    text, data = await ask("get_cepalstat_indicador", indicator_id=1, limit=100)

    assert "Unidad: Porcentaje" in text
    assert "- 25.7 [Años=2024] (nota 9)" in text
    assert "- 24.1 [Años=2030] (proyección)" in text
    assert "hay más: repite con offset=100" in text and "nota 9: Cifra preliminar" in text
    assert data["registros"][0]["valor"] == "25.7"


async def test_tramite_shows_its_cost_and_flags_the_unitless_time(ask, monkeypatch):
    tramite = {
        "tramite_id": "18009",
        "nombre": "Trámite de prueba",
        "costo": "Sí",
        "costo_detalle": "<p>USD 68,00 más comisión bancaria</p>",
        "tiempo_atencion": "15",
    }
    _stub(monkeypatch, gobec_client, "get_tramite", tramite)
    _stub(monkeypatch, gobec_client, "get_tramite_regulaciones", [])

    text, data = await ask("get_tramite_info", tramite_id="18009")

    assert "Detalle del costo: USD 68,00 más comisión bancaria" in text
    assert "Tiempo de atención: 15 (gob.ec no declara la unidad)" in text
    assert data["costo_detalle"] == "USD 68,00 más comisión bancaria"


async def test_contraloria_rows_and_truncation(ask, monkeypatch):
    result = {
        "informe_id": "x",
        "label": "Datos Abiertos 2026",
        "url": "https://www.contraloria.gob.ec/x.csv",
        "headers": ["INFORME", "MONTO"],
        "rows": [["DNA-0001-2026", "1234,56"]],
        "total_rows_in_preview": 1,
        "truncated": True,
    }
    _stub(monkeypatch, contraloria_client, "get_informe", result)

    text, data = await ask("get_contraloria_informe", informe_id="x")

    assert "DNA-0001-2026" in text and "1234,56" in text
    assert "Archivo truncado" in text
    assert data["rows"] == [["DNA-0001-2026", "1234,56"]]


async def test_risk_event_impacts_and_date(ask, monkeypatch):
    attributes = {
        "OBJECTID": 1,
        "Evento": "Inundación",
        "EstadoDelEvento": "Seguimiento",
        "Provincia": "GUAYAS",
        "Canton": "DAULE",
        "FechaDelEvento": 1767225600000,
        "PersonasFallecidas": 0,
        "FamiliasAfectadas": 37,
        "ViviendasAfectadas": 12,
    }
    _stub(monkeypatch, sgr_client, "_coe2_layer_url", "https://example.test/COE2/MapServer/0")
    _stub(monkeypatch, sgr_client, "_get_json", {"features": [{"attributes": attributes}]})
    monkeypatch.setattr(sgr_client, "_events_cache", TtlCache(ttl_seconds=60))

    text, data = await ask("search_eventos_riesgo", provincia="Guayas")

    assert "Fecha: 2026-01-01" in text
    assert "Impacto: familias afectadas=37, viviendas afectadas=12" in text
    assert data["events"][0]["FamiliasAfectadas"] == 37


async def test_canton_population_and_region_filter(ask):
    text, data = await ask("lookup_ubicacion", query="Cuenca", nivel="canton")

    [cuenca] = data["cantones"]
    assert cuenca["codigo"] == "0101"
    assert f"{int(cuenca['poblacion']):,}" in text
    assert 500_000 < cuenca["poblacion"] < 900_000

    _text, costa = await ask("lookup_ubicacion", region="Costa", nivel="canton")
    assert {c["region"] for c in costa["cantones"]} == {"Costa"}
    assert 0 < costa["cantones_total"] < 226


# -- CKAN -------------------------------------------------------------------------


def _ckan(httpx_mock, action: str, result) -> None:
    import re

    httpx_mock.add_response(
        url=re.compile(re.escape(f"{_CKAN}/{action}") + r"\?.*"),
        json={"success": True, "result": result},
        is_reusable=True,
    )


_DATASET = {
    "id": "d1",
    "name": "recaudacion-prueba",
    "title": "Recaudación",
    "notes": "Recaudación mensual",
    "organization": {"name": "org", "title": "Entidad de prueba"},
    "metadata_modified": "2026-11-05T10:00:00",
    "license_title": "CC BY 4.0",
    "resources": [{"id": "r1", "name": "2026", "format": "CSV"}],
    "num_resources": 1,
    "extras": [{"key": "unidad", "value": "USD"}],
}


async def test_dataset_search_and_record(ask, httpx_mock):
    _ckan(httpx_mock, "package_search", {"count": 41, "results": [_DATASET]})
    _ckan(httpx_mock, "package_show", _DATASET)

    text, data = await ask("search_datasets", query="recaudacion")
    assert "41 dataset(s)" in text and "ID: recaudacion-prueba" in text and "Recursos: 1" in text
    assert (data["total"], data["results"][0]["id"]) == (41, "d1")

    text, data = await ask("get_dataset_info", dataset_id="recaudacion-prueba")
    assert "Última modificación: 2026-11-05T10:00:00" in text
    assert "Recursos: 1 archivo(s)" in text and "unidad: USD" in text
    assert (data["num_resources"], data["extras"]) == (1, {"unidad": "USD"})


async def test_resource_size_and_datastore_rows(ask, httpx_mock):
    resource = {
        "id": "r1",
        "name": "2026",
        "package_id": "d1",
        "format": "CSV",
        "size": 3 * 1024 * 1024 // 2,
        "url": "https://www.datosabiertos.gob.ec/x.csv",
    }
    _ckan(httpx_mock, "resource_show", resource)
    table = {
        "total": 5321,
        "fields": [{"id": "_id"}, {"id": "provincia"}, {"id": "monto"}],
        "records": [{"_id": 1, "provincia": "Azuay", "monto": 1234.56}],
    }
    _ckan(httpx_mock, "datastore_search", table)

    text, data = await ask("get_resource_info", resource_id="r1")
    assert "Tamaño: 1.5 MB" in text and data["size"] == 1572864

    text, data = await ask("query_resource_data", resource_id="r1", rows=1)
    assert "Total registros: 5321" in text and "Mostrando: 1 (offset=0)" in text
    assert "1234.56" in text
    assert data["records"] == [{"provincia": "Azuay", "monto": 1234.56}]


async def test_json_preview_says_when_records_were_left_out(httpx_mock):
    from helpers.tabular import preview_json

    url = "https://www.datosabiertos.gob.ec/x.json"
    records = [{"anio": 2020 + i, "valor": i * 1.5} for i in range(5)]
    features = [{"id": i, "properties": {"v": i}, "geometry": None} for i in range(5)]
    for body in (records, {"type": "FeatureCollection", "features": features}, [1, 2, 3, 4, 5]):
        httpx_mock.add_response(url=url, json=body)
        httpx_mock.add_response(url=url, json=body)

        cut = await preview_json(url, max_rows=2)
        whole = await preview_json(url, max_rows=5)

        assert (cut["truncated"], cut["total_records"], len(cut["rows"])) == (True, 5, 2)
        assert (whole["truncated"], len(whole["rows"])) == (False, 5)


# -- inclusive bounds ---------------------------------------------------------------


async def test_ember_hasta_keeps_the_final_period(monkeypatch):
    csv = "Entity,Code,Month,Carbon intensity\n" + "".join(
        f"Ecuador,ECU,2024-{m:02d},{100 + m}\n" for m in (10, 11, 12)
    )
    _stub(monkeypatch, ember_client, "_fetch", csv)

    result = await ember_client.get_serie(
        "carbon_intensity", frecuencia="M", desde="2024-10", hasta="2024-11"
    )

    assert [r["periodo"] for r in result["registros"]] == ["2024-10", "2024-11"]


async def test_an_earthquake_of_exactly_the_minimum_magnitude_counts(monkeypatch):
    csv = (
        "latitude,longitude,mag,depth,time,status,id,place\n"
        "-2.1,-77.6,4.0,10,2026/12/01 00:00:00,confirmed,exacto,Macas\n"
        "-2.1,-77.6,3.9,10,2026/12/01 00:00:00,confirmed,menor,Macas\n"
    )
    _stub(monkeypatch, igepn_client, "_get_text", csv)
    monkeypatch.setattr(igepn_client, "_events_cache", TtlCache(ttl_seconds=60))

    result = await igepn_client.list_earthquakes(min_magnitud=4.0)

    assert [e["id"] for e in result["events"]] == ["exacto"]


def test_a_cepalstat_dimension_missing_from_the_labels_keeps_its_raw_id():
    labels = {"dim_208": {"__dim_name__": "País", 221: "Ecuador"}}

    decoded = cepalstat_client._decode_record(
        {"value": "25.7", "dim_208": 221, "dim_999": 7}, labels
    )

    assert decoded == {"valor": "25.7", "País": "Ecuador", "dim_999": 7}
