"""EEASA's 2024 crisis schedules: ruled-table parser, fixed list and tools."""

import pytest
from fpdf import FPDF
from mcp.server.mcpserver import MCPServer

from helpers.sources import cortes_programados_client, eeasa_cortes_client
from helpers.sources.eeasa_cortes_pdf import parse_pdf
from tools import cortes

# Synthetic pages with the positions measured on the real files (842 x 595 pt).
_H = 595
_LEFTS = [32, 113, 187, 267, 583, 667, 733, 810]
_HEADER = [
    "CANTÓN",
    "PARROQUIAS",
    "ALIMENTADOR",
    "SECTORES",
    "Viernes 22",
    "Sábado 23",
    "Domingo 24",
]


class _Page:
    def __init__(self, pdf: FPDF):
        self.pdf = pdf
        pdf.add_page()

    def text(self, x: float, y: float, size: float, text: str) -> None:
        self.pdf.set_font("Helvetica", size=size)
        self.pdf.text(x, _H - y, text)

    def header(self, top: float, names: list[str], lefts: list[float]) -> None:
        for name, x0, x1 in zip(names, lefts, lefts[1:]):
            self.pdf.rect(x0, _H - top, x1 - x0, 15)
            self.text(x0 + 4, top - 10, 9, name)

    def row(self, top: float, height: float, cells: list[list[str]], lefts: list[float]) -> None:
        for lines, x0, x1 in zip(cells, lefts, lefts[1:]):
            self.pdf.line(x0, _H - top, x1, _H - top)
            self.pdf.line(x0, _H - top + height, x1, _H - top + height)
            for i, line in enumerate(lines):
                self.text(x0 + 4, top - 12 - 10 * i, 9, line)


def _new() -> FPDF:
    pdf = FPDF(unit="pt", format=(842, _H))
    pdf.set_auto_page_break(False)
    return pdf


def _por_dias() -> bytes:
    pdf = _new()
    p = _Page(pdf)
    p.text(36, 556, 24, "Programación")
    p.text(622, 531, 18, "Del 22 al 24 de")
    p.text(622, 510, 18, "noviembre del 2024")
    p.header(435, _HEADER, _LEFTS)
    dos = ["06:00 - 10:00", "17:00 - 21:00"]
    p.row(
        420, 40, [["AMBA -", "TO"], ["IZAMBA"], ["PASO LATERAL"], ["YACUPAMBA, SAN", "MIGUEL."], dos, dos, ["1 2 :00 - 15:00"]], _LEFTS,
    )  # fmt: skip
    p.row(
        380, 40, [["AMBATO-", "CEVALLOS"], ["MONTALVO"], ["MONTALVO"], ["CANTÓN", "EL CARMEN"], [], ["00:00 - 24:00"], []], _LEFTS,
    )  # fmt: skip
    # The next page has no header; its section banner spans the table.
    p = _Page(pdf)
    p.pdf.rect(32, _H - 560, 778, 25)
    p.text(333, 543, 15, "SECTORES INDUSTRIALES")
    p.row(
        535, 20, [["AMBATO"], ["CUNCHIBAMBA"], ["FAIRIS"], ["INDUSTRIA FAIRIS"], [], [], []], _LEFTS
    )
    return bytes(pdf.output())


def _por_seccion(segunda: str) -> bytes:
    lefts = [36, 111, 199, 309, 806]
    pdf = _new()
    for hora, sector in (("07:00 a 08:30", "SHELL"), (segunda, "PALORA"), ("", "CONSUELO")):
        p = _Page(pdf)
        top = 560.0
        if hora:
            p.text(626, 541, 18, "Martes 30 de abril de 2024")
            p.text(650, 493, 29, hora)
            top = 470.0
        p.header(top, _HEADER[:4], lefts)
        p.row(top - 15, 30, [["MERA"], ["SHELL"], ["SHELL"], [sector]], lefts)
    return bytes(pdf.output())


def test_day_columns_are_grouped_by_equal_blocks():
    result = parse_pdf(_por_dias())
    primera, segunda, tercera, industrial = result["filas"]
    assert primera == {
        "pagina": 1,
        "sector_industrial": False,
        "fecha_texto": "Viernes 22, Sábado 23 (Del 22 al 24 de noviembre del 2024)",
        "horario": ["06:00-10:00", "17:00-21:00"],
        "canton": "AMBATO",
        "parroquia": "IZAMBA",
        "alimentador": "PASO LATERAL",
        "sectores": "YACUPAMBA, SAN MIGUEL.",
        "nota": None,
    }
    assert segunda["fecha_texto"].startswith("Domingo 24 (")
    assert segunda["horario"] == ["12:00-15:00"]
    # A hyphen between two cantons stays; a blank day is not a row.
    assert tercera["canton"] == "AMBATO- CEVALLOS"
    assert tercera["fecha_texto"].startswith("Sábado 23 (")
    assert industrial["pagina"] == 2
    assert industrial["sector_industrial"] is True
    assert industrial["horario"] == []
    assert "en blanco" in industrial["nota"]
    assert result["filas_sin_horario"] == 1
    assert result["nota"] is None


