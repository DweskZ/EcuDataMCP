from __future__ import annotations

import hashlib
import io
import zipfile

import openpyxl
import pytest
import xlrd

from helpers.cache import TtlCache
from helpers.sources import bce_iem_client

_INDEX_HTML = """
<a href="m2091062026.html">No. 2091 Mayo 2026</a>
<a href="m2092062026.html">No. 2092 Junio 2026</a>
"""

_ARCHIVE_HTML = """
<a href="/documentos/PublicacionesNotas/Catalogo/IEMensual/Indices/m1727011996.htm">
  <strong>No. 1727 Enero 1996</strong>
</a>
<a href="/documentos/PublicacionesNotas/Catalogo/IEMensual/Indices/m2093072026.html">
  <strong>No. 2093 Julio 2026</strong>
</a>
"""

_BULLETIN_HTML = """
<h2>3. ESTADÍSTICAS DEL SECTOR EXTERNO</h2>
<p>3.1.1 <a href="Catalogo/IEMensual/m2091/IEM-431-e.xlsx">Producto Interno Bruto (PIB): Enfoque del Gasto</a></p>
<p>3.1.2 <a href="Catalogo/IEMensual/m2091/IEM-432-e.xlsx">Exportaciones FOB por Producto Principal</a></p>
<a href="Catalogo/IEMensual/m2091/IEM2091.zip">ZIP completo</a>
"""


_PARSED_BULLETINS = bce_iem_client._parse_bulletins(_INDEX_HTML)
_NEW_BULLETIN_URL = _PARSED_BULLETINS[0]["url"]
_OLD_BULLETIN_URL = _PARSED_BULLETINS[1]["url"]
_PARSED_TABLES = bce_iem_client._parse_tables(_BULLETIN_HTML, _PARSED_BULLETINS[0])
_PIB_TABLE_URL = _PARSED_TABLES[0]["url"]


@pytest.fixture(autouse=True)
def _reset_cache():
    bce_iem_client._catalog_cache = TtlCache(ttl_seconds=60)
    bce_iem_client._bulletins_cache = TtlCache(ttl_seconds=60)
    bce_iem_client._bulletin_tables_cache = TtlCache(ttl_seconds=60, max_entries=512)
    bce_iem_client._bulletin_fetch_locks = {}
    bce_iem_client._zip_bytes_cache = TtlCache(ttl_seconds=60, max_entries=16)
    yield


def _zip_bytes(members: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return out.getvalue()


class _FakeXlrdCell:
    def __init__(self, ctype: int, value) -> None:
        self.ctype = ctype
        self.value = value


class _FakeXlrdSheet:
    """rows: list of [(ctype, value), ...] -- one tuple per cell."""

    def __init__(self, name: str, rows: list[list[tuple[int, object]]]) -> None:
        self.name = name
        self.nrows = len(rows)
        self.ncols = max((len(row) for row in rows), default=0)
        self._rows = rows

    def cell(self, row_index: int, col_index: int) -> _FakeXlrdCell:
        row = self._rows[row_index]
        if col_index < len(row):
            ctype, value = row[col_index]
        else:
            ctype, value = (xlrd.XL_CELL_EMPTY, "")
        return _FakeXlrdCell(ctype, value)


class _FakeXlrdBook:
    def __init__(self, sheets: list[_FakeXlrdSheet], datemode: int = 0) -> None:
        self.datemode = datemode
        self._sheets = sheets

    def sheet_by_index(self, index: int) -> _FakeXlrdSheet:
        return self._sheets[index]

    def sheets(self) -> list[_FakeXlrdSheet]:
        return self._sheets


def _xlsx() -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Cuadro"
    sheet.append(["Producto Interno Bruto", None, None])
    sheet.append([])
    sheet.append(["Período", 2024, 2025])
    sheet.append(["Variable", "(prev)", "(prev)"])
    sheet.append(["Millones USD", None, None])
    sheet.append(["PIB", 123.4, 130.2])
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def _long_xlsx() -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Nombre de la tabla"])
    sheet.append([])
    sheet.append(["Año", "Indicador", "Valor"])
    sheet.append([2024, "PIB", 100])
    sheet.append([2025, "PIB", 110])
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def _monthly_xlsx() -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Indicador mensual", None, None])
    sheet.append(["Mes", "Ene 2025", "Febrero 2025"])
    sheet.append(["Variable", "valor", "valor"])
    sheet.append(["PIB", 101, 102])
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def _wide_xlsx_with_gap() -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Período", 2024, 2025])
    sheet.append(["Variable", "(prev)", "(prev)"])
    sheet.append(["Millones USD", None, None])
    sheet.append(["PIB", 123.4, 130.2])
    sheet.append(["PIB Nuevo", 50.0, None])
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_parse_bulletins_picks_newest_and_resolves_urls():
    bulletins = bce_iem_client._parse_bulletins(_INDEX_HTML)

    assert [item["numero"] for item in bulletins] == [2092, 2091]
    assert bulletins[0]["url"].endswith("m2092062026.html")


def test_parse_tables_keeps_real_link_not_guessed_bulletin_directory():
    bulletin = bce_iem_client._parse_bulletins(_INDEX_HTML)[0]
    tables = bce_iem_client._parse_tables(_BULLETIN_HTML, bulletin)

    assert [table["table_id"] for table in tables] == ["iem-431-e", "iem-432-e"]
    assert tables[0]["url"].endswith("IEMensual/m2091/IEM-431-e.xlsx")
    assert tables[0]["boletin_numero"] == 2092


def test_merge_bulletins_prefers_latest_publication_for_duplicate_number():
    index = [{"numero": 2092, "url": "index-version"}]
    latest = [{"numero": 2092, "url": "latest-version"}, {"numero": 2093, "url": "new"}]

    merged = bce_iem_client._merge_bulletins(latest, index)

    assert [item["numero"] for item in merged] == [2093, 2092]
    assert merged[1]["url"] == "latest-version"


def test_parse_complete_files_catalogs_pdf_and_zip():
    bulletin = _PARSED_BULLETINS[0]

    files = bce_iem_client._parse_complete_files(
        '<a href="IEM2092.pdf">PDF completo</a>'
        '<a href="IEM2092.zip">ZIP completo</a>'
        '<a href="IEM-431-e.xlsx">Tabla</a>',
        bulletin,
    )

    assert [(item["tipo"], item["nombre"]) for item in files] == [
        ("pdf", "IEM2092.pdf"),
        ("zip", "IEM2092.zip"),
    ]


@pytest.mark.asyncio
async def test_fetch_bulletins_reconciles_latest_publications(httpx_mock):
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_INDEX_HTML)
    httpx_mock.add_response(
        url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL,
        html='<a href="m2093072026.html">No. 2093 Julio 2026</a>',
    )
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html=_ARCHIVE_HTML)

    bulletins = await bce_iem_client._fetch_bulletins()

    assert bulletins[0]["numero"] == 2093
    assert len(bulletins) == 4


@pytest.mark.asyncio
async def test_fetch_bulletins_adds_official_historical_archive(httpx_mock):
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_INDEX_HTML)
    httpx_mock.add_response(url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL, html="")
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html=_ARCHIVE_HTML)

    bulletins = await bce_iem_client._fetch_bulletins()

    assert [item["numero"] for item in bulletins] == [2093, 2092, 2091, 1727]
    assert bulletins[-1]["anio"] == 1996


@pytest.mark.asyncio
async def test_search_tables_can_persist_the_complete_catalog(httpx_mock, tmp_path, monkeypatch):
    monkeypatch.setenv("IEM_CATALOG_DIR", str(tmp_path))
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_INDEX_HTML)
    httpx_mock.add_response(url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL, html="")
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html="")
    httpx_mock.add_response(url=_NEW_BULLETIN_URL, html=_BULLETIN_HTML)

    result = await bce_iem_client.search_tables(guardar_catalogo=True)

    assert result["catalogo_guardado"]["archivo"].endswith(".json")
    assert (tmp_path / "latest.json").exists()


