import json
import socket
from decimal import Decimal

import pytest
from mcp.server.mcpserver import MCPServer

from helpers import csv_aggregate
from helpers.csv_aggregate import aggregate_bytes, parse_number
from tools.aggregate_csv import register_aggregate_csv_tool

URL = "https://www.sri.gob.ec/descargar/sri_ventas_2018.csv"

# Shaped like the SRI's 2017-2024 files: pipe-delimited, decimal comma.
_PIPE = (
    "AÑO|MES|CODIGO_SECTOR_N1|PROVINCIA|CANTON|TOTAL_VENTAS|TOTAL_COMPRAS\r\n"
    "2018|1|G|PICHINCHA|QUITO|1983956804,4900|1036053994,9100\r\n"
    "2018|2|G|PICHINCHA|QUITO|100,5000|50,2500\r\n"
    "2018|2|C|AZUAY|CUENCA|2119670,9200|1191057,1300\r\n"
    "2018|10|S|GALÁPAGOS|SANTA CRUZ|,0000|2747,5100\r\n"
    "2018|10|S|GALÁPAGOS|ISABELA|321111,6300|180174,8500\r\n"
).encode()

# Shaped like the 2025 file: BOM, comma-delimited, quoted decimal commas, and
# TOTAL_VENTAS ahead of TOTAL_COMPRAS.
_COMMA = (
    "AÑO,MES,CODIGO_SECTOR_N1,PROVINCIA,CANTON,TOTAL_VENTAS,TOTAL_COMPRAS\r\n"
    '2025,1,9,PICHINCHA,QUITO,"36631,46","57964,49"\r\n'
    '2025,1,A,AZUAY,SEVILLA DE ORO,0,"2314,5"\r\n'
    '2025,2,A,AZUAY,SEVILLA DE ORO,"10,5",0\r\n'
).encode("utf-8-sig")


def _agg(raw, **kwargs):
    kwargs.setdefault("group_by", [])
    kwargs.setdefault("sum_columns", [])
    kwargs.setdefault("filters", {})
    return aggregate_bytes(raw, **kwargs)


# -- numbers ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("194488,1500", Decimal("194488.15")),
        ("194488.1500", Decimal("194488.15")),
        (",0000", Decimal(0)),
        ("1.234,56", Decimal("1234.56")),
        ("1,234.56", Decimal("1234.56")),
        ("1,234,567", Decimal(1234567)),
        ("1.234.567", Decimal(1234567)),
        ("-12,5", Decimal("-12.5")),
        ("$ 1 200,50", Decimal("1200.50")),
        ("0", Decimal(0)),
    ],
)
def test_parse_number_reads_both_decimal_marks(text, expected):
    assert parse_number(text) == expected


@pytest.mark.parametrize("text", ["", "  ", "n/d", "-", "NaN", "Infinity", "12%", "(5)"])
def test_parse_number_returns_none_for_what_is_not_a_number(text):
    assert parse_number(text) is None


# -- grouping -----------------------------------------------------------------


def test_groups_a_pipe_file_with_decimal_commas():
    result = _agg(_PIPE, group_by=["PROVINCIA"], sum_columns=["TOTAL_VENTAS"])

    rows = {row[0]: row for row in result["rows"]}
    assert result["headers"] == ["PROVINCIA", "filas", "TOTAL_VENTAS"]
    assert result["delimitador"] == "|"
    assert rows["PICHINCHA"][1] == 2
    assert rows["PICHINCHA"][2] == pytest.approx(1983956804.49 + 100.5)
    assert rows["AZUAY"][1:] == [1, 2119670.92]
    assert rows["GALÁPAGOS"][1:] == [2, 321111.63]
    assert result["filas_leidas"] == result["filas_coinciden"] == 5
    assert result["totales"]["filas"] == 5
    assert result["totales"]["TOTAL_VENTAS"] == pytest.approx(
        1983956804.49 + 100.5 + 2119670.92 + 321111.63
    )


