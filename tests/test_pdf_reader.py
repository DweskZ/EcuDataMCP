import io
import socket
import zipfile

import pytest

from helpers import csv_reader, pdf_reader
from helpers.csv_reader import MAX_DOWNLOAD_BYTES
from helpers.pdf_reader import (
    MAX_HITS,
    MAX_PAGES_PER_CALL,
    _extract_text,
    _parse_pages,
    extract_text_from_bytes,
    read_pdf,
)


def _make_pdf(pages_text: list[str]) -> bytes:
    """Build a real, multi-page PDF with genuine extractable text."""
    from fpdf import FPDF

    pdf = FPDF()
    for text in pages_text:
        pdf.add_page()
        pdf.set_font("Helvetica", size=14)
        pdf.cell(0, 10, text)
    return bytes(pdf.output())


def _fake_dns(monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)


# -- _parse_pages --------------------------------------------------------


def test_parse_pages_empty_spec_returns_whole_document():
    selected, capped = _parse_pages("", total_pages=5)
    assert selected == [0, 1, 2, 3, 4]
    assert capped is False


def test_parse_pages_single_page():
    selected, _capped = _parse_pages("3", total_pages=10)
    assert selected == [2]


def test_parse_pages_range():
    selected, _capped = _parse_pages("2-4", total_pages=10)
    assert selected == [1, 2, 3]


def test_parse_pages_comma_list_dedupes_and_sorts():
    selected, _capped = _parse_pages("5,1,3,1", total_pages=10)
    assert selected == [0, 2, 4]


def test_parse_pages_clamps_out_of_range_values():
    # Real portals return documents of varying length; a caller guessing at
    # a range shouldn't get an error just for asking past the last page.
    selected, _capped = _parse_pages("8-20", total_pages=10)
    assert selected == [7, 8, 9]


def test_parse_pages_rejects_malformed_spec():
    with pytest.raises(ValueError, match="Rango de páginas inválido"):
        _parse_pages("abc", total_pages=10)


def test_parse_pages_rejects_backwards_range():
    with pytest.raises(ValueError, match="Rango de páginas inválido"):
        _parse_pages("5-2", total_pages=10)


def test_parse_pages_caps_at_max_per_call():
    selected, capped = _parse_pages("", total_pages=50)
    assert len(selected) == MAX_PAGES_PER_CALL
    assert capped is True


# -- read_pdf -------------------------------------------------------------