def test_merge_historical_tables_keeps_all_versions():
    bulletin_1 = {"numero": 2092, "mes": 6, "anio": 2026, "url": "new"}
    bulletin_2 = {"numero": 2091, "mes": 5, "anio": 2026, "url": "old"}
    tables = bce_iem_client._parse_tables(_BULLETIN_HTML, bulletin_1)
    tables += bce_iem_client._parse_tables(_BULLETIN_HTML, bulletin_2)

    merged = bce_iem_client._merge_historical_tables(tables)

    assert len(merged) == 2
    assert merged[0]["boletines_disponibles"] == 2
    assert [version["boletin_numero"] for version in merged[0]["versiones"]] == [
        2092,
        2091,
    ]


def test_extract_wide_series_returns_none_when_range_not_covered():
    workbook = openpyxl.load_workbook(io.BytesIO(_xlsx()), read_only=True, data_only=True)
    result = bce_iem_client._extract_wide_series(workbook.active, "1990", "1990", 20)
    workbook.close()

    assert result is None


def test_extract_wide_series_keeps_row_with_no_data_in_selected_range():
    workbook = openpyxl.load_workbook(
        io.BytesIO(_wide_xlsx_with_gap()), read_only=True, data_only=True
    )
    result = bce_iem_client._extract_wide_series(workbook.active, "2025", "2025", 20)
    workbook.close()

    assert result is not None
    names = [series["nombre"] for series in result["bloques"][0]["series"]]
    assert names == ["PIB", "PIB Nuevo"]


@pytest.mark.asyncio
async def test_fetch_historical_tables_caps_unbounded_fanout(monkeypatch):
    bulletins = [
        {"numero": n, "mes": 1, "anio": 2000 + n, "url": f"http://x/{n}"}
        for n in range(bce_iem_client._MAX_HISTORICAL_BULLETINS + 20)
    ]

    async def fake_fetch(bulletin: dict) -> list[dict]:
        return [{"table_id": f"t{bulletin['numero']}"}]

    monkeypatch.setattr(bce_iem_client, "_fetch_tables_for_bulletin", fake_fetch)

    _, selected, loaded, omitted = await bce_iem_client._fetch_historical_tables(bulletins, 0, 0)

    assert len(selected) == bce_iem_client._MAX_HISTORICAL_BULLETINS
    assert loaded == bce_iem_client._MAX_HISTORICAL_BULLETINS
    assert omitted == 20


@pytest.mark.asyncio
async def test_fetch_historical_tables_caps_a_range_and_says_so(monkeypatch):
    cap = bce_iem_client._MAX_RANGE_BULLETINS
    total = cap + 20
    bulletins = [
        {"numero": n, "mes": 1, "anio": 2000 + n, "url": f"http://x/{n}"} for n in range(total)
    ]

    async def fake_fetch(bulletin: dict) -> list[dict]:
        return [{"table_id": f"t{bulletin['numero']}"}]

    monkeypatch.setattr(bce_iem_client, "_fetch_tables_for_bulletin", fake_fetch)

    _, selected, loaded, omitted = await bce_iem_client._fetch_historical_tables(bulletins, 1, 0)
    assert (len(selected), loaded, omitted) == (cap, cap, 20)

    # Only the operator's audit script lifts the cap.
    _, selected, _, omitted = await bce_iem_client._fetch_historical_tables(
        bulletins, 1, 0, todos=True
    )
    assert (len(selected), omitted) == (total, 0)


def test_extract_long_table_filters_rows_by_year():
    workbook = openpyxl.load_workbook(io.BytesIO(_long_xlsx()), read_only=True, data_only=True)
    result = bce_iem_client._extract_long_table(workbook.active, "2025", "2025", 20)
    workbook.close()

    assert result == {
        "formato": "tabla_larga",
        "encabezado_hoja": ["Nombre de la tabla"],
        "unidad_tabla": None,
        "encabezados": ["Año", "Indicador", "Valor"],
        "filas": [["2025", "PIB", "110"]],
        "filas_totales": 1,
        "truncada": False,
    }


def test_extract_monthly_wide_series_accepts_spanish_month_labels():
    workbook = openpyxl.load_workbook(io.BytesIO(_monthly_xlsx()), read_only=True, data_only=True)
    result = bce_iem_client._extract_wide_series(workbook.active, "2025-02", "2025-02", 20)
    workbook.close()

    assert result is not None
    assert result["periodos"] == ["Febrero 2025"]
    assert result["bloques"][0]["series"] == [{"nombre": "PIB", "valores": {"Febrero 2025": 102}}]


def test_period_key_accepts_numeric_month_year_and_spanish_month():
    assert bce_iem_client._period_key("03/2025") == (2025, 3)
    assert bce_iem_client._period_key("Marzo 2025") == (2025, 3)
    assert bce_iem_client._period_key("II trimestre 2025") == (2025, 4)


def test_extract_matrix_series_preserves_descriptor_columns():
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Código", "Descripción", 2024, 2025])
    sheet.append(["A", "PIB", 100, 110])

    result = bce_iem_client._extract_matrix_series(sheet, "2025", "2025", 20)

    assert result["formato"] == "series_matriz"
    assert result["columnas_descriptivas"] == ["Código", "Descripción"]
    assert result["bloques"][0]["series"] == [{"nombre": "A | PIB", "valores": {"2025": 110}}]


@pytest.mark.asyncio
async def test_search_tables_indexes_latest_bulletin_and_filters(httpx_mock):
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_INDEX_HTML)
    httpx_mock.add_response(url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL, html="")
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html="")
    httpx_mock.add_response(url=_NEW_BULLETIN_URL, html=_BULLETIN_HTML)

    result = await bce_iem_client.search_tables("exportaciones")

    assert result["boletin"]["numero"] == 2092
    assert result["total"] == 1
    assert result["tablas"][0]["table_id"] == "iem-432-e"


@pytest.mark.asyncio
async def test_search_tables_historical_merges_versions(httpx_mock):
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_INDEX_HTML)
    httpx_mock.add_response(url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL, html="")
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html="")
    httpx_mock.add_response(url=_NEW_BULLETIN_URL, html=_BULLETIN_HTML)
    httpx_mock.add_response(url=_OLD_BULLETIN_URL, html=_BULLETIN_HTML)

    result = await bce_iem_client.search_tables("PIB", historico=True)

    assert result["historico"] is True
    assert result["boletines_consultados"] == 2
    assert result["boletines_sin_tablas"] == 0
    assert result["tablas"][0]["boletines_disponibles"] == 2


@pytest.mark.asyncio
async def test_get_table_returns_layout_preview(httpx_mock):
    xlsx = _xlsx()
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_INDEX_HTML)
    httpx_mock.add_response(url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL, html="")
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html="")
    httpx_mock.add_response(url=_NEW_BULLETIN_URL, html=_BULLETIN_HTML)
    httpx_mock.add_response(url=_PIB_TABLE_URL, content=xlsx)

    result = await bce_iem_client.get_table("iem-431-e", desde="2025", max_rows=3)

    assert result["tabla"]["titulo"].startswith("Producto Interno")
    assert result["formato"] == "series_ancho"
    assert result["periodos"] == ["2025"]
    assert result["bloques"][0]["unidad"] == "Millones USD"
    assert result["bloques"][0]["series"] == [{"nombre": "PIB", "valores": {"2025": 130.2}}]
    assert result["tabla"]["sha256"] == hashlib.sha256(xlsx).hexdigest()


# ---- pre-Oct-2016 bulk ZIP fallback (bulletins before No. 1976) -----------


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("IEM-315.xls", "iem-legado-iem-315"),
        ("IEM-315a.xls", "iem-legado-iem-315a"),
        ("5_SectorPetrolero.xls", "iem-legado-5-sectorpetrolero"),
        ("7_GraficosIDEAC.xls", "iem-legado-7-graficosideac"),
    ],
)
def test_legacy_table_id_normalizes_filename(filename, expected):
    assert bce_iem_client._legacy_table_id(filename) == expected


_LEGACY_ZIP_URL = "https://contenido.bce.fin.ec/documentos/PublicacionesNotas/Catalogo/IEMensual/m1975/IEM1975.zip"
_LEGACY_BULLETIN_HTML = f"""
<a href="{_LEGACY_ZIP_URL}">BAJAR PUBLICACIÓN COMPLETA</a>
"""