def test_section_time_carries_to_pages_without_one():
    filas = parse_pdf(_por_seccion("12:30  14:00"))["filas"]
    assert [(f["sectores"], f["horario"]) for f in filas] == [
        ("SHELL", ["07:00-08:30"]),
        ("PALORA", ["12:30-14:00"]),
        ("CONSUELO", ["12:30-14:00"]),
    ]
    assert {f["fecha_texto"] for f in filas} == {"Martes 30 de abril de 2024"}


def test_unreadable_section_time_does_not_inherit_the_previous_one():
    filas = parse_pdf(_por_seccion("12:30"))["filas"]
    assert [f["horario"] for f in filas] == [["07:00-08:30"], [], []]


def test_text_outside_the_table_is_reported():
    pdf = _new()
    p = _Page(pdf)
    p.header(435, _HEADER, _LEFTS)
    p.row(420, 40, [["AMBATO"], ["X"], ["X"], ["CENTRO"], ["06:00 - 10:00"], [], []], _LEFTS)
    p.text(270, 300, 9, "SECTOR FUERA DE LA TABLA")
    assert "Lectura parcial" in parse_pdf(bytes(pdf.output()))["nota"]


def test_pdf_without_a_table_is_an_error_not_an_empty_result():
    pdf = _new()
    _Page(pdf).text(36, 556, 24, "Aviso")
    with pytest.raises(ValueError, match="no significa que"):
        parse_pdf(bytes(pdf.output()))


@pytest.fixture
def tools(monkeypatch):
    eeasa_cortes_client._horarios_cache.clear()

    async def vigentes(distribuidora, query=""):
        return {
            "total": 1,
            "total_en_archivo": 1,
            "source": "EEASA",
            "url_fuente": "https://www.eeasa.com.ec/trabajos-programados/",
            "archivos": [
                {"archivo": "vigentes", "titulo": "Vigentes", "fecha": None, "url": "https://x"}
            ],
        }

    async def download(url, **_):
        return _por_dias(), False

    monkeypatch.setattr(cortes_programados_client, "search", vigentes)
    monkeypatch.setattr(eeasa_cortes_client, "download_bytes", download)
    mcp = MCPServer("test")
    cortes.register_cortes_tools(mcp)
    yield mcp
    eeasa_cortes_client._horarios_cache.clear()


async def test_search_lists_notices_then_crisis_files_and_states_the_gaps(tools):
    result = await tools.call_tool("search_cortes", {"distribuidora": "eeasa"})
    data, text = result.structured_content, result.content[0].text
    assert data["total"] == data["total_en_archivo"] == 22
    assert data["archivos"][0]["archivo"] == "vigentes"
    assert data["archivos"][1]["fecha"] == "2024-11-22"
    assert "22 resultado(s) de 22 archivos" in text
    assert "ni de diciembre de 2024" in text

    result = await tools.call_tool("search_cortes", {"distribuidora": "eeasa", "query": "napo"})
    napo = [a for a in result.structured_content["archivos"] if a["archivo"] != "vigentes"]
    assert len(napo) == 4


async def test_search_survives_the_notices_page_being_down(tools, monkeypatch):
    async def caida(distribuidora, query=""):
        raise ValueError("mantenimiento")

    monkeypatch.setattr(cortes_programados_client, "search", caida)
    result = await tools.call_tool("search_cortes", {"distribuidora": "eeasa"})
    assert result.structured_content["total"] == 21
    assert "No se pudo leer la página de avisos vigentes" in result.content[0].text


async def test_horarios_text_and_query_find_a_hyphenated_name(tools):
    archivo = "Desconexiones-del-22-al-24-de-noviembre-Tungurahua"
    args = {"distribuidora": "eeasa", "archivo": archivo, "query": "ambato"}
    result = await tools.call_tool("get_cortes_horarios", args)
    assert result.structured_content["total"] == 4
    text = result.content[0].text
    assert "06:00-10:00 / 17:00-21:00 · AMBATO / IZAMBA / PASO LATERAL" in text
    assert "[sector industrial]" in text

    # The full URL is accepted too.
    url = eeasa_cortes_client._ARCHIVOS[archivo]["url"]
    result = await eeasa_cortes_client.get_horarios(url, "fairis")
    assert (result["total"], result["total_en_archivo"]) == (1, 4)


async def test_unknown_file_is_a_clear_error(tools):
    with pytest.raises(ValueError, match="no está en la lista"):
        await eeasa_cortes_client.get_horarios("https://otro.example/x.pdf")


def test_fixed_list_has_no_duplicates():
    assert len(eeasa_cortes_client._ARCHIVOS) == len(eeasa_cortes_client._SEED_ARCHIVOS) == 21


async def test_place_query_explains_how_the_crisis_files_are_searched(tools):
    args = {"distribuidora": "eeasa", "query": "Ambato"}
    text = (await tools.call_tool("search_cortes", args)).content[0].text
    assert "solo por fecha y zona" in text
    assert "get_cortes_horarios" in text

    por_zona = await eeasa_cortes_client.search("tungurahua")
    assert por_zona["nota"] == eeasa_cortes_client.COBERTURA
