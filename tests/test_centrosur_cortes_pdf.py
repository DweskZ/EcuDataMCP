import pytest
from fpdf import FPDF
from mcp.server.mcpserver import MCPServer

from helpers.sources import centrosur_cortes_client, centrosur_cortes_pdf
from helpers.sources.centrosur_cortes_pdf import parse_pdf
from helpers.sources.eeq_cortes_pdf import parse_horario
from tools.cortes import register_cortes_tools

# Synthetic PDFs reproducing the borders, positions and font sizes of the real
# Centrosur files (Oct-Dec 2023 tables, Apr 2024 infographic).
_URL = "https://www.centrosur.gob.ec/wp-content/uploads/2024/04/Cortes_22_ABRIL_2024v2.pdf"
_X4 = [51, 170, 240, 478, 780]  # PROVINCIA, CANTÓN, ZONA, SECTORES
_X3 = [40, 118, 320, 1040]  # CANTÓN, ZONA, SECTORES


class _Doc:
    def __init__(self, w: float = 842, h: float = 1191):
        self.h = h
        self.pdf = FPDF(unit="pt", format=(w, h))
        self.pdf.set_auto_page_break(False)
        self.pdf.set_margin(0)
        self.pdf.add_page()

    def text(self, x: float, y: float, size: float, text: str) -> None:
        self.pdf.set_font("Helvetica", size=size)
        self.pdf.text(x, self.h - y, text)  # fpdf measures y from the top

    def cell(self, x0: float, x1: float, top: float, height: float, lines: list[str]) -> None:
        self.pdf.rect(x0, self.h - top, x1 - x0, height)
        for i, line in enumerate(lines):
            self.text(x0 + 3, top - 10 - 9 * i, 7, line)

    def row(self, xs: list[float], top: float, height: float, cells: list[list[str]]) -> None:
        for x0, x1, lines in zip(xs, xs[1:], cells):
            self.cell(x0, x1, top, height, lines)

    def bytes(self) -> bytes:
        return bytes(self.pdf.output())


def _tabla_2023(rows: int = 0) -> _Doc:
    doc = _Doc()
    doc.text(109, 1084, 35.5, "Programación")
    doc.text(54, 935, 21.6, "Viernes, 27 de octubre de 2023")
    doc.text(54, 907, 21.6, "De 15:00 - 18:00")
    doc.row(_X4, 890, 15, [["PROVINCIA"], ["CANTÓN"], ["ZONA DE CORTE"], ["SECTORES"]])
    # Province and canton are merged over the two rows.
    doc.cell(51, 170, 875, 50, ["AZUAY"])
    doc.cell(170, 240, 875, 50, ["GUALACEO"])
    doc.row(_X4[2:], 875, 25, [["GUALACEO CENTRO"], ["AYALOMA, VIA QUIMZH,", "BULLCAY"]])
    doc.row(_X4[2:], 850, 25, [["MERCADO 25 DE JUNIO"], ["CALLE COLON"]])
    # CAÑAR is a province and a canton; the canton cell wraps.
    doc.row(_X4, 825, 25, [["CAÑAR"], ["LA", "TRONCAL"], ["PIEDRERO"], ["MANUEL J CALLE"]])
    for i in range(rows):
        doc.row(_X4, 800 - 25 * i, 25, [["AZUAY"], ["CUENCA"], [f"ZONA {i}"], [f"SECTOR {i}"]])
    return doc


def _infografia_2024() -> _Doc:
    doc = _Doc(1080, 1191)
    doc.text(793, 1160, 27, "Lunes 22 de abril del 2024")
    doc.text(804, 1100, 45, "08:00 a 12:00")
    doc.row(_X3, 1060, 15, [["CANTÓN"], ["ZONA DE CORTE"], ["SECTORES"]])
    # The zone wraps over more lines than the sectors, whose cell stays short:
    # the old spacing-based parser cut and merged rows like these.
    doc.row(
        _X3, 1045, 40, [["CUENCA"], ["EL VECINO /", "BARRIAL BLANCO /", "UPS"], ["AV DEL TORIL"]]
    )
    doc.row(_X3, 1005, 20, [["CUENCA"], ["CHIQUINTAD"], ["CHIQUINTAD, CORPANCHE"]])
    doc.text(804, 930, 45, "16:00 a 18:00")
    doc.text(804, 905, 12, "Lunes 22 de abril")
    doc.row(_X3, 880, 15, [["CANTÓN"], ["ZONA DE CORTE"], ["SECTORES"]])
    doc.row(_X3, 865, 30, [["SUCUA Y", "LOGROÑO"], ["HUAMBI / SHIMPIS"], ["BARRIO SUR"]])
    doc.row(_X3, 835, 30, [["GUALACE", "O"], ["BULLCAY"], ["PATUL"]])
    return doc