def test_groups_a_bom_comma_file_with_quoted_decimal_commas():
    result = _agg(_COMMA, group_by=["provincia"], sum_columns=["total_compras", "total_ventas"])

    rows = {row[0]: row for row in result["rows"]}
    assert result["delimitador"] == ","
    assert result["headers"] == ["PROVINCIA", "filas", "TOTAL_COMPRAS", "TOTAL_VENTAS"]
    assert rows["PICHINCHA"][1:] == [1, 57964.49, 36631.46]
    assert rows["AZUAY"][1:] == [2, 2314.5, 10.5]


def test_totals_are_exact_where_floats_drift():
    raw = b"g|v\n" + b"a|0,1\n" * 10
    result = _agg(raw, group_by=["g"], sum_columns=["v"])

    assert result["rows"][0][2] == 1.0
    # sum() of floats is compensated from Python 3.12, so add them one by one.
    naive = 0.0
    for _ in range(10):
        naive += 0.1
    assert naive != 1.0


def test_column_names_ignore_case_and_accents():
    result = _agg(_PIPE, group_by=["ano", "Codigo Sector N1"], sum_columns=["total ventas"])

    assert result["headers"][:2] == ["AÑO", "CODIGO_SECTOR_N1"]
    assert result["grupos"] == 3


def test_no_group_by_gives_one_total_row():
    result = _agg(_PIPE, sum_columns=["TOTAL_COMPRAS"])

    assert result["grupos"] == 1
    assert result["rows"][0][:2] == [
        5,
        pytest.approx(1036053994.91 + 50.25 + 1191057.13 + 2747.51 + 180174.85),
    ]


def test_no_group_and_no_sum_only_counts_rows():
    result = _agg(_PIPE, filters={"PROVINCIA": ["Azuay"]})

    assert result["headers"] == ["filas"]
    assert result["rows"] == [[1]]
    assert result["totales"] == {"filas": 1}


# -- filters ------------------------------------------------------------------


def test_filters_match_a_list_of_values_without_case_or_accents():
    result = _agg(
        _PIPE,
        group_by=["PROVINCIA"],
        sum_columns=["TOTAL_VENTAS"],
        filters={"provincia": ["galapagos", "AZUAY"]},
    )

    assert {row[0] for row in result["rows"]} == {"GALÁPAGOS", "AZUAY"}
    assert result["filas_leidas"] == 5
    assert result["filas_coinciden"] == 3


def test_a_numeric_filter_matches_the_number_not_the_spelling():
    raw = b"mes|v\n01|5\n1|6\n2|7\n10|8\n"
    result = _agg(raw, group_by=["mes"], sum_columns=["v"], filters={"mes": ["1", "10"]})

    assert {row[0]: row[2] for row in result["rows"]} == {"01": 5.0, "1": 6.0, "10": 8.0}


def test_two_filters_must_both_hold():
    result = _agg(
        _PIPE,
        sum_columns=["TOTAL_VENTAS"],
        filters={"PROVINCIA": ["PICHINCHA"], "MES": ["2"]},
    )

    assert result["rows"] == [[1, 100.5]]


# -- cells that are not numbers ------------------------------------------------


def test_blank_and_text_cells_are_counted_not_totalled():
    raw = b"g,v\na,5\na,\na,n/d\na,2\n"
    result = _agg(raw, group_by=["g"], sum_columns=["v"])

    assert result["rows"] == [["a", 4, 7.0]]
    assert result["celdas_vacias"] == {"v": 1}
    assert result["celdas_no_numericas"] == {"v": 1}


def test_short_rows_and_blank_lines_do_not_break_the_read():
    raw = b"g,v\na,5\n\nb\n,,,\na,1\n"
    result = _agg(raw, group_by=["g"], sum_columns=["v"], order_by="g")

    assert result["rows"] == [["a", 2, 6.0], ["b", 1, 0.0]]
    assert result["celdas_vacias"] == {"v": 1}


# -- ordering and limit -------------------------------------------------------


