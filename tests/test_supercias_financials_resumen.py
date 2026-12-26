"""Grouped figures of search_ranking(agrupar=...), on a small invented export."""

import json
import sqlite3

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from helpers.sources import supercias_financials as sf
from tools.get_financials import register_get_financials_tool
from tools.search_ranking import register_search_ranking_tool

_COLUMNS = (
    "anio, expediente, posicion_general, id_estado_financiero, ciiu_n1, ciiu_n6, cod_segmento, "
    "ingresos_ventas, ingresos_totales, activos, utilidad_an_imp, utilidad_ejercicio, "
    "utilidad_neta, impuesto_renta, patrimonio, n_empleados, roe"
)


def _row(anio, exp, ciiu, size, sales, assets, profit, staff, roe=None, statement=True):
    return (
        anio,
        exp,
        exp if statement else None,
        exp * 10 if statement else None,
        ciiu[0] if ciiu else None,
        ciiu,
        size,
        sales,
        sales,
        assets,
        profit,
        profit,
        profit,
        1.0 if statement and anio != 2010 else 0.0,  # impuesto_renta
        assets,
        staff,
        roe,
    )


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    path = tmp_path / "financials.sqlite3"
    conn = sqlite3.connect(path)
    conn.execute(f"CREATE TABLE ranking ({_COLUMNS})")
    rows = [
        _row(2008, 1, None, None, 100.0, 50.0, 5.0, 3),
        # 2010: the source has 0 for (nearly) every filing.
        *(_row(2010, i, "C1010.11", 1, 0.0, 0.0, 0.0, 2) for i in range(1, 10)),
        _row(2010, 10, "C1010.11", 4, 9000.0, 9000.0, 10.0, 90),
        _row(2024, 1, "C1010.11", 1, 100.0, 1000.0, 10.0, 4, 0.10),
        _row(2024, 2, "C1010.11", 4, 900.0, 2000.0, 30.0, 20, 0.30),
        # A profit no company this size can have.
        _row(2024, 3, "C1104.01", 4, 500.0, 800.0, 4.8e14, 911_384_670, None),
        _row(2024, 4, "G4711.01", 2, 0.0, 700.0, -20.0, 6, -0.05),
        # No statement: its zeros are missing values, its head count is real.
        _row(2024, 5, "G4711.01", 1, 0.0, 0.0, 0.0, 8, None, statement=False),
        _row(2025, 1, "C1010.11", 1, 200.0, 1500.0, 12.0, 5, 0.12),
        # Expediente 9 is not in the registry.
        _row(2025, 9, "G4711.01", 1, 50.0, 60.0, 1.0, 1, 0.02),
    ]
    conn.executemany(f"INSERT INTO ranking VALUES ({', '.join('?' * 17)})", rows)
    conn.execute("CREATE TABLE companias (expediente, ruc, nombre, provincia)")
    conn.executemany(
        "INSERT INTO companias VALUES (?, ?, ?, ?)",
        [
            (i, None, f"EMPRESA {i}", "LOS RIOS" if i in (1, 4) else "SANTA ELENA")
            for i in range(1, 6)
        ]
        + [(8, None, "EMPRESA 8", "SANTO DOMINGO DE LOS TSACHILAS")],
    )
    conn.execute("CREATE TABLE segmentos (id_segmento, segmento)")
    conn.executemany(
        "INSERT INTO segmentos VALUES (?, ?)",
        [(1, "MICROEMPRESA"), (2, "PEQUEÑA"), (3, "MEDIANA"), (4, "GRANDE")],
    )
    conn.execute("CREATE TABLE ciiu (ciiu, descripcion)")
    conn.executemany(
        "INSERT INTO ciiu VALUES (?, ?)",
        [("C", "MANUFACTURA."), ("G", "COMERCIO."), ("C10", "ALIMENTOS."), ("G47", "MINORISTA.")],
    )
    conn.execute(f"PRAGMA user_version = {sf.SCHEMA_VERSION}")
    conn.commit()
    conn.close()
    monkeypatch.setattr(sf, "DB_PATH", path)
    monkeypatch.setattr(sf, "_trigger_background_build", lambda: None)


async def _call(**kwargs):
    mcp = MCPServer("test")
    register_search_ranking_tool(mcp)
    result = await mcp._tool_manager.get_tool("search_ranking").fn(**kwargs)
    data = result.structured_content
    return data, result.content[0].text, {g["grupo"]: g for g in data["grupos"]}