async def _tool(monkeypatch, raw: bytes, query: str = ""):
    centrosur_cortes_client._horarios_cache.clear()

    async def fake_download(_url, max_bytes):
        return raw, False

    monkeypatch.setattr(centrosur_cortes_client, "download_bytes", fake_download)
    server = MCPServer("test")
    register_cortes_tools(server)
    args = {"distribuidora": "centrosur", "archivo": _URL, "query": query}
    got = await server.call_tool("get_cortes_horarios", args)
    centrosur_cortes_client._horarios_cache.clear()
    return got.content[0].text, got.structured_content


def test_parse_horario_accepts_unicode_hyphen():
    # Centrosur's 2023 PDFs use U+2010 between the two times.
    assert parse_horario("08:00 ‐ 12:00") == ["08:00-12:00"]


def test_table_2023_reads_merged_and_wrapped_cells_from_the_borders():
    result = parse_pdf(_tabla_2023().bytes())

    assert (result["formato"], result["nota"], result["poco_confiable"]) == ("tabla", None, None)
    assert [(f["provincia"], f["canton"], f["zona"], f["sectores"]) for f in result["filas"]] == [
        ("Azuay", "Gualaceo", "GUALACEO CENTRO", "AYALOMA, VIA QUIMZH, BULLCAY"),
        ("Azuay", "Gualaceo", "MERCADO 25 DE JUNIO", "CALLE COLON"),
        ("Cañar", "La Troncal", "PIEDRERO", "MANUEL J CALLE"),
    ]
    assert all(f["horario"] == ["15:00-18:00"] for f in result["filas"])
    assert result["filas"][0]["fecha_texto"] == "Viernes, 27 de octubre de 2023"


def test_infographic_2024_keeps_rows_sections_and_their_dates():
    result = parse_pdf(_infografia_2024().bytes())

    assert result["poco_confiable"] is None
    assert [(f["horario"], f["canton"], f["zona"], f["sectores"]) for f in result["filas"]] == [
        (["08:00-12:00"], "Cuenca", "EL VECINO / BARRIAL BLANCO / UPS", "AV DEL TORIL"),
        (["08:00-12:00"], "Cuenca", "CHIQUINTAD", "CHIQUINTAD, CORPANCHE"),
        (["16:00-18:00"], "Sucua, Logroño", "HUAMBI / SHIMPIS", "BARRIO SUR"),
        (["16:00-18:00"], "Gualaceo", "BULLCAY", "PATUL"),
    ]
    fechas = [f["fecha_texto"] for f in result["filas"]]
    assert fechas[0] == "Lunes 22 de abril del 2024"
    # 17 April prints each section's own dates next to its hours.
    assert fechas[2] == "Lunes 22 de abril (Lunes 22 de abril del 2024)"


def test_clipping_path_is_not_a_table_line():
    doc = _tabla_2023()
    # 14 December: a box that only clips a logo crosses the whole table.
    doc.pdf._out("300 200 350 900 re W n")
    assert parse_pdf(doc.bytes())["filas"] == parse_pdf(_tabla_2023().bytes())["filas"]


async def test_text_over_a_border_gets_a_note_and_a_document_warning(monkeypatch):
    # 18-19 April: "LA TRONCAL / COCHANCAY / PIEDRERO" is taller than its row
    # and its last line falls between two boxes.
    doc = _tabla_2023(rows=22)
    doc.row(_X4, 248, 14, [["CAÑAR"], ["LA TRONCAL"], ["LA TRONCAL /"], ["MANUEL J"]])
    doc.row(_X4, 232.6, 20, [["CAÑAR"], ["CAÑAR"], ["ZHUCAY"], ["RUIDOSO"]])
    doc.text(300, 231, 7, "COCHANCAY")
    text, data = await _tool(monkeypatch, doc.bytes())

    assert data["aviso"].startswith("Lectura poco confiable de este PDF (1 de ")
    assert "incluso en filas sin nota" in data["aviso"] and _URL in data["aviso"]
    assert text.startswith(f"AVISO: {data['aviso']}")
    con_nota = [f["zona"] for f in data["filas"] if f["nota"]]
    assert con_nota == ["LA TRONCAL /", "ZHUCAY"]
    assert data["total"] == 27

    # The warning is about the file: a filtered or empty search keeps it.
    text, data = await _tool(monkeypatch, doc.bytes(), query="cochancay")
    assert data["total"] == 2 and text.startswith("AVISO: ")
    text, data = await _tool(monkeypatch, doc.bytes(), query="inexistente")
    assert data["filas"] == [] and text.startswith("AVISO: ") and "Sin resultados." in text