def test_default_order_is_the_first_total_biggest_first():
    result = _agg(_PIPE, group_by=["PROVINCIA"], sum_columns=["TOTAL_VENTAS", "TOTAL_COMPRAS"])

    assert [row[0] for row in result["rows"]] == ["PICHINCHA", "AZUAY", "GALÁPAGOS"]


def test_default_order_without_totals_is_the_biggest_count():
    result = _agg(_PIPE, group_by=["PROVINCIA"])

    assert result["rows"][-1] == ["AZUAY", 1]
    assert result["rows"][0][1] == 2


def test_a_group_column_sorts_ascending_and_numbers_sort_as_numbers():
    result = _agg(_PIPE, group_by=["MES"], sum_columns=["TOTAL_VENTAS"], order_by="MES")

    assert [row[0] for row in result["rows"]] == ["1", "2", "10"]

    result = _agg(_PIPE, group_by=["MES"], sum_columns=["TOTAL_VENTAS"], order_by="mes desc")

    assert [row[0] for row in result["rows"]] == ["10", "2", "1"]


def test_order_by_a_total_ascending():
    result = _agg(
        _PIPE, group_by=["PROVINCIA"], sum_columns=["TOTAL_VENTAS"], order_by="total_ventas asc"
    )

    assert result["rows"][0][0] == "GALÁPAGOS"


def test_limit_cuts_the_rows_but_not_the_totals():
    result = _agg(_PIPE, group_by=["PROVINCIA"], sum_columns=["TOTAL_VENTAS"], limit=1)

    assert len(result["rows"]) == 1
    assert result["grupos"] == 3
    assert result["truncated"] is True
    assert result["totales"]["filas"] == 5


# -- errors and encodings -----------------------------------------------------


def test_an_unknown_column_lists_the_real_ones():
    with pytest.raises(ValueError, match="TOTAL_VENTAS") as exc:
        _agg(_PIPE, group_by=["PROVINCIAS"])

    assert "'PROVINCIAS'" in str(exc.value)


def test_an_unknown_filter_column_and_order_column_are_refused():
    with pytest.raises(ValueError, match="filters_json"):
        _agg(_PIPE, filters={"REGION": ["x"]})
    with pytest.raises(ValueError, match="order_by"):
        _agg(_PIPE, group_by=["PROVINCIA"], order_by="nope")


def test_an_empty_file_is_refused():
    with pytest.raises(ValueError, match="vacío"):
        _agg(b"")


def test_a_windows_1252_file_keeps_its_accents():
    raw = "prov;v\nGalápagos;1,5\nGalápagos;2,5\n".encode("cp1252")
    result = _agg(raw, group_by=["prov"], sum_columns=["v"])

    assert result["delimitador"] == ";"
    assert result["rows"] == [["Galápagos", 2, 4.0]]


def test_skip_rows_jumps_over_a_title_block():
    raw = b"Reporte de ventas\nFuente: SRI\ng,v\na,1\na,2\n"
    result = _agg(raw, group_by=["g"], sum_columns=["v"], skip_rows=2)

    assert result["rows"] == [["a", 2, 3.0]]


def test_a_quoted_field_with_a_newline_stays_one_row():
    raw = b'g,v\n"a\nb",5\nc,1\n'
    result = _agg(raw, group_by=["g"], sum_columns=["v"], order_by="v desc")

    assert result["filas_leidas"] == 2
    assert result["rows"][0] == ["a\nb", 1, 5.0]


def test_too_many_groups_is_refused(monkeypatch):
    monkeypatch.setattr(csv_aggregate, "MAX_GROUPS", 2)

    with pytest.raises(ValueError, match="grupos distintos"):
        _agg(_PIPE, group_by=["MES"])


# -- download -----------------------------------------------------------------


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    csv_aggregate._cache.clear()
    yield
    csv_aggregate._cache.clear()


async def _url(**kwargs):
    kwargs.setdefault("group_by", ["PROVINCIA"])
    kwargs.setdefault("sum_columns", ["TOTAL_VENTAS"])
    kwargs.setdefault("filters", {})
    return await csv_aggregate.aggregate_url(URL, **kwargs)