async def test_history_counts_missing_values_apart_from_zeros():
    data, text, by_year = await _call(agrupar="anio")

    assert (data["metrica"], data["unidad"]) == ("ingresos_ventas", "USD")
    g = by_year[2024]
    assert (g["suma"], g["mediana"]) == (1500.0, 300.0)  # median of 0, 100, 500, 900
    assert (g["companias"], g["con_valor"], g["sin_valor"], g["en_cero"]) == (5, 4, 1, 1)
    assert g["mayor_compania"] == {"expediente": 2, "pct": 60.0}
    assert "2024: suma USD 1,500.00 · mediana USD 300.00" in text
    assert "5 compañías · 4 con valor · 1 sin valor · 1 en 0" in text
    assert "2025 es el año fiscal más reciente y puede estar incompleto" in text
    assert "No es una consulta en tiempo real" in text
    assert data["metadatos"]["frescura"] == "daily_bulk"


async def test_a_year_the_source_never_loaded_has_no_figures():
    _, text, by_year = await _call(agrupar="anio")

    assert (by_year[2010]["suma"], by_year[2010]["mediana"]) == (None, None)
    assert (by_year[2010]["con_valor"], by_year[2010]["en_cero"]) == (10, 9)
    assert "2010: suma sin dato · mediana sin dato" in text
    assert "Suma y mediana omitidas en 2010" in text
    # The check is on the whole country, so a filter cannot bring them back.
    _, _, large = await _call(agrupar="anio", tamano="grande")
    assert large[2010]["suma"] is None


async def test_impossible_profit_is_left_out_and_counted():
    _, text, by_year = await _call(agrupar="anio", order_by="utilidad_ejercicio")

    g = by_year[2024]
    assert (g["suma"], g["mediana"]) == (20.0, 10.0)  # 10, 30, -20
    assert (g["companias"], g["con_valor"], g["sin_valor"]) == (5, 3, 1)
    assert g["excluidos_por_imposibles"] == 1
    assert "Se excluyeron 1 valor(es) imposibles" in text
    assert "1 excluidas" in text


async def test_impossible_loss_is_compared_with_the_largest_company():
    conn = sqlite3.connect(sf.DB_PATH)
    conn.execute(
        "UPDATE ranking SET utilidad_ejercicio = -3e12 WHERE anio = 2024 AND expediente = 1"
    )
    # A small company can lose more than 10x what it has left.
    conn.execute(
        "UPDATE ranking SET utilidad_ejercicio = -1900, activos = 100 WHERE expediente = 4"
    )
    conn.commit()
    conn.close()

    _, _, by_year = await _call(agrupar="anio", order_by="utilidad_ejercicio")
    assert by_year[2024]["excluidos_por_imposibles"] == 2
    assert by_year[2024]["suma"] == -1870.0


async def test_employees_keep_companies_without_statement():
    _, text, groups = await _call(agrupar="anio", anio=2024, order_by="n_empleados")

    g = groups[2024]
    assert (g["suma"], g["mediana"], g["con_valor"]) == (38, 7.0, 4)  # 4, 20, 6, 8
    assert (g["excluidos_por_imposibles"], g["sin_estado_financiero"]) == (1, 1)
    assert "suma 38 · mediana 7" in text
    assert "autorreportado" in text


async def test_ratios_only_have_a_median():
    data, text, groups = await _call(agrupar="ciiu_seccion", anio=2024, order_by="roe")

    assert groups["C"]["suma"] is None
    # Of 10/1000 and 30/2000, the profits over equity: not the published 0.10 and 0.30.
    assert (groups["C"]["mediana"], groups["C"]["con_valor"], groups["C"]["sin_valor"]) == (
        0.01,
        2,
        1,
    )
    assert groups["G"]["mediana"] == -0.03
    assert "suma" not in text.split("\n\n")[1]
    assert "se da solo la mediana" in text
    assert data["unidad"] == "razón"


async def test_groups_default_to_the_latest_year_and_name_the_unclassified():
    data, text, groups = await _call(agrupar="provincia")

    assert data["anio"] == 2025
    assert groups["LOS RIOS"]["suma"] == 200.0
    assert groups[None]["suma"] == 50.0
    assert data["grupos"][-1]["grupo"] is None
    assert "Sin dato en la fuente: suma USD 50.00" in text
    assert "directorio actual" in text


async def test_division_filter_and_size_groups():
    data, text, _ = await _call(agrupar="tamano", anio=2024, ciiu_n1="c10")

    assert [(g["nombre"], g["suma"]) for g in data["grupos"]] == [
        ("MICROEMPRESA", 100.0),
        ("GRANDE", 900.0),
    ]
    assert "Filtros: ciiu=C10" in text
    _, text, groups = await _call(agrupar="ciiu_division", anio=2024)
    assert groups["C10"]["suma"] == 1000.0
    assert "C10 — ALIMENTOS: suma" in text