async def test_read_pdf_extracts_text_per_page(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    raw = _make_pdf(["Primera pagina", "Segunda pagina"])
    url = "https://example.com/boletin.pdf"
    httpx_mock.add_response(url=url, content=raw)

    result = await read_pdf(url)

    assert result["total_pages"] == 2
    assert result["pages"] == [
        {"page": 1, "text": "Primera pagina"},
        {"page": 2, "text": "Segunda pagina"},
    ]
    assert result["pages_capped"] is False


async def test_read_pdf_respects_page_range(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    raw = _make_pdf([f"Pagina {i}" for i in range(1, 6)])
    url = "https://example.com/multi.pdf"
    httpx_mock.add_response(url=url, content=raw)

    result = await read_pdf(url, pages="2-3")

    assert [p["page"] for p in result["pages"]] == [2, 3]
    assert result["pages"][0]["text"] == "Pagina 2"


async def test_read_pdf_flags_pages_capped_for_long_documents(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    raw = _make_pdf([f"Pagina {i}" for i in range(1, 26)])  # 25 pages
    url = "https://example.com/largo.pdf"
    httpx_mock.add_response(url=url, content=raw)

    result = await read_pdf(url)

    assert result["total_pages"] == 25
    assert len(result["pages"]) == MAX_PAGES_PER_CALL
    assert result["pages_capped"] is True


def _track_temp_files(monkeypatch) -> list:
    """Every temporary file read_pdf opens."""
    opened = []
    real = pdf_reader.tempfile.TemporaryFile

    def tracked():
        opened.append(real())
        return opened[-1]

    monkeypatch.setattr(pdf_reader.tempfile, "TemporaryFile", tracked)
    return opened


async def test_read_pdf_reads_a_file_over_the_shared_5mb_cap(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    files = _track_temp_files(monkeypatch)
    url = "https://example.com/grande.pdf"
    small = _make_pdf(["Contenido"])
    trailer = small[small.rindex(b"startxref") :]
    raw = small + b"\n%" + b"0" * MAX_DOWNLOAD_BYTES + b"\n" + trailer
    httpx_mock.add_response(url=url, content=raw)

    result = await read_pdf(url)

    assert result["pages"] == [{"page": 1, "text": "Contenido"}]
    assert [f.closed for f in files] == [True]


async def test_read_pdf_over_its_cap_is_refused_and_leaves_no_file(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    files = _track_temp_files(monkeypatch)
    monkeypatch.setattr(pdf_reader, "MAX_PDF_BYTES", 1024 * 1024)
    url = "https://example.com/enorme.pdf"
    httpx_mock.add_response(url=url, content=_make_pdf(["Contenido"]) + b"0" * 1024 * 1024)

    with pytest.raises(ValueError, match="supera el límite de 1 MB"):
        await read_pdf(url)
    assert [f.closed for f in files] == [True]


async def test_query_finds_pages_ignoring_accents_and_case(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    url = "https://example.com/estudio.pdf"
    httpx_mock.add_response(
        url=url, content=_make_pdf(["Introducción", "La Pensión por vejez y otra pensión", ""])
    )

    result = await read_pdf(url, query="PENSION")

    assert result == {
        "total_pages": 3,
        "hits": [{"page": 2, "matches": 2, "excerpt": "La Pensión por vejez y otra pensión"}],
        "pages_searched": 3,
        "pages_without_text": 1,
        "next_pages": None,
    }


def test_one_line_restores_the_fi_ligature():
    assert pdf_reader._one_line("a`liados al\ncálculo `nal del bene\ufb01cio") == (
        "afiliados al cálculo final del beneficio"
    )


def test_a_search_that_stops_early_says_where_to_go_on(monkeypatch):
    raw = _make_pdf(["tasa"] * (MAX_HITS + 5))

    capped = pdf_reader._find_text(io.BytesIO(raw), "tasa", "")
    assert len(capped["hits"]) == MAX_HITS
    assert capped["next_pages"] == f"{MAX_HITS + 1}-{MAX_HITS + 5}"

    monkeypatch.setattr(pdf_reader, "SEARCH_SECONDS", -1)
    late = pdf_reader._find_text(io.BytesIO(raw), "tasa", "3-9")
    assert (late["pages_searched"], late["next_pages"]) == (0, "3-9")


async def test_read_pdf_rejects_corrupt_file(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    url = "https://example.com/no_es_pdf.pdf"
    httpx_mock.add_response(url=url, content=b"not actually a pdf")

    with pytest.raises(ValueError, match="no se pudo leer como PDF"):
        await read_pdf(url)


async def test_read_pdf_rejects_zip_extension_without_downloading(httpx_mock, monkeypatch):
    # No httpx_mock response is registered for this URL -- if read_pdf tried
    # to download it, httpx_mock would raise for the unmatched request,
    # failing this test. The extension check must reject it first.
    _fake_dns(monkeypatch)
    url = "https://www.ecuadorencifras.gob.ec/documentos/web-inec/REESS_BDD.zip"

    with pytest.raises(ValueError, match=r"termina en \.zip"):
        await read_pdf(url)


async def test_read_pdf_rejects_non_pdf_content_type_when_extension_ambiguous(
    httpx_mock, monkeypatch
):
    # No extension in the URL at all -- falls through to a Content-Type
    # sniff (headers only, no body download) before committing to the
    # full download.
    _fake_dns(monkeypatch)
    url = "https://example.com/descarga?id=123"
    httpx_mock.add_response(
        url=url, headers={"content-type": "application/zip"}, content=b"PK\x03\x04"
    )

    with pytest.raises(ValueError, match="no parece ser un PDF"):
        await read_pdf(url)


async def test_read_pdf_empty_document_returns_no_pages(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    import io

    from pypdf import PdfWriter

    writer = PdfWriter()
    buf = io.BytesIO()
    writer.write(buf)
    url = "https://example.com/vacio.pdf"
    httpx_mock.add_response(url=url, content=buf.getvalue())

    result = await read_pdf(url)

    assert result["total_pages"] == 0
    assert result["pages"] == []


def test_parse_pages_clamps_huge_range():
    indices, _ = _parse_pages("1-99999999999", total_pages=3)

    assert indices == [0, 1, 2]


def test_parse_pages_past_the_end_is_an_error_with_the_page_count():
    with pytest.raises(ValueError, match="tiene 3 página"):
        _parse_pages("50", total_pages=3)


# -- encrypted PDFs ------------------------------------------------------


def _encrypt(raw: bytes, user_password: str) -> bytes:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(raw)))
    writer.encrypt(user_password=user_password, owner_password="prueba", algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_a_pdf_with_only_print_restrictions_is_read():
    raw = _encrypt(_make_pdf(["Hola mundo"]), user_password="")

    assert extract_text_from_bytes(raw)["pages"] == [{"page": 1, "text": "Hola mundo"}]


def test_a_pdf_with_a_user_password_is_reported_as_protected():
    raw = _encrypt(_make_pdf(["Hola mundo"]), user_password="sintetica")

    with pytest.raises(ValueError, match="protegido con contraseña"):
        extract_text_from_bytes(raw)


def _table_pdf() -> bytes:
    """Two rows under days 1 to 3; the second has no value on day 2."""
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Courier", size=10)
    rows = [("DIA", "1", "2", "3"), ("AMBATO", "310", "305", "309"), ("RIOBAMBA", "141", "", "119")]
    for i, row in enumerate(rows):
        for x, value in zip((10, 60, 90, 120), row, strict=True):
            if value:
                pdf.text(x, 20 + 8 * i, value)
    return bytes(pdf.output())


def test_layout_keeps_values_under_their_column_when_a_cell_is_blank():
    raw = _table_pdf()
    plain = extract_text_from_bytes(raw)["pages"][0]["text"]
    assert "141" in plain

    text = _extract_text(io.BytesIO(raw), "", layout=True)["pages"][0]["text"]
    header, _, blank = text.splitlines()
    assert abs(blank.index("119") - header.index("3")) <= 2
    assert blank[header.index("2") - 1 : header.index("2") + 2].strip() == ""


async def test_member_reads_a_pdf_inside_a_zip(httpx_mock, monkeypatch):
    _fake_dns(monkeypatch)
    csv_reader._blob_cache.clear()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("docs/Metodología.pdf", _make_pdf(["Alcance", "Registro de afiliados"]))
        zf.writestr("tabla.csv", "a,b\n1,2\n")
    # A host without Range: the .zip arrives whole.
    url = "https://example.com/metodologia.zip"
    httpx_mock.add_response(url=url, content=buffer.getvalue(), is_reusable=True)

    result = await read_pdf(url, member="Metodología.pdf", pages="2")
    assert result["pages"] == [{"page": 2, "text": "Registro de afiliados"}]
    found = await read_pdf(url, member="Metodología.pdf", query="afiliados")
    assert [hit["page"] for hit in found["hits"]] == [2]

    with pytest.raises(ValueError, match="no es un PDF"):
        await read_pdf(url, member="tabla.csv")
    with pytest.raises(ValueError, match="read_pdf"):
        await csv_reader.read_zip_member(url, "docs/Metodología.pdf")
    csv_reader._blob_cache.clear()