async def test_reads_the_whole_file_and_answers_a_repeat_from_memory(httpx_mock):
    httpx_mock.add_response(url=URL, content=_PIPE)

    first = await _url()
    second = await _url()

    assert first["bytes_leidos"] == len(_PIPE)
    assert first["rows"][0][0] == "PICHINCHA"
    assert second == first
    assert len(httpx_mock.get_requests()) == 1


async def test_a_different_question_downloads_again(httpx_mock):
    httpx_mock.add_response(url=URL, content=_PIPE, is_reusable=True)

    await _url()
    await _url(group_by=["MES"])

    assert len(httpx_mock.get_requests()) == 2


async def test_a_file_over_the_cap_is_refused_not_summed_in_part(httpx_mock, monkeypatch):
    monkeypatch.setattr(csv_aggregate, "MAX_BYTES", 64)
    httpx_mock.add_response(url=URL, content=_PIPE)

    with pytest.raises(ValueError, match="incompleto"):
        await _url()


@pytest.mark.parametrize(
    "body",
    [b"PK\x03\x04rest", b"\x1f\x8bgzip", b"<html><body>Error</body></html>"],
)
async def test_a_zip_gzip_or_web_page_is_refused(httpx_mock, body):
    httpx_mock.add_response(url=URL, content=body)

    with pytest.raises(ValueError):
        await _url()


@pytest.mark.parametrize("name", ["datos.zip", "libro.XLSX", "reporte.pdf", "a.csv.gz"])
async def test_a_url_that_is_not_text_is_refused_before_downloading(httpx_mock, name):
    with pytest.raises(ValueError, match="Este archivo"):
        await csv_aggregate.aggregate_url(
            f"https://example.org/{name}", group_by=[], sum_columns=[], filters={}
        )

    assert httpx_mock.get_requests() == []


# -- the tool -----------------------------------------------------------------


def _server():
    server = MCPServer("test")
    register_aggregate_csv_tool(server)
    return server


async def test_tool_returns_groups_totals_and_the_columns_as_json(httpx_mock):
    httpx_mock.add_response(url=URL, content=_PIPE)

    result = await _server().call_tool(
        "aggregate_csv",
        {
            "url": URL,
            "group_by": "PROVINCIA",
            "sum_columns": "TOTAL_VENTAS",
            "filters_json": '{"MES": [1, 2]}',
            "format": "json",
        },
    )
    payload = json.loads(result.content[0].text)

    assert payload["headers"] == ["PROVINCIA", "filas", "TOTAL_VENTAS"]
    assert [row[0] for row in payload["rows"]] == ["PICHINCHA", "AZUAY"]
    assert payload["filas_coinciden"] == 3
    assert payload["filters"] == {"MES": ["1", "2"]}
    assert "TOTAL_COMPRAS" in payload["columnas"]
    assert payload["metadatos"]["contrato"] == "ecudatamcp.response.v1"


async def test_tool_text_shows_the_table_the_totals_and_the_warnings(httpx_mock):
    raw = b"g,v\na,5\na,\nb,2\n"
    httpx_mock.add_response(url=URL, content=raw)

    text = (
        (
            await _server().call_tool(
                "aggregate_csv", {"url": URL, "group_by": "g", "sum_columns": "v"}
            )
        )
        .content[0]
        .text
    )

    assert "Filas leídas: 3" in text
    assert "Celdas vacías" in text
    assert "Totales sobre todas las filas que cumplen:" in text
    assert "- v: 7" in text
    assert "Columnas del archivo: g, v" in text


@pytest.mark.parametrize(
    ("filters_json", "message"),
    [
        ("{no", "no es JSON válido"),
        ("[1]", "objeto JSON"),
        ('{"MES": {"a": 1}}', "un valor o una lista"),
    ],
)
async def test_tool_refuses_bad_filters_before_downloading(httpx_mock, filters_json, message):
    with pytest.raises(Exception, match=message):
        await _server().call_tool("aggregate_csv", {"url": URL, "filters_json": filters_json})

    assert httpx_mock.get_requests() == []