@pytest.mark.asyncio
async def test_fetch_tables_for_bulletin_falls_back_to_zip_when_no_individual_xlsx(
    httpx_mock,
):
    # No IEM-*-e.xlsx anchors on the page at all -- only the bulk ZIP link,
    # matching every real bulletin before No. 1976 (see module docstring).
    bulletin = dict(_PARSED_BULLETINS[0])
    httpx_mock.add_response(url=bulletin["url"], html=_LEGACY_BULLETIN_HTML)
    zip_url = _LEGACY_ZIP_URL
    httpx_mock.add_response(
        url=zip_url,
        content=_zip_bytes({"IEM-315.xls": b"fake", "5_SectorPetrolero.xls": b"fake"}),
    )

    tables = await bce_iem_client._fetch_tables_for_bulletin(bulletin)

    by_id = {t["table_id"]: t for t in tables}
    assert set(by_id) == {"iem-legado-iem-315", "iem-legado-5-sectorpetrolero"}
    assert by_id["iem-legado-iem-315"]["zip_member"] == "IEM-315.xls"
    assert by_id["iem-legado-iem-315"]["formato_origen"] == "xls_legado_zip"
    assert by_id["iem-legado-iem-315"]["url"] == zip_url


@pytest.mark.asyncio
async def test_fetch_tables_for_bulletin_still_raises_without_zip_or_tables(httpx_mock):
    # A bulletin page with neither individual XLSX links nor a ZIP -- the
    # 4 genuinely dead/incomplete bulletins found in 1996 look like this.
    bulletin = dict(_PARSED_BULLETINS[0])
    httpx_mock.add_response(url=bulletin["url"], html="<p>nada aquí</p>")

    with pytest.raises(ValueError, match="no expuso tablas XLSX individuales"):
        await bce_iem_client._fetch_tables_for_bulletin(bulletin)


@pytest.mark.asyncio
async def test_get_table_reads_legacy_xls_from_zip_member(httpx_mock, monkeypatch):
    bulletin = dict(_PARSED_BULLETINS[0])
    bulletin["numero"] = 1975
    # get_table(boletin_numero=...) resolves via _fetch_bulletins() first --
    # bulletin discovery itself is covered elsewhere, so seed the cache
    # directly instead of also mocking the index/latest/archive pages.
    bce_iem_client._bulletins_cache.set("bulletins", [bulletin])
    httpx_mock.add_response(url=bulletin["url"], html=_LEGACY_BULLETIN_HTML)
    zip_url = _LEGACY_ZIP_URL
    member_bytes = b"not a real xls -- xlrd.open_workbook is mocked below"
    httpx_mock.add_response(url=zip_url, content=_zip_bytes({"IEM-315.xls": member_bytes}))

    fake_sheet = _FakeXlrdSheet(
        "Cuadro",
        [
            [
                (xlrd.XL_CELL_TEXT, "Período"),
                (xlrd.XL_CELL_NUMBER, 2024.0),
                (xlrd.XL_CELL_NUMBER, 2025.0),
            ],
            [
                (xlrd.XL_CELL_TEXT, "Millones USD"),
                (xlrd.XL_CELL_EMPTY, ""),
                (xlrd.XL_CELL_EMPTY, ""),
            ],
            [
                (xlrd.XL_CELL_TEXT, "PIB"),
                (xlrd.XL_CELL_NUMBER, 123.4),
                (xlrd.XL_CELL_NUMBER, 130.2),
            ],
        ],
    )
    fake_book = _FakeXlrdBook([fake_sheet])
    seen_bytes = []

    def fake_open_workbook(file_contents: bytes) -> _FakeXlrdBook:
        seen_bytes.append(file_contents)
        return fake_book

    monkeypatch.setattr(xlrd, "open_workbook", fake_open_workbook)

    result = await bce_iem_client.get_table("iem-legado-iem-315", desde="2025", boletin_numero=1975)

    assert seen_bytes == [member_bytes]
    assert result["tabla"]["formato_origen"] == "xls_legado_zip"
    assert result["tabla"]["sha256"] == hashlib.sha256(member_bytes).hexdigest()
    assert result["formato"] == "series_ancho"
    assert result["bloques"][0]["unidad"] == "Millones USD"
    assert result["bloques"][0]["series"] == [{"nombre": "PIB", "valores": {"2025": 130.2}}]


@pytest.mark.asyncio
async def test_get_table_reads_xlsx_mislabeled_as_legacy_xls_from_zip_member(
    httpx_mock, monkeypatch
):
    # Confirmed live in bulletin No. 1975: some ZIP members keep a legacy
    # ".xls" filename but the bytes are actually a modern XLSX (OOXML zip
    # container) -- xlrd.open_workbook used to blow up on these outright.
    bulletin = dict(_PARSED_BULLETINS[0])
    bulletin["numero"] = 1975
    bce_iem_client._bulletins_cache.set("bulletins", [bulletin])
    httpx_mock.add_response(url=bulletin["url"], html=_LEGACY_BULLETIN_HTML)
    zip_url = _LEGACY_ZIP_URL
    member_bytes = _xlsx()
    httpx_mock.add_response(url=zip_url, content=_zip_bytes({"IEM-316b.xls": member_bytes}))

    def fail_open_workbook(file_contents: bytes):
        raise AssertionError("xlrd should not be invoked for a PK-prefixed member")

    monkeypatch.setattr(xlrd, "open_workbook", fail_open_workbook)

    result = await bce_iem_client.get_table(
        "iem-legado-iem-316b", desde="2025", boletin_numero=1975
    )

    assert result["tabla"]["sha256"] == hashlib.sha256(member_bytes).hexdigest()
    assert result["formato"] == "series_ancho"
    assert result["bloques"][0]["series"] == [{"nombre": "PIB", "valores": {"2025": 130.2}}]


@pytest.mark.asyncio
async def test_download_zip_cached_only_fetches_once(httpx_mock):
    zip_url = _LEGACY_ZIP_URL
    httpx_mock.add_response(url=zip_url, content=_zip_bytes({"IEM-315.xls": b"fake"}))

    first = await bce_iem_client._download_zip_cached(zip_url)
    second = await bce_iem_client._download_zip_cached(zip_url)

    assert first == second
    assert len(httpx_mock.get_requests()) == 1


# ---- pre-Aug-2006 frameset HTML fallback (bulletins before No. 1854) ------

# Real shape confirmed live on bulletin No. 1800/1780: uppercase, unquoted
# <A HREF = ...>, no closing </TR>/</TH>/</TD>, real ROWSPAN/COLSPAN.
_FRAMESET_BULLETIN_HTML = """
<HTML>
<A HREF = /documentos/PublicacionesNotas/Catalogo/IEMensual/m1800/m1800_77.htm TARGET="_top"><IMG SRC = x.gif> <B>1.1 Principales Indicadores</B></A><BR>
<A HREF = /documentos/PublicacionesNotas/Catalogo/IEMensual/m1800/m1800_78.htm TARGET="_top"><IMG SRC = x.gif> <B>1.2 Otra Seccion</B></A><BR>
</HTML>
"""

_FRAMESET_SECTION_HTML = """
<HTML>
<HEAD><TITLE> Boletin</TITLE></HEAD>
<BODY>
<H3><CENTER>1.1 PRINCIPALES INDICADORES MONETARIOS</CENTER></H3>
<P>
<TABLE BORDER=2>
<TR>
<TH ROWSPAN=2 colspan=1><B>PERIODO</B></TH>
<TH COLSPAN=2><B>BANCO CENTRAL</B></TH>
</TR>
<TR>
<TH><B>Total</B></TH>
<TH><B>Otro</B></TH>
</TR>
<TR><TD>1999<TD>872.7<TD>577.9
</TABLE>
<HR>
FUENTE: BCE.
</BODY>
</HTML>
"""


def test_table_grid_parser_caps_prose_cell_length():
    # Some "sections" are methodology notes, not data -- one <TD colspan=N>
    # wrapping several paragraphs (confirmed live, bulletin No. 1820), not
    # a parser bug. Must not blow up an otherwise agent-sized response.
    long_html = f"<TABLE><TR><TD colspan=30>{'x' * 2000}</TABLE>"
    parser = bce_iem_client._TableGridParser()
    parser.feed(long_html)

    grid = bce_iem_client._expand_table_grid(parser.tables[0])
    assert len(grid) == 1
    for cell in grid[0]:
        assert len(cell) == bce_iem_client._MAX_FRAMESET_CELL_CHARS + 1  # +1 for "…"
        assert cell.endswith("…")