async def test_history_names_the_years_a_filter_leaves_out():
    data, text, by_year = await _call(agrupar="anio", ciiu_n1="C", provincia="los ríos")

    assert data["filtros"] == {"ciiu": "C", "provincia": "LOS RIOS"}
    assert 2008 not in by_year
    assert "Sin dato para esta consulta en 2008. Supercías publica el CIIU desde 2009" in text


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"agrupar": "tamano", "anio": 2008}, "tamaño no está disponible para 2008"),
        ({"agrupar": "provincia", "anio": 1999}, "Años disponibles: 2008, 2010, 2024-2025"),
        ({"agrupar": "provincia", "anio": 2010, "order_by": "roe"}, "roe no tiene datos para 2010"),
        ({"agrupar": "anio", "order_by": "expediente"}, "no se puede resumir"),
        ({"agrupar": "anio", "ciiu_n1": "C99"}, "no existe: con agrupar"),
        ({"agrupar": "anio", "provincia": "sant"}, "Disponibles: LOS RIOS, SANTA ELENA"),
        ({"agrupar": "anio", "tamano": "enorme"}, "Disponibles: MICROEMPRESA"),
    ],
)
async def test_unusable_requests_say_why(kwargs, message):
    with pytest.raises(ToolError, match=message):
        await _call(**kwargs)


async def test_unknown_group_in_the_client_is_an_error():
    from helpers.sources.supercias_financials_resumen import summarize_ranking

    with pytest.raises(ValueError, match="agrupar inválido"):
        await summarize_ranking("ciudad")


async def test_json_text_matches_the_structured_result():
    mcp = MCPServer("test")
    register_search_ranking_tool(mcp)
    fn = mcp._tool_manager.get_tool("search_ranking").fn
    payload = json.loads((await fn(agrupar="anio", anio=2025, format="json")).content[0].text)
    assert payload["grupos"][0]["suma"] == 250.0


async def test_company_list_takes_province_and_size():
    result = await sf.search_ranking(anio=2024, provincia="Los Ríos", tamano="pequena")

    assert result["total"] == 1
    assert [c["expediente"] for c in result["companias"]] == [4]
    assert result["filtros"] == {"provincia": "LOS RIOS", "tamano": "PEQUEÑA"}


async def _company(expediente, **kwargs):
    mcp = MCPServer("test")
    register_get_financials_tool(mcp)
    result = await mcp._tool_manager.get_tool("get_financials").fn(
        expediente_or_ruc=str(expediente), **kwargs
    )
    return result.structured_content, result.content[0].text


async def _list(**kwargs):
    mcp = MCPServer("test")
    register_search_ranking_tool(mcp)
    result = await mcp._tool_manager.get_tool("search_ranking").fn(**kwargs)
    return result.structured_content, result.content[0].text


async def test_company_record_nulls_the_zeros_of_a_year_never_loaded():
    data, text = await _company(1)
    by_year = {y["anio"]: y for y in data["years"]}

    assert by_year[2010]["ingresos_ventas"] is None
    assert by_year[2010]["activos"] is None
    assert by_year[2010]["n_empleados"] == 2
    assert "ingresos_ventas" in by_year[2010]["valores_desconocidos"]
    assert "Ingresos por ventas: 0" not in text
    assert "Sin dato (la fuente trae 0, valor desconocido): ingresos_ventas" in text
    assert "En 2010 el propio archivo de Supercías trae 0" in text
    # Other years keep their figures, and a filing with real values keeps them.
    assert by_year[2024]["ingresos_ventas"] == 100.0
    assert "valores_desconocidos" not in by_year[2024]
    data, _ = await _company(10)
    assert data["years"][0]["ingresos_ventas"] == 9000.0


async def test_a_zero_in_a_loaded_year_stays_zero():
    data, text = await _company(4)

    assert data["years"][0]["ingresos_ventas"] == 0.0
    assert "valores_desconocidos" not in data["years"][0]
    assert "Ingresos por ventas: 0.0" in text


async def test_ranking_by_an_unloaded_metric_says_so_and_sorts_unknowns_last():
    data, text = await _list(anio=2010, order_by="activos", limit=3)

    assert [c["activos"] for c in data["companias"]] == [9000.0, None, None]
    assert "Solo 1 de 10 compañías traen activos distinto de 0 en 2010" in text
    assert "Activos: 0" not in text
    data, text = await _list(anio=2024, order_by="activos")
    assert "utilizable" not in text