async def test_tool_names_the_columns_when_one_is_not_found(httpx_mock):
    httpx_mock.add_response(url=URL, content=_PIPE)

    with pytest.raises(Exception, match="No hay una columna 'NOPE'"):
        await _server().call_tool("aggregate_csv", {"url": URL, "group_by": "NOPE"})


def test_skip_rows_past_the_end_stops_at_the_end():
    with pytest.raises(ValueError, match="vacío"):
        aggregate_bytes(b"a,b\n1,2\n", group_by=["a"], sum_columns=[], filters={}, skip_rows=10**12)


def test_a_line_too_long_to_hold_is_refused(monkeypatch):
    monkeypatch.setattr(csv_aggregate, "_MAX_LINE_CHARS", 100)
    for raw in (b"a" * 500, b"a,b\n" + b"1" * 500):
        with pytest.raises(ValueError, match="línea de más de"):
            aggregate_bytes(raw, group_by=["a"], sum_columns=[], filters={})


def test_group_keys_have_a_total_size_limit(monkeypatch):
    monkeypatch.setattr(csv_aggregate, "_MAX_KEY_CHARS", 50)
    raw = b"a,b\n" + b"".join(b"%020d,1\n" % n for n in range(5))
    with pytest.raises(ValueError, match="memoria"):
        aggregate_bytes(raw, group_by=["a"], sum_columns=["b"], filters={})


# -- thousands or decimals ------------------------------------------------------


@pytest.mark.parametrize(
    ("cells", "total"),
    [
        (["1.250.000", "950.000", "1.234,56"], 2201234.56),
        (["1,250,000", "950,000"], 2200000.0),
        (["10,5", "1.234"], 1244.5),
        (["0.5", "1,234"], 1234.5),
        (["10,5", "1,234"], 11.734),
    ],
)
def test_a_columns_clear_cells_settle_its_ambiguous_ones(cells, total):
    raw = "\n".join(["g;v", *(f"a;{c}" for c in cells)]).encode()
    result = _agg(raw, group_by=["g"], sum_columns=["v"])

    assert result["totales"]["v"] == pytest.approx(total)
    assert result["rows"][0][2] == pytest.approx(total)
    assert result["separador_ambiguo"] == {}


def test_rows_left_out_by_a_filter_still_settle_the_column():
    raw = b"g;v\na;950.000\nb;1.250.000\n"
    result = _agg(raw, sum_columns=["v"], filters={"g": ["a"]})

    assert result["totales"]["v"] == 950000.0


@pytest.mark.parametrize("extra", [[], ["1.234,56", "1,234.56"]])
def test_a_column_that_does_not_settle_is_declared_with_both_totals(extra):
    raw = "\n".join(["g;v", "a;4,288", "a;950", *(f"b;{c}" for c in extra)]).encode()
    result = _agg(raw, sum_columns=["v"])

    base = 950 + 1234.56 * len(extra)
    doubt = result["separador_ambiguo"]["v"]
    assert doubt["celdas"] == 1
    assert doubt["ejemplo"] == "4,288"
    assert doubt["total_como_decimal"] == result["totales"]["v"] == pytest.approx(base + 4.288)
    assert doubt["total_como_miles"] == pytest.approx(base + 4288)


@pytest.mark.parametrize("text", ["01.02.2024", "1.2.3", "1_000", "12,34,567"])
def test_separators_that_do_not_group_thousands_are_not_a_number(text):
    assert parse_number(text) is None


# -- malformed rows -------------------------------------------------------------


def test_a_row_wider_than_the_header_is_left_out_and_counted():
    # An unquoted decimal comma: 194488,15 would be summed as 194488.
    result = _agg(b"g,v\na,194488,15\nb,10\nc,5,\n", sum_columns=["v"])

    assert result["filas_con_columnas_de_mas"] == 1
    assert result["totales"] == {"filas": 2, "v": 15.0}