def test_table_grid_parser_resolves_rowspan_and_colspan():
    parser = bce_iem_client._TableGridParser()
    parser.feed(_FRAMESET_SECTION_HTML)

    assert len(parser.tables) == 1
    grid = bce_iem_client._expand_table_grid(parser.tables[0])
    assert grid == [
        ["PERIODO", "BANCO CENTRAL", "BANCO CENTRAL"],
        ["PERIODO", "Total", "Otro"],
        ["1999", "872.7", "577.9"],
    ]


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        (
            "1.1 Principales Indicadores Monetarios",
            "iem-legado-frameset-1-1-principales-indicadores-monetarios",
        ),
        ("", "iem-legado-frameset-seccion-3"),
    ],
)
def test_legacy_frameset_table_id_normalizes_title(title, expected):
    assert bce_iem_client._legacy_frameset_table_id(title, fallback_index=3) == expected


@pytest.mark.asyncio
async def test_fetch_legacy_frameset_tables_discovers_sections(httpx_mock):
    bulletin = dict(_PARSED_BULLETINS[0])
    section1 = "https://contenido.bce.fin.ec/documentos/PublicacionesNotas/Catalogo/IEMensual/m1800/m1800_77.htm"
    section2 = "https://contenido.bce.fin.ec/documentos/PublicacionesNotas/Catalogo/IEMensual/m1800/m1800_78.htm"
    httpx_mock.add_response(url=section1, content=_FRAMESET_SECTION_HTML.encode("cp1252"))
    httpx_mock.add_response(
        url=section2, content="<H3>1.2 Otra Seccion</H3><TABLE><TR><TD>x</TABLE>".encode("cp1252")
    )

    tables = await bce_iem_client._fetch_legacy_frameset_tables(bulletin, _FRAMESET_BULLETIN_HTML)

    assert [t["table_id"] for t in tables] == [
        "iem-legado-frameset-1-1-principales-indicadores-monetarios",
        "iem-legado-frameset-1-2-otra-seccion",
    ]
    assert tables[0]["formato_origen"] == "html_frameset"
    assert tables[0]["url"] == section1


@pytest.mark.asyncio
async def test_fetch_tables_for_bulletin_falls_back_to_frameset_when_no_zip(httpx_mock):
    bulletin = dict(_PARSED_BULLETINS[0])
    httpx_mock.add_response(url=bulletin["url"], html=_FRAMESET_BULLETIN_HTML)
    section1 = "https://contenido.bce.fin.ec/documentos/PublicacionesNotas/Catalogo/IEMensual/m1800/m1800_77.htm"
    section2 = "https://contenido.bce.fin.ec/documentos/PublicacionesNotas/Catalogo/IEMensual/m1800/m1800_78.htm"
    httpx_mock.add_response(url=section1, content=_FRAMESET_SECTION_HTML.encode("cp1252"))
    httpx_mock.add_response(
        url=section2, content="<H3>1.2 Otra Seccion</H3><TABLE><TR><TD>x</TABLE>".encode("cp1252")
    )

    tables = await bce_iem_client._fetch_tables_for_bulletin(bulletin)

    assert len(tables) == 2
    assert tables[0]["formato_origen"] == "html_frameset"


@pytest.mark.asyncio
async def test_get_table_returns_grid_preview_for_frameset_table(httpx_mock):
    bulletin = dict(_PARSED_BULLETINS[0])
    bulletin["numero"] = 1800
    bce_iem_client._bulletins_cache.set("bulletins", [bulletin])
    httpx_mock.add_response(url=bulletin["url"], html=_FRAMESET_BULLETIN_HTML)
    section1 = "https://contenido.bce.fin.ec/documentos/PublicacionesNotas/Catalogo/IEMensual/m1800/m1800_77.htm"
    section2 = "https://contenido.bce.fin.ec/documentos/PublicacionesNotas/Catalogo/IEMensual/m1800/m1800_78.htm"
    section_bytes = _FRAMESET_SECTION_HTML.encode("cp1252")
    httpx_mock.add_response(url=section1, content=section_bytes)
    httpx_mock.add_response(
        url=section2, content="<H3>1.2 Otra Seccion</H3><TABLE><TR><TD>x</TABLE>".encode("cp1252")
    )
    # get_table re-downloads the section page to read it -- register the
    # response a second time.
    httpx_mock.add_response(url=section1, content=section_bytes)

    result = await bce_iem_client.get_table(
        "iem-legado-frameset-1-1-principales-indicadores-monetarios",
        boletin_numero=1800,
    )

    assert result["formato"] == "vista"
    assert result["tabla"]["formato_origen"] == "html_frameset"
    assert result["hojas"][0]["vista"] == [
        ["PERIODO", "BANCO CENTRAL", "BANCO CENTRAL"],
        ["PERIODO", "Total", "Otro"],
        ["1999", "872.7", "577.9"],
    ]
    assert result["tabla"]["sha256"] == hashlib.sha256(section_bytes).hexdigest()


@pytest.mark.asyncio
async def test_hash_catalog_tables_downloads_shared_url_only_once(httpx_mock):
    # Every member of a legacy bulk ZIP shares one URL (see
    # _fetch_legacy_zip_tables) -- hashing must not re-download it per member.
    zip_url = "https://contenido.bce.fin.ec/Catalogo/IEMensual/m1900/IEM1900.zip"
    zip_bytes = b"fake-zip-bytes"
    httpx_mock.add_response(url=zip_url, content=zip_bytes)
    tables = [
        {"table_id": "iem-legado-a", "url": zip_url},
        {"table_id": "iem-legado-b", "url": zip_url},
        {"table_id": "iem-legado-c", "url": zip_url},
    ]

    result = await bce_iem_client.hash_catalog_tables(tables)

    requests = httpx_mock.get_requests(url=zip_url)
    assert len(requests) == 1
    assert result["total_archivos"] == 3
    assert result["urls_unicas"] == 1
    assert result["archivos_consultados"] == 3
    assert result["archivos_exitosos"] == 3
    assert result["archivos_con_error"] == 0
    expected_hash = hashlib.sha256(zip_bytes).hexdigest()
    assert all(r["sha256"] == expected_hash for r in result["resultados"])
    assert all(r["bytes"] == len(zip_bytes) for r in result["resultados"])


@pytest.mark.asyncio
async def test_hash_catalog_tables_reports_errors_without_failing_others(httpx_mock):
    good_url = "https://contenido.bce.fin.ec/Catalogo/IEMensual/m2091/IEM-431-e.xlsx"
    bad_url = "https://contenido.bce.fin.ec/Catalogo/IEMensual/m2091/IEM-999-e.xlsx"
    httpx_mock.add_response(url=good_url, content=b"good-bytes")
    httpx_mock.add_response(url=bad_url, status_code=404, content=b"not found")
    tables = [
        {"table_id": "iem-431-e", "url": good_url},
        {"table_id": "iem-999-e", "url": bad_url},
    ]

    result = await bce_iem_client.hash_catalog_tables(tables)

    assert result["archivos_exitosos"] == 1
    assert result["archivos_con_error"] == 1
    by_id = {r["table_id"]: r for r in result["resultados"]}
    assert by_id["iem-431-e"]["ok"] is True
    assert by_id["iem-999-e"]["ok"] is False
    assert "error" in by_id["iem-999-e"]


@pytest.mark.asyncio
async def test_hash_catalog_tables_caps_by_unique_url_not_table_count(httpx_mock):
    urls = [
        f"https://contenido.bce.fin.ec/Catalogo/IEMensual/m2091/IEM-{i}-e.xlsx" for i in range(3)
    ]
    # Two table entries per URL (6 entries, 3 unique URLs) -- capping at 2
    # unique URLs should omit the third URL's *two* entries, not just one, and
    # never even request it (no mock registered for it -- an unexpected
    # request would fail the test with "no matching mock", not just an
    # unused-mock warning at teardown).
    for url in urls[:2]:
        httpx_mock.add_response(url=url, content=b"x")
    tables = [{"table_id": f"t{i}", "url": url} for i, url in enumerate(urls) for _ in range(2)]

    result = await bce_iem_client.hash_catalog_tables(tables, max_files=2)

    assert result["total_archivos"] == 6
    assert result["urls_unicas"] == 3
    assert result["archivos_consultados"] == 4
    assert result["archivos_omitidos_por_limite"] == 1