async def test_impossible_values_are_flagged_and_kept():
    data, text = await _list(anio=2024, order_by="utilidad_neta", descending=True, limit=1)

    top = data["companias"][0]
    assert top["utilidad_neta"] == 4.8e14
    assert set(top["valores_dudosos"]) == {
        "utilidad_an_imp",
        "utilidad_ejercicio",
        "utilidad_neta",
        "n_empleados",
    }
    assert "Hay valores imposibles en la fuente" in text
    assert "Dudoso — utilidad_neta 480000000000000.0: valor imposible" in text
    _, text = await _company(3, anio=2024)
    assert "Dudoso — n_empleados 911384670: valor imposible: más de un millón" in text


async def test_profit_with_the_wrong_sign_in_2020_is_flagged():
    conn = sqlite3.connect(sf.DB_PATH)
    row = list(_row(2020, 1, "C1010.11", 1, 100.0, 100.0, 10.0, 4, 0.1))
    row[10] = row[12] = -8.0  # utilidad_an_imp, utilidad_neta
    conn.execute(f"INSERT INTO ranking VALUES ({', '.join('?' * 17)})", row)
    conn.commit()
    conn.close()

    data, text = await _company(1, anio=2020)
    assert data["years"][0]["utilidad_neta"] == -8.0
    assert set(data["years"][0]["valores_dudosos"]) == {"utilidad_an_imp", "utilidad_neta", "roe"}
    assert "el signo de utilidad_an_imp y utilidad_neta no es fiable" in text
    _, text = await _list(anio=2020)
    assert "Usa utilidad_ejercicio" in text


def _insert(anio, exp, *, ventas=1000.0, activos=1000.0, patrimonio=500.0, **values):
    """One filing with the given profit columns and ratios."""
    row = {
        "anio": anio,
        "expediente": exp,
        "posicion_general": exp,
        "id_estado_financiero": exp,
        "ciiu_n1": "C",
        "ingresos_ventas": ventas,
        "ingresos_totales": ventas,
        "activos": activos,
        "patrimonio": patrimonio,
        **values,
    }
    conn = sqlite3.connect(sf.DB_PATH)
    present = {r[1] for r in conn.execute("PRAGMA table_info(ranking)")}
    for column in row.keys() - present:
        conn.execute(f"ALTER TABLE ranking ADD COLUMN {column}")
    conn.execute(
        f"INSERT INTO ranking ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
        list(row.values()),
    )
    conn.commit()
    conn.close()


def _profits(ejercicio, neta):
    return {"utilidad_ejercicio": ejercicio, "utilidad_an_imp": ejercicio, "utilidad_neta": neta}


async def test_a_loss_published_as_a_positive_ratio_is_flagged_and_signed():
    _insert(2023, 20, **_profits(-400.0, -450.0), roe=0.9, roa=0.45)
    _insert(2023, 21, **_profits(80.0, 60.0), roe=0.12, roa=0.06)

    data, text = await _company(20, anio=2023)
    year = data["years"][0]
    assert (year["roe"], year["roa"]) == (0.9, 0.45)  # published values stay
    assert (year["roe_con_signo"], year["roa_con_signo"]) == (-0.9, -0.45)
    assert set(year["valores_dudosos"]) == {"roe", "roa"}
    assert "Dudoso — roe 0.9: publicado sin signo: la compañía tuvo pérdida" in text
    assert "ROE con signo: -0.9" in text

    data, _ = await _company(21, anio=2023)
    assert "valores_dudosos" not in data["years"][0]
    assert data["years"][0]["roe_con_signo"] == 0.12


async def test_ranking_by_roe_puts_losses_below_gains_and_unknown_signs_last():
    _insert(2023, 20, **_profits(-400.0, -450.0), roe=0.9)
    _insert(2023, 21, **_profits(80.0, 60.0), roe=0.12)
    _insert(2023, 22, **_profits(90.0, 70.0), patrimonio=-10.0, roe=7.0)

    data, text = await _list(anio=2023, order_by="roe", descending=True)
    assert [c["expediente"] for c in data["companias"]] == [21, 20, 22]
    assert "patrimonio negativo" in data["companias"][2]["valores_dudosos"]["roe"]
    assert "El orden usa roe_con_signo, no roe." in text
    assert "1 de 3 compañías van al final porque su roe no es fiable" in text
    data, _ = await _list(anio=2023, order_by="roe")
    assert [c["expediente"] for c in data["companias"]] == [20, 21, 22]