def test_a_file_whose_rows_are_all_wider_than_the_header_is_refused():
    with pytest.raises(ValueError, match="más columnas que el encabezado"):
        _agg(b"g,v\n1,a,5\n2,b,6\n", sum_columns=["v"])


def test_records_inside_an_unclosed_quote_are_counted():
    raw = b'n|v\nA|1\n"EL BUEN PAN|100\nB|1000\nC|5\nD "X"|7\nE|9\n'
    result = _agg(raw, sum_columns=["v"])

    assert result["totales"]["v"] == 17.0
    assert result["lineas_absorbidas_por_comillas"] == 2


async def test_tool_text_declares_doubtful_separators_and_malformed_rows(httpx_mock):
    raw = b'n|v|w\nA|4,288|1\nB|1|2|3\nC|1\n"D|1|1\nE|1|1\nF"|1|1\n'
    httpx_mock.add_response(url=URL, content=raw)

    result = await _server().call_tool("aggregate_csv", {"url": URL, "sum_columns": "v"})
    text = result.content[0].text

    assert "como miles sería 4,290" in text
    assert "1 filas tienen más valores" in text
    assert "1 filas tienen menos valores" in text
    assert "1 líneas con forma de registro" in text


def test_one_broken_byte_does_not_change_the_rest_of_a_utf8_file():
    raw = b"canton;n\n" + "CAÑAR;1\n".encode() * 3 + b"X\xff;1\n"

    result = aggregate_bytes(
        raw, group_by=["canton"], sum_columns=["n"], filters={"canton": ["CAÑAR"]}
    )

    assert result["rows"] == [["CAÑAR", 3, 3.0]]


SYMBOLS = b"PROVINCIA;VENTAS %;VENTAS\nAzuay;12,5;1000,5\nLoja;87,5;7000,5\n"


@pytest.mark.parametrize("name", ["VENTAS", "ventas", " VENTAS "])
def test_the_exact_column_wins_over_one_that_differs_by_a_symbol(name):
    result = aggregate_bytes(SYMBOLS, group_by=[], sum_columns=[name], filters={})

    assert result["totales"] == {"filas": 2, "VENTAS": 8001.0}


def test_filters_and_order_use_the_exact_column():
    raw = "AÑO *;AÑO;N\n2024;2023;1\n2023;2024;10\n".encode()
    filtered = aggregate_bytes(raw, group_by=[], sum_columns=["N"], filters={"AÑO": ["2024"]})
    ordered = aggregate_bytes(
        SYMBOLS,
        group_by=["PROVINCIA"],
        sum_columns=["VENTAS %", "VENTAS"],
        filters={},
        order_by="VENTAS asc",
    )

    assert filtered["totales"]["N"] == 10.0
    assert [row[0] for row in ordered["rows"]] == ["Azuay", "Loja"]


@pytest.mark.parametrize(
    ("header", "name"), [("P;TOTAL;TOTAL", "TOTAL"), ("P;TOTAL %;TOTAL *", "total")]
)
@pytest.mark.parametrize("use", ["group_by", "sum_columns", "filters"])
def test_a_name_that_fits_two_columns_is_refused(header, name, use):
    arguments = {"group_by": [], "sum_columns": [], "filters": {}}
    arguments[use] = {name: ["1"]} if use == "filters" else [name]

    with pytest.raises(ValueError, match=r"2 columnas.*\(columna 2\).*\(columna 3\)"):
        aggregate_bytes(f"{header}\nA;1;1000\n".encode(), **arguments)


def test_order_by_a_name_that_fits_two_columns_is_refused():
    with pytest.raises(ValueError, match="varias columnas"):
        aggregate_bytes(
            b"P;TOTAL %;TOTAL *\nA;1;1000\n",
            group_by=["P"],
            sum_columns=["TOTAL %", "TOTAL *"],
            filters={},
            order_by="TOTAL",
        )


def test_a_name_made_of_symbols_does_not_match_a_blank_header():
    with pytest.raises(ValueError, match="No hay una columna"):
        aggregate_bytes(b"P;;N\nA;1;2\n", group_by=[], sum_columns=["%"], filters={})