def _wide_xlsx_without_period_token() -> bytes:
    # Real header has no period/ano/fecha/mes token; the first data row is
    # "Banano" (contains "ano") with values that look like bare years.
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Producto", 2024, 2025])
    sheet.append(["Banano", 1500, 2300])
    sheet.append(["Cacao", 800, 900])
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def _wide_xlsx_with_float_year_like_values() -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Producto", 2024, 2025])
    sheet.append(["Banano", 1950.5, 2024.0])
    sheet.append(["Cacao", 800.0, 900.0])
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_period_key_rejects_years_outside_statistical_range():
    assert bce_iem_client._period_key(1500) is None
    assert bce_iem_client._period_key("2300") is None
    assert bce_iem_client._period_key(1900) == (1900, 0)
    assert bce_iem_client._period_key("2024") == (2024, 0)
    assert bce_iem_client._period_key(bce_iem_client._max_year()) is not None
    assert bce_iem_client._period_key(bce_iem_client._max_year() + 1) is None


def test_extract_wide_series_does_not_pick_banano_data_row_as_header():
    workbook = openpyxl.load_workbook(
        io.BytesIO(_wide_xlsx_without_period_token()), read_only=True, data_only=True
    )
    result = bce_iem_client._extract_wide_series(workbook.active, "", "", 20)
    workbook.close()

    # No real period header exists, so the wide-series reader declines and
    # the caller falls back to the layout-preserving preview instead of
    # keying Cacao by Banano's values.
    assert result is None


def test_selected_columns_ignores_float_cells_even_in_year_range():
    workbook = openpyxl.load_workbook(
        io.BytesIO(_wide_xlsx_with_float_year_like_values()), read_only=True, data_only=True
    )
    result = bce_iem_client._extract_wide_series(workbook.active, "", "", 20)
    workbook.close()

    assert result is None
    assert bce_iem_client._selected_columns(("Banano", 1950.5, 2024.0), "", "") == []
    assert bce_iem_client._selected_columns(("Período", 2024, 2025), "", "") == [
        (1, "2024"),
        (2, "2025"),
    ]


def test_read_zip_member_capped_rejects_oversized_member(monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("IEM-1.xls", b"\0" * 4096)
    monkeypatch.setattr(bce_iem_client, "_MAX_ZIP_MEMBER_BYTES", 1024)

    with pytest.raises(ValueError, match="bomba de descompresión"):
        bce_iem_client._read_zip_member_capped(buf.getvalue(), "IEM-1.xls")


def test_read_zip_member_capped_reads_normal_and_reports_missing():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("IEM-1.xls", b"hola")

    assert bce_iem_client._read_zip_member_capped(buf.getvalue(), "IEM-1.xls") == b"hola"
    with pytest.raises(ValueError, match="ya no está en el ZIP"):
        bce_iem_client._read_zip_member_capped(buf.getvalue(), "otro.xls")


def test_check_xlsx_container_size_rejects_expanding_xlsx(monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/sharedStrings.xml", b"a" * 4096)
    monkeypatch.setattr(bce_iem_client, "_MAX_CONTAINER_UNCOMPRESSED_BYTES", 1024)

    with pytest.raises(ValueError, match="bomba de descompresión"):
        bce_iem_client._check_xlsx_container_size(buf.getvalue())


# --- multi-row headers, year forward-fill, footnotes (real IEM layouts) -----


def _sheet(rows: list[list]) -> object:
    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    for row in rows:
        worksheet.append(row)
    stream = io.BytesIO()
    workbook.save(stream)
    loaded = openpyxl.load_workbook(io.BytesIO(stream.getvalue()), read_only=True, data_only=True)
    return loaded.active


_FOOTNOTE = "(1) Nota larga sobre la metodología que menciona 2022 y 2024.\nFuente: BCE."


def _icc_rows() -> list[list]:
    """Trimmed IEM-451-e: merged group header, sub-header, year on Jan only."""
    return [
        [None] * 11,
        ["4.5.1 ÍNDICE DE CONFIANZA DEL CONSUMIDOR: NACIONAL, URBANO Y RURAL (1)"],
        ["Índice"],
        [],
        ["Período (5)(6)\\Variable", None, "TOTAL NACIONAL", None, None, "URBANO", None, None],
        [
            None,
            None,
            "Situación Presente (3)",
            "Situación Futura (4)",
            "Confianza del Consumidor ",
            "Situación Presente (3)",
            "Situación Futura (4)",
            "Confianza del Consumidor ",
        ],
        [2024, "Enero", 35.1, 38.2, 36.5, 35.4, 38.1, 36.3],
        [None, "Febrero ", 37.1, 39.6, 37.9, 36.9, 39.8, 37.9],
        [None, "Marzo", 36.7, 37.9, 37.1, 36.6, 38.2, 37.1],
        [2025, "Enero", 36.0, 38.0, 36.9, 35.0, 37.5, 36.0],
        [None, "Febrero", 36.5, 38.1, 37.0, 35.5, 37.5, 36.1],
        [],
        [_FOOTNOTE],
    ]


def test_extract_long_table_flattens_multirow_headers_and_fills_years():
    result = bce_iem_client._extract_long_table(_sheet(_icc_rows()), "", "", 50)

    assert result["formato"] == "tabla_larga"
    assert result["niveles_encabezado"] == 2
    assert result["encabezados"] == [
        "Período",
        "TOTAL NACIONAL — Situación Presente",
        "TOTAL NACIONAL — Situación Futura",
        "TOTAL NACIONAL — Confianza del Consumidor",
        "URBANO — Situación Presente",
        "URBANO — Situación Futura",
        "URBANO — Confianza del Consumidor",
    ]
    assert [row[0] for row in result["filas"]] == [
        "2024-01",
        "2024-02",
        "2024-03",
        "2025-01",
        "2025-02",
    ]
    # Footnote row excluded, values untouched.
    assert result["filas_totales"] == 5
    assert result["filas"][0][3] == "36.5"


def test_extract_long_table_filters_forward_filled_months_by_period():
    sheet = _sheet(_icc_rows())
    result = bce_iem_client._extract_long_table(sheet, "2024-03", "2025-01", 50)
    assert [row[0] for row in result["filas"]] == ["2024-03", "2025-01"]

    sheet = _sheet(_icc_rows())
    result = bce_iem_client._extract_long_table(sheet, "2025", "", 50)
    assert [row[0] for row in result["filas"]] == ["2025-01", "2025-02"]


def test_extract_long_table_truncates_after_filtering():
    result = bce_iem_client._extract_long_table(_sheet(_icc_rows()), "2024-02", "", 2)

    assert [row[0] for row in result["filas"]] == ["2024-02", "2024-03"]
    assert result["filas_totales"] == 4
    assert result["truncada"] is True


def test_extract_long_table_keeps_annual_rows_blocks_and_unit_banners():
    rows = [
        ["Período \\ Variable", None, "TOTAL EXPORTACIONES", "PRIMARIOS", None],
        [None, None, None, "Petróleo Crudo ", "Banano y plátano "],
        ["Millones de USD"],
        ["2023", None, 31.1, 7.8, 3.7],
        ["2024", None, 34.4, 8.6, 3.8],
        ["Porcentaje del PIB (5)"],
        ["2023", None, 1.5, 0.4, 0.2],
        ["2024", "Enero", 2.6, 0.7, 0.3],
        [None, "Febrero", 2.7, 0.6, 0.3],
        ["Fuente: BCE. 2024"],
    ]
    result = bce_iem_client._extract_long_table(_sheet(rows), "", "", 50)

    assert result["encabezados"] == [
        "Período",
        "Bloque",
        "TOTAL EXPORTACIONES",
        "PRIMARIOS — Petróleo Crudo",
        "PRIMARIOS — Banano y plátano",
    ]
    assert [(r[0], r[1]) for r in result["filas"]] == [
        ("2023", "Millones de USD"),
        ("2024", "Millones de USD"),
        ("2023", "Porcentaje del PIB (5)"),
        ("2024-01", "Porcentaje del PIB (5)"),
        ("2024-02", "Porcentaje del PIB (5)"),
    ]


def test_extract_long_table_carries_year_from_combined_month_label():
    rows = [
        ["Período \\ Variable", "EXPORTACIONES FOB", None],
        [None, "Total", "Petroleras"],
        ["2025", 37.1, 7.7],
        ["2026 Enero", 3.1, 0.6],
        ["Febrero", 3.2, 0.7],
        ["Marzo", 3.3, 0.8],
        ["(1) Nota"],
    ]
    result = bce_iem_client._extract_long_table(_sheet(rows), "2026-02", "", 50)

    assert result["encabezados"][1:] == [
        "EXPORTACIONES FOB — Total",
        "EXPORTACIONES FOB — Petroleras",
    ]
    assert [row[0] for row in result["filas"]] == ["2026 Febrero", "2026 Marzo"]


def test_extract_long_table_carries_year_over_quarter_ranges():
    rows = [
        ["Período\\Variable", None, "TOTAL NACIONAL", None],
        ["Período", None, "Situación Presente", "Situación Futura"],
        ["2022", "Enero - Marzo ", 27.1, 34.5],
        [None, "Abril - Junio", 34.9, 38.1],
        ["2023", "Enero - Marzo", 35.5, 36.6],
    ]
    result = bce_iem_client._extract_long_table(_sheet(rows), "2022-04", "2022-12", 50)

    assert result["encabezados"][1:] == [
        "TOTAL NACIONAL — Situación Presente",
        "TOTAL NACIONAL — Situación Futura",
    ]
    assert [row[0] for row in result["filas"]] == ["2022 Abril - Junio"]


def test_extract_long_table_standard_layout_still_ignores_footnotes():
    rows = [
        ["Año", "Indicador", "Valor"],
        [2024, "PIB", 100],
        [2025, "PIB", 110],
        ["Fuente: BCE 2025"],
    ]
    result = bce_iem_client._extract_long_table(_sheet(rows), "", "", 20)

    assert result == {
        "formato": "tabla_larga",
        "encabezado_hoja": [],
        "unidad_tabla": None,
        "encabezados": ["Año", "Indicador", "Valor"],
        "filas": [["2024", "PIB", "100"], ["2025", "PIB", "110"]],
        "filas_totales": 2,
        "truncada": False,
    }


# -- no bulletin cache after a failed source ----------------------------


_SINGLE_BULLETIN_INDEX_HTML = '<a href="m2092062026.html">No. 2092 Junio 2026</a>'


@pytest.fixture
def _iem_caches():
    bce_iem_client._bulletins_cache = TtlCache(ttl_seconds=60)
    bce_iem_client._last_bulletin_failures = []
    yield


async def test_fetch_bulletins_does_not_cache_when_a_source_failed(httpx_mock, _iem_caches):
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_SINGLE_BULLETIN_INDEX_HTML)
    httpx_mock.add_response(url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL, status_code=503)
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html="")

    bulletins = await bce_iem_client._fetch_bulletins()

    assert [b["numero"] for b in bulletins] == [2092]
    assert bce_iem_client._bulletins_cache.get("bulletins") is None
    assert bce_iem_client._bulletin_diagnostics(bulletins)["fuentes_fallidas"] == [
        "ultimas_publicaciones"
    ]