@pytest.mark.parametrize(
    ("anio", "ejercicio", "neta", "signed"),
    [
        (2020, 100.0, -300.0, None),  # false loss: the net profit is not known
        (2021, 100.0, -300.0, None),
        (2019, -100.0, 100.0, -0.2),  # false gain: the loss of the year is
        (2020, -100.0, 100.0, -0.2),
        (2019, -100.0, 0.0, -0.2),
        (2019, 100.0, 0.0, None),
        (2023, 100.0, -300.0, -0.6),  # other years: taxes above the profit
    ],
)
async def test_signed_ratio_when_the_two_profits_disagree(anio, ejercicio, neta, signed):
    _insert(anio, 20, **_profits(ejercicio, neta), roe=abs(neta) / 500)

    data, _ = await _company(20, anio=anio)
    year = data["years"][0]
    assert year.get("roe_con_signo") == signed
    assert "roe" in year["valores_dudosos"]
    if neta == 0:
        assert year["utilidad_neta"] is None
        assert "utilidad_neta" in year["valores_desconocidos"]
    else:
        assert year["utilidad_neta"] == neta


async def test_losses_stored_as_zero_or_with_the_wrong_sign_are_flagged_before_2019():
    _insert(2016, 20, utilidad_ejercicio=-95.0, utilidad_an_imp=0.0, utilidad_neta=0.0)
    _insert(2017, 20, **_profits(42.0, -27.0))
    # A company without activity keeps its zeros.
    _insert(2016, 21, utilidad_ejercicio=0.0, utilidad_an_imp=0.0, utilidad_neta=0.0)
    _insert(2016, 22, **_profits(5.0, 4.0))

    data, text = await _company(20, desde=2016, hasta=2017)
    by_year = {y["anio"]: y for y in data["years"]}
    assert by_year[2016]["utilidad_neta"] is None
    assert by_year[2016]["valores_desconocidos"] == ["utilidad_an_imp", "utilidad_neta"]
    assert set(by_year[2017]["valores_dudosos"]) == {"utilidad_neta"}
    assert "En 2017 el signo de utilidad_neta no es fiable" in text
    assert "la mayoría de las compañías para" not in text
    data, _ = await _company(21, anio=2016)
    assert data["years"][0]["utilidad_neta"] == 0.0

    data, _ = await _list(anio=2016, order_by="utilidad_neta", descending=True)
    assert [c["expediente"] for c in data["companias"]] == [22, 21, 20]
    _, text, _ = await _call(agrupar="anio", order_by="utilidad_neta")
    assert "En 2016, 2017 la fuente guarda como 0 la mayoría de las pérdidas" in text


async def test_the_filler_ratios_of_2018_have_no_value():
    _insert(2018, 20, **_profits(80.0, 60.0), roe=1.0, rot_ventas=1.0, end_activo=0.5)

    data, text = await _company(20, anio=2018)
    year = data["years"][0]
    assert (year["roe"], year["rot_ventas"], year["end_activo"]) == (None, None, 0.5)
    assert year["valores_desconocidos"] == ["roe", "rot_ventas"]
    assert "Sin dato (la fuente trae un relleno): roe, rot_ventas" in text
    with pytest.raises(ToolError, match="no sirve en 2018"):
        await _list(anio=2018, order_by="roe")
    _, text, by_year = await _call(agrupar="anio", order_by="rot_ventas")
    assert by_year[2018]["mediana"] is None
    assert "valor fijo de relleno" in text


async def test_no_median_of_the_signed_ratio_where_a_third_of_the_gains_is_missing():
    _insert(2021, 20, **_profits(80.0, 60.0), roe=0.12)
    _insert(2019, 20, **_profits(80.0, 60.0), roe=0.12)

    _, text, by_year = await _call(agrupar="anio", order_by="roe")
    assert (by_year[2021]["mediana"], by_year[2019]["mediana"]) == (None, 0.12)
    assert "Mediana omitida en 2020 y 2021" in text


async def test_columns_that_change_in_2022_carry_a_note():
    _insert(2023, 20, **_profits(80.0, 60.0), impac_gasto_a_v=0.84, deuda_total_c_plazo=0.0)

    data, text = await _company(20, anio=2023)
    assert "impac_gasto_a_v" in text and "cambian de escala o de contenido en 2022" in text
    # Every 2023 filing here has 0 short-term debt: the column was not loaded.
    assert data["years"][0]["deuda_total_c_plazo"] is None
    _, text = await _list(anio=2023, order_by="impac_gasto_a_v")
    assert text.count("cambian de escala o de contenido en 2022") == 1
    _, text, _ = await _call(agrupar="anio", order_by="impac_gasto_a_v")
    assert "cambian de escala o de contenido en 2022" in text