async def test_share_of_noted_rows_raises_the_warning(monkeypatch):
    doc = _tabla_2023(rows=15)
    doc.row(_X4, 425, 25, [["AZUAY"], [], ["BAÑOS"], ["NARANCAY"]])
    doc.row(_X4, 400, 25, [["AZUAY"], ["CUENCAX"], ["TURI"], ["GAPAL"]])
    text, data = await _tool(monkeypatch, doc.bytes())

    assert "(2 de 20 filas con nota)" in data["aviso"]
    malas = [f for f in data["filas"] if f["nota"]]
    assert [f["canton"] for f in malas] == [None, None]
    assert "el PDF dice «CUENCAX»" in malas[1]["nota"]
    assert "Nota: Cantón no reconocido; el PDF dice «CUENCAX»." in text


@pytest.mark.parametrize("caso", ["sin_bordes", "celdas_juntas"])
async def test_unreliable_file_returns_the_link_and_the_reason_not_rows(monkeypatch, caso):
    if caso == "sin_bordes":
        doc = _Doc()
        doc.text(54, 907, 21.6, "De 15:00 - 18:00")
        for i in range(5):
            doc.text(101, 860 - 20 * i, 6.6, "AZUAY CUENCA GAPAL AV. 24 DE MAYO")
    else:
        # 27 October: one drawing operation writes the text of several cells,
        # so every word reports the first cell's position.
        doc = _tabla_2023()
        for i in range(6):
            junto = "AZUAY CUENCA ZONA DE BAÑOS Y NARANCAY"
            doc.row(_X4, 800 - 25 * i, 25, [[junto], [], [], []])
    text, data = await _tool(monkeypatch, doc.bytes())

    assert (data["formato"], data["filas"], data["total_en_archivo"]) == ("ilegible", [], 0)
    assert data["nota"].startswith("No se devuelven filas: ")
    assert "no significa que no hubo cortes" in text
    assert _URL in text and data["url"] == _URL
    assert "Sin resultados." not in text
    assert "GAPAL" not in text


async def test_clean_file_has_no_warning(monkeypatch):
    text, data = await _tool(monkeypatch, _infografia_2024().bytes(), query="chiquintad")

    assert data["aviso"] is None and "AVISO" not in text
    assert (data["total"], data["total_en_archivo"]) == (1, 4)
    assert "08:00-12:00 · Azuay / Cuenca / CHIQUINTAD" in text


def test_missing_word_positions_are_reported(monkeypatch):
    monkeypatch.setattr(centrosur_cortes_pdf, "_with_words", lambda chunks, _chars: chunks)

    result = parse_pdf(_tabla_2023().bytes())

    assert "la página 1 no da la posición de cada palabra" in result["poco_confiable"]


def test_ligature_does_not_lose_the_word_positions():
    # "definidos" in 17 April's footer: the text has a ligature, the drawing
    # operands a code that is not a letter.
    chunks = [(10.0, 5.0, 7.0, "de\ufb01nidos CENACE", ())]
    chars = [(c, 10.0, 5.0) for c in "denidos"] + [(c, 60.0, 5.0) for c in "CENACE"]

    words = centrosur_cortes_pdf._with_words(chunks, chars)[0][4]

    assert words == ((10.0, 5.0, "de\ufb01nidos"), (60.0, 5.0, "CENACE"))


def test_image_only_pdf_is_reported_not_parsed():
    result = parse_pdf(_Doc().bytes())

    assert result["formato"] == "imagen"
    assert result["filas"] == []
    assert "OCR" in result["nota"]


async def test_get_centrosur_cortes_horarios_rejects_foreign_url():
    with pytest.raises(ValueError, match="centrosur"):
        await centrosur_cortes_client.get_centrosur_cortes_horarios("https://example.com/x.pdf")


def test_page_without_time_or_date_continues_the_previous_one():
    doc = _tabla_2023()
    doc.pdf.add_page()
    doc.row(_X4, 1100, 25, [["AZUAY"], ["CUENCA"], ["GAPAL"], ["UDA"]])

    fila = parse_pdf(doc.bytes())["filas"][-1]

    assert (fila["pagina"], fila["zona"], fila["horario"]) == (2, "GAPAL", ["15:00-18:00"])
    assert fila["fecha_texto"] == "Viernes, 27 de octubre de 2023"


def test_pdf_over_page_cap_is_rejected(monkeypatch):
    monkeypatch.setattr(centrosur_cortes_pdf, "_MAX_PAGES", 1)
    doc = _tabla_2023()
    doc.pdf.add_page()

    with pytest.raises(ValueError, match="máximo procesable"):
        parse_pdf(doc.bytes())


def test_unreadable_pdf_is_a_value_error():
    with pytest.raises(ValueError, match="no se pudo leer"):
        parse_pdf(b"%PDF-1.4 garbage")