async def test_fetch_bulletins_caches_when_all_sources_answered(httpx_mock, _iem_caches):
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_SINGLE_BULLETIN_INDEX_HTML)
    httpx_mock.add_response(url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL, html="")
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html="")

    bulletins = await bce_iem_client._fetch_bulletins()

    assert bce_iem_client._bulletins_cache.get("bulletins") == bulletins
    assert bce_iem_client._bulletin_diagnostics(bulletins)["fuentes_fallidas"] == []


async def test_catalog_built_from_partial_bulletin_list_is_not_cached(monkeypatch, _iem_caches):
    """Regression: a catalog built while a source was down stayed on the
    previous bulletin for 24 h after the source came back."""
    monkeypatch.setattr(bce_iem_client, "_catalog_cache", TtlCache(ttl_seconds=60))
    old, new = ({"numero": n, "url": f"https://x/{n}", "titulo": str(n)} for n in (2096, 2097))
    lists = [[old], [new, old]]

    async def fake_bulletins():
        # As the real one: only a list reconciled from every source is cached.
        bulletins = lists.pop(0)
        if bulletins[0] is new:
            bce_iem_client._bulletins_cache.set("bulletins", bulletins)
        return bulletins

    async def fake_tables(bulletin):
        return [{"table_id": "iem-1", "titulo": "T", "url": "https://x/t.xlsx", "formato": "xlsx"}]

    monkeypatch.setattr(bce_iem_client, "_fetch_bulletins", fake_bulletins)
    monkeypatch.setattr(bce_iem_client, "_fetch_tables_for_bulletin", fake_tables)

    first = await bce_iem_client._fetch_catalog()
    second = await bce_iem_client._fetch_catalog()

    assert [first["boletin"]["numero"], second["boletin"]["numero"]] == [2096, 2097]
    assert bce_iem_client._catalog_cache.get("catalog") is not None


async def test_stale_bulletin_list_is_reported_as_failed_source(
    httpx_mock, monkeypatch, _iem_caches
):
    monkeypatch.setattr(
        bce_iem_client._bulletins_cache, "serve_stale", lambda key, exc: [{"numero": 2096}]
    )
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, status_code=503, is_reusable=True)

    bulletins = await bce_iem_client._fetch_bulletins()

    assert bce_iem_client._bulletin_diagnostics(bulletins)["fuentes_fallidas"] == ["indice_iem"]


# -- year over months, unit lines and banners (shapes from bulletin 2097) --


def _year_over_months_rows() -> list[list]:
    return [
        ["3.1.4 EXPORTACIONES POR GRUPO DE PRODUCTOS"],
        ["Millones de USD"],
        [],
        ["Período \\ Variable", "2025", None, None, "2026", None],
        [None, "Nov.", "Dic", None, "Ene.", "Feb. "],
        ["Total general", 3172.1, 3328.1, None, 3400.5, 3500.5],
        ["Petroleras", 700.1, 710.1, None, 720.1, 730.1],
    ]


def _without_blank_column(rows: list[list]) -> list[list]:
    return [row[:3] + row[4:] if len(row) > 3 else row for row in rows]


def test_wide_series_reads_months_under_a_merged_year():
    rows = _without_blank_column(_year_over_months_rows())

    result = bce_iem_client._extract_wide_series(_sheet(rows), "", "", 20)
    assert result["periodos"] == ["2025-11", "2025-12", "2026-01", "2026-02"]
    assert result["unidad_tabla"] == "Millones de USD"
    assert list(result["bloques"][0]["series"][0]["valores"].values()) == [
        3172.1,
        3328.1,
        3400.5,
        3500.5,
    ]

    one = bce_iem_client._extract_wide_series(_sheet(rows), "2025-12", "2025-12", 20)
    assert one["bloques"][0]["series"][0]["valores"] == {"2025-12": 3328.1}


def test_wide_series_reads_months_when_the_year_cell_is_repeated():
    rows = _without_blank_column(_year_over_months_rows())
    rows[3] = ["Período", "2025", "2025", "2026", "2026"]

    result = bce_iem_client._extract_wide_series(_sheet(rows), "", "", 20)
    assert result["periodos"] == ["2025-11", "2025-12", "2026-01", "2026-02"]


def test_wide_series_does_not_guess_the_period_of_an_unlabeled_column():
    rows = _without_blank_column(_year_over_months_rows())
    rows[4][2] = None  # data under 2025, no month

    assert bce_iem_client._extract_wide_series(_sheet(rows), "", "", 20) is None


def test_long_table_block_ends_at_the_blank_row():
    rows = [
        ["2.4 SITUACION FINANCIERA"],
        ["Millones de USD; Porcentaje del PIB"],
        [],
        ["Período (4) \\ Variable", None, "RESULTADO GLOBAL", "Ingresos"],
        ["2025", None, -3299.6, 21491.8],
        [],
        ["Porcentaje del PIB (5)"],
        ["2025", None, -2.5, 16.5],
        [],
        ["2025", "Enero", 961.9, 2009.4],
        [None, "Febrero", -763.5, 1288.6],
    ]
    result = bce_iem_client._extract_long_table(_sheet(rows), "", "", 50)

    assert result["unidad_tabla"] == "Millones de USD; Porcentaje del PIB"
    assert [(r[0], r[1]) for r in result["filas"]] == [
        ("2025", ""),
        ("2025", "Porcentaje del PIB (5)"),
        ("2025-01", ""),
        ("2025-02", ""),
    ]


def test_long_table_banner_with_a_base_year_and_repeated_header():
    chained = "Millones de USD encadenados de volumen con año de referencia 2018, 2018=100"
    rows = [
        ["Período (1) \\ Variable", "PIB", "Importaciones"],
        [],
        ["Millones de USD"],
        [],
        ["2026", 136017.1, 42598.5],
        [],
        [chained],
        [],
        ["2026", 120388.9, 32384.3],
        [],
        ["Otros indicadores macroeconómicos"],
        [],
        ["Período (1) \\ Variable", "PIB per cápita (USD)", "Población"],
        [],
        ["2026", 7455.5, 18243.8],
    ]
    result = bce_iem_client._extract_long_table(_sheet(rows), "", "", 50)

    assert [r[1] for r in result["filas"]] == [
        "Millones de USD",
        chained,
        (
            "Otros indicadores macroeconómicos — otras columnas: "
            "PIB = PIB per cápita (USD); Importaciones = Población"
        ),
    ]


def _matrix_rows() -> list[list]:
    return [
        ["3.2.1 BALANZA DE PAGOS"],
        ["Datos anuales y trimestrales"],
        ["Millones de USD"],
        ["Transacciones / Período", "Años", None],
        [None, "2024", "2025"],
        [],
        [" Componentes normalizados"],
        [],
        ["Cuenta corriente", 1.0, 2.0],
        ["Inversión de cartera", None, 3.0],
        ["Derivados financieros", None, None],
        ["Otra inversión", 4.0, 5.0],
        [],
        ["Códigos Informativos"],
        ["Gasto Petrolero", 6.0, 7.0],
    ]


@pytest.mark.parametrize("hasta", ["", "2024"])
def test_matrix_empty_series_is_not_taken_for_a_unit(hasta):
    result = bce_iem_client._extract_matrix_series(_sheet(_matrix_rows()), "", hasta, 50)

    assert result["unidad_tabla"] == "Millones de USD"
    assert [(b["unidad"], [s["nombre"] for s in b["series"]]) for b in result["bloques"]] == [
        (
            "Componentes normalizados",
            ["Cuenta corriente", "Inversión de cartera", "Derivados financieros", "Otra inversión"],
        ),
        ("Códigos Informativos", ["Gasto Petrolero"]),
    ]
    assert set(result["bloques"][0]["series"][2]["valores"].values()) == {None}


def test_expand_table_grid_keeps_rowspan_right_of_the_last_cell():
    grid = bce_iem_client._expand_table_grid(
        [
            [("Período", 2, 1), ("Export.", 1, 2), ("TOTAL", 2, 1)],
            [("Petróleo", 1, 1), ("Banano", 1, 1)],
            [("2005", 1, 1), ("10", 1, 1), ("20", 1, 1), ("30", 1, 1)],
        ]
    )
    assert grid[1] == ["Período", "Petróleo", "Banano", "TOTAL"]
    assert grid[2] == ["2005", "10", "20", "30"]


async def test_iem_table_text_states_unit_and_partial_bulletin_list(monkeypatch):
    from mcp.server.mcpserver import MCPServer

    from tools import get_bce_iem_table as tool_module

    table = bce_iem_client._extract_wide_series(
        _sheet(_without_blank_column(_year_over_months_rows())), "", "", 20
    )

    async def fake(*args, **kwargs):
        return {
            "source": "BCE",
            "tabla": {
                "url": "https://x/t.xlsx",
                "sha256": "0",
                "titulo": "T",
                "table_id": "iem-314-e",
            },
            "boletin": {"numero": 2097, "titulo": "2097"},
            "hoja": "H",
            "rango_solicitado": {"desde": None, "hasta": None},
            "aviso_boletin": bce_iem_client.AVISO_BOLETIN_PARCIAL,
            **table,
        }

    monkeypatch.setattr(bce_iem_client, "get_table", fake)
    mcp = MCPServer("test")
    tool_module.register_get_bce_iem_table_tool(mcp)
    result = await mcp._tool_manager.get_tool("get_bce_iem_table").fn("iem-314-e")
    text = result.content[0].text

    assert "Unidad (según la hoja): Millones de USD" in text
    assert "puede existir un boletín más reciente" in text
    assert "2025-12" in text


def _wide_blocks(rows: list[list]) -> list[tuple[str, list[str]]]:
    result = bce_iem_client._extract_wide_series(_sheet(rows), "", "", 50)
    return [(b["unidad"], [s["nombre"] for s in b["series"]]) for b in result["bloques"]]


def test_unit_banner_directly_below_a_data_row_opens_its_own_block():
    rows = [
        ["Período", 2022, 2023, 2024],
        ["Millones de USD", None, None, None],
        ["PIB", 1, 2, 3],
        ["Porcentaje del PIB", None, None, None],
        ["Deuda", 50, 51, 52],
        # Names a component of GDP, not a unit: an empty series.
        ["Variación de existencias", None, None, None],
        ["Consumo", 60, 61, 62],
    ]
    assert _wide_blocks(rows) == [
        ("Millones de USD", ["PIB"]),
        ("Porcentaje del PIB", ["Deuda", "Variación de existencias", "Consumo"]),
    ]


@pytest.mark.parametrize("mark", ["(1)", "(p)", "(2)(3)", "*"])
def test_unheaded_column_of_footnote_marks_keeps_the_structured_output(mark):
    rows = [["Período", 2022, 2023, 2024], ["PIB", 1, 2, 3, None], ["Deuda", 50, 51, 52, mark]]
    result = bce_iem_client._extract_wide_series(_sheet(rows), "", "", 50)

    assert result["periodos"] == ["2022", "2023", "2024"]
    assert result["bloques"][0]["series"][1]["valores"] == {"2022": 50, "2023": 51, "2024": 52}

    # A figure there still has no known period.
    rows[2][4] = 53
    assert bce_iem_client._extract_wide_series(_sheet(rows), "", "", 50) is None


def test_long_table_empty_row_still_sets_the_year_of_the_months_below():
    rows = [
        ["Período", None, "Exportaciones", "Importaciones"],
        [2024, "Noviembre", 10, 1],
        [None, "Diciembre", 11, 2],
        [2025, "Enero", None, None],
        [None, "Febrero", 12, 3],
    ]
    result = bce_iem_client._extract_long_table(_sheet(rows), "", "", 50)
    assert [r[0] for r in result["filas"]] == ["2024-11", "2024-12", "2025-02"]

    only_2025 = bce_iem_client._extract_long_table(_sheet(rows), "2025", "2025", 50)
    assert only_2025["filas"] == [["2025-02", "12", "3"]]


def test_long_table_empty_combined_month_rows_set_the_year_and_are_not_banners():
    rows = [
        ["Período", "Exportaciones", "Importaciones"],
        ["2024 Diciembre", 11, 2],
        ["2025 Enero", None, None],
        ["Febrero", None, None],
        ["Marzo", 13, 3],
    ]
    result = bce_iem_client._extract_long_table(_sheet(rows), "", "", 50)
    assert result["filas"] == [["2024 Diciembre", "11", "2"], ["2025 Marzo", "13", "3"]]


def _bloques(rows: list[list]) -> list[tuple[str, str]]:
    result = bce_iem_client._extract_long_table(_sheet(rows), "", "", 50)
    return [(r[0], r[1]) for r in result["filas"]]


def test_long_table_block_goes_on_after_a_spacer_row():
    rows = [
        ["Período", "PIB", "Consumo"],
        [2022, 100, 50],
        ["Porcentaje del PIB", None, None],
        [2021, 5.0, 1.0],
        [None, None, None],
        [2022, 6.0, 1.1],
    ]
    assert _bloques(rows) == [
        ("2022", ""),
        ("2021", "Porcentaje del PIB"),
        ("2022", "Porcentaje del PIB"),
    ]


def test_long_table_marks_the_block_unconfirmed_when_periods_start_over():
    rows = [
        ["Período", None, "PIB", "Consumo"],
        ["Porcentaje del PIB"],
        ["2024", None, 5.0, 1.0],
        [],
        ["2024", "Enero", 6.0, 1.1],
        [None, "Febrero", 6.1, 1.2],
    ]
    unconfirmed = "Sin confirmar: filas tras una línea en blanco, después de «Porcentaje del PIB»"
    assert _bloques(rows) == [
        ("2024", "Porcentaje del PIB"),
        ("2024-01", unconfirmed),
        ("2024-02", unconfirmed),
    ]


def test_long_table_caption_that_is_not_a_unit_ends_with_its_rows():
    rows = [
        ["Período", None, "Índice", "Variación"],
        ["A diciembre"],
        ["2024", None, 97.6, 0.5],
        [],
        ["2024", "Enero", 97.0, 1.3],
        [None, "Febrero", 97.1, 1.4],
    ]
    assert _bloques(rows) == [("2024", "A diciembre"), ("2024-01", ""), ("2024-02", "")]


def test_long_table_partial_year_row_does_not_continue_an_annual_block():
    rows = [
        ["Periodo", "Total", "Bonos del Estado"],
        [2008, 3645.4, 3559.4],
        [],
        ["Relación con el PIB"],
        [2007, 7.1, 6.7],
        [2008, 6.9, 6.8],
        [],
        ["2009 Enero-mayo", 3049.6, 2945.1],
        ["           Enero", 3617.4, 3530.9],
    ]
    assert [bloque for _, bloque in _bloques(rows)] == [
        "",
        "Relación con el PIB",
        "Relación con el PIB",
        "",
        "",
    ]


_LONG_HEADER = ["Período", None, "Exportaciones", "Importaciones"]


def _two_year_rows(second_year: object) -> list[list]:
    return [
        _LONG_HEADER,
        ["2024", "Noviembre", 10, 1],
        [None, "Diciembre", 11, 1],
        [second_year, "Enero", 12, 1],
        [None, "Febrero", 13, 1],
        ["2026", "Enero", 14, 1],
    ]


@pytest.mark.parametrize("label", ["2025 (prev.)", "2025 (1)(2)", "2025*", "2025 (1, 2)", "2025¹"])
def test_long_table_reads_a_year_with_footnote_marks(label):
    rows = _two_year_rows(label)
    table = bce_iem_client._extract_long_table(_sheet(rows), "2025", "2025", 20)

    assert [row[-2:] for row in table["filas"]] == [["12", "1"], ["13", "1"]]
    assert all(row[0].startswith("2025") for row in table["filas"])
    assert "filas_sin_periodo" not in table


@pytest.mark.parametrize("label", ["20251", 20251, "2025 1/", "2025p"])
def test_long_table_unreadable_year_never_inherits_the_previous_one(label):
    table = bce_iem_client._extract_long_table(_sheet(_two_year_rows(label)), "", "", 20)

    assert [row[-2] for row in table["filas"]] == ["10", "11", "14"]
    assert table["filas_sin_periodo"] == 2
    assert "no se pudo leer" in table["aviso_periodos"]
    assert str(label) in table["aviso_periodos"]


def test_long_table_reads_quarters_labelled_with_roman_numerals():
    rows = [
        _LONG_HEADER,
        ["2024", "I", 1, 1],
        [None, "II", 2, 1],
        [None, "III", 3, 1],
        [None, "IV", 4, 1],
        ["2025", "I", 5, 1],
    ]
    table = bce_iem_client._extract_long_table(_sheet(rows), "2024-07", "2024-12", 20)

    assert [row[-2] for row in table["filas"]] == ["3", "4"]


def test_long_table_keeps_a_month_with_a_footnote_mark():
    rows = [
        _LONG_HEADER,
        ["2026", "Enero", 1, 1],
        [None, "Febrero (p)", 2, 1],
        [None, "Marzo (p)", 3, 1],
    ]
    table = bce_iem_client._extract_long_table(_sheet(rows), "", "", 20)

    assert [row[-2] for row in table["filas"]] == ["1", "2", "3"]
    assert table["filas"][2][0] == "2026 Marzo (p)"


def test_wide_series_with_a_marked_year_reads_its_months():
    rows = [
        ["Período", "2025", None, "2026 (prev.)", None],
        [None, "Nov.", "Dic.", "Ene.", "Feb."],
        ["Total", 1.5, 2.5, 3.5, 4.5],
    ]
    table = bce_iem_client._extract_wide_series(_sheet(rows), "2026-02", "2026-02", 20)

    assert len(table["periodos"]) == 1
    assert table["bloques"][0]["series"][0]["valores"] == {"2026-02": 4.5}


def test_wide_series_does_not_return_january_as_the_whole_year():
    # The last header is not a period, so the months row cannot be read: the
    # January column must not be served as "2026".
    rows = [
        ["Período", "2025", None, "2026", None, "Ene-Feb 2026"],
        [None, "Nov.", "Dic.", "Ene.", "Feb."],
        ["Total", 1.5, 2.5, 3.5, 4.5, 9.9],
    ]
    table = bce_iem_client._extract_wide_series(_sheet(rows), "2026", "2026", 20)

    assert table is None or "2026" not in table["periodos"]


def test_preview_states_how_many_columns_were_cut():
    sheet = bce_iem_client._inspect_worksheet_rows([list(range(1, 42)), [1, 2]], 20)
    assert sheet["truncada"] is True
    assert (sheet["columnas_mostradas"], sheet["columnas_totales"]) == (30, 41)

    whole = bce_iem_client._inspect_worksheet_rows([list(range(1, 31))], 20)
    assert whole["truncada"] is False
    assert "columnas_totales" not in whole


@pytest.mark.asyncio
async def test_failed_bulletins_are_not_counted_as_having_no_tables(httpx_mock):
    from mcp.server.mcpserver import MCPServer

    from tools.search_bce_iem import register_search_bce_iem_tool

    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_INDEX_HTML)
    httpx_mock.add_response(url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL, html="")
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html="")
    httpx_mock.add_response(url=_NEW_BULLETIN_URL, html=_BULLETIN_HTML)
    httpx_mock.add_exception(url=_OLD_BULLETIN_URL, exception=Exception("boom"), is_reusable=True)

    mcp = MCPServer("test")
    register_search_bce_iem_tool(mcp)
    result = await mcp._tool_manager.get_tool("search_bce_iem").fn(query="PIB", historico=True)

    data = result.structured_content
    assert data["boletines_sin_tablas"] == 0
    assert data["boletines_fallidos"] == [2091]
    assert "No se pudieron leer 1 boletines: No. 2091" in result.content[0].text


@pytest.mark.asyncio
async def test_preview_says_the_date_filter_was_not_applied(httpx_mock):
    workbook = openpyxl.Workbook()
    workbook.active.append(["Entidad", "Dirección"])
    workbook.active.append(["Banco", "Quito"])
    stream = io.BytesIO()
    workbook.save(stream)
    httpx_mock.add_response(url=bce_iem_client.IEM_INDEX_URL, html=_INDEX_HTML)
    httpx_mock.add_response(url=bce_iem_client.IEM_LATEST_PUBLICATIONS_URL, html="")
    httpx_mock.add_response(url=bce_iem_client.IEM_ARCHIVE_URL, html="")
    httpx_mock.add_response(url=_NEW_BULLETIN_URL, html=_BULLETIN_HTML)
    httpx_mock.add_response(url=_PIB_TABLE_URL, content=stream.getvalue())

    filtered = await bce_iem_client.get_table("iem-431-e", desde="2025", hasta="2025")

    assert filtered["formato"] == "vista"
    assert "No se aplicó desde/hasta" in filtered["aviso_periodos"]
