import gzip
import io
import socket
import ssl
import struct
import tarfile
import zipfile
import zlib
from pathlib import Path

import httpx
import pytest

import helpers.csv_reader as csv_reader_module
from helpers import http_client, tabular
from helpers.csv_reader import (
    _MAX_DECOMPRESSED_BYTES,
    MAX_DOWNLOAD_BYTES,
    _gunzip_capped,
    _parse_central_directory,
    _parse_csv_bytes,
    _parse_eocd,
    download_bytes,
    list_zip_contents,
    normalize_eu_decimal_columns,
    preview_ods,
    preview_targz,
    preview_xls,
    preview_xlsb,
    preview_zip,
    run_parser_off_loop,
    sniff_content_type,
    strip_geometry_columns,
)
from tests.xlsb_fixture import CUSTOM_DATE, DATE, make_xlsb


def test_strip_geometry_columns_by_name():
    headers = ["id", "nombre", "geom"]
    rows = [["1", "Quito", "POLYGON((-78.5 -0.2, -78.4 -0.1, -78.5 -0.2))"]]

    new_headers, new_rows, dropped = strip_geometry_columns(headers, rows)

    assert new_headers == ["id", "nombre"]
    assert new_rows == [["1", "Quito"]]
    assert dropped == ["geom"]


def test_strip_geometry_columns_by_content():
    headers = ["id", "the_shape"]
    rows = [
        ["1", "MULTIPOLYGON(((-78.5 -0.2, -78.4 -0.1, -78.5 -0.2)))"],
        ["2", "MULTIPOLYGON(((-79.5 -1.2, -79.4 -1.1, -79.5 -1.2)))"],
    ]

    new_headers, new_rows, dropped = strip_geometry_columns(headers, rows)

    assert new_headers == ["id"]
    assert new_rows == [["1"], ["2"]]
    assert dropped == ["the_shape"]


def test_strip_geometry_columns_no_geometry():
    headers = ["id", "nombre"]
    rows = [["1", "Quito"]]

    new_headers, new_rows, dropped = strip_geometry_columns(headers, rows)

    assert new_headers == headers
    assert new_rows == rows
    assert dropped == []


def test_normalize_eu_decimal_columns():
    headers = ["provincia", "monto"]
    rows = [["Pichincha", "7.760,2"], ["Guayas", "168,15"]]

    new_rows, converted = normalize_eu_decimal_columns(headers, rows)

    assert converted == ["monto"]
    assert new_rows == [["Pichincha", "7760.2"], ["Guayas", "168.15"]]


def test_normalize_eu_decimal_columns_negative_value():
    headers = ["variacion"]
    rows = [["-1.234,5"]]

    new_rows, converted = normalize_eu_decimal_columns(headers, rows)

    assert converted == ["variacion"]
    assert new_rows == [["-1234.5"]]


def test_normalize_eu_decimal_columns_leaves_ambiguous_columns():
    headers = ["fecha", "id"]
    rows = [["2026-01-01", "100"], ["2026-01-02", "200"]]

    new_rows, converted = normalize_eu_decimal_columns(headers, rows)

    assert converted == []
    assert new_rows == rows


async def test_download_bytes_exactly_at_limit_is_not_truncated(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    body = b"x" * MAX_DOWNLOAD_BYTES
    url = "https://example.com/exact.bin"
    httpx_mock.add_response(url=url, content=body)

    content, truncated = await download_bytes(url)

    assert len(content) == MAX_DOWNLOAD_BYTES
    assert truncated is False


async def test_download_bytes_over_limit_is_truncated(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    body = b"x" * (MAX_DOWNLOAD_BYTES + 1)
    url = "https://example.com/over.bin"
    httpx_mock.add_response(url=url, content=body)

    _content, truncated = await download_bytes(url)

    assert truncated is True


def _make_targz(members: dict[str, bytes]) -> bytes:
    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w") as tar:
        for name, content in members.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return gzip.compress(tar_buf.getvalue())


def test_gunzip_capped_returns_full_payload_when_under_cap():
    raw = b"hello world" * 100
    payload = gzip.compress(raw)

    decompressed, capped = _gunzip_capped(payload, cap=1024 * 1024)

    assert capped is False
    assert decompressed == raw


def test_gunzip_capped_stops_at_cap():
    payload = gzip.compress(b"x" * (5 * 1024 * 1024))

    decompressed, capped = _gunzip_capped(payload, cap=1024)

    assert capped is True
    assert len(decompressed) == 1024


class _SpyDecompressor:
    """Wraps a real zlib decompressor (a C type -- its methods can't be
    monkeypatched directly) to record the largest single decompress() output.
    """

    def __init__(self, real):
        self._real = real
        self.max_seen = 0

    def decompress(self, data, max_length=0):
        out = self._real.decompress(data, max_length)
        self.max_seen = max(self.max_seen, len(out))
        return out

    def flush(self, length=None):
        return self._real.flush(length) if length is not None else self._real.flush()

    @property
    def unconsumed_tail(self):
        return self._real.unconsumed_tail


def test_gunzip_capped_never_decompresses_past_cap_in_one_call(monkeypatch):
    # A single highly-compressible chunk can expand far past `cap` in one
    # zlib.decompress() call unless max_length is passed -- the bug this
    # regression test targets. 50 MB of zeros compresses to well under one
    # 64 KB chunk, so if the cap isn't enforced *within* that one call, this
    # would fully materialize 50 MB before the length check ever runs.
    payload = gzip.compress(b"\x00" * (50 * 1024 * 1024))
    assert len(payload) < 65536

    real_decompressobj = zlib.decompressobj
    spies: list[_SpyDecompressor] = []

    def spy_decompressobj(*args, **kwargs):
        spy = _SpyDecompressor(real_decompressobj(*args, **kwargs))
        spies.append(spy)
        return spy

    monkeypatch.setattr(csv_reader_module.zlib, "decompressobj", spy_decompressobj)

    decompressed, capped = _gunzip_capped(payload, cap=1024)

    assert capped is True
    assert len(decompressed) == 1024
    assert spies[0].max_seen <= 1024


async def test_preview_targz_reads_embedded_csv(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    csv_bytes = b"provincia,monto\nPichincha,100\nGuayas,200\n"
    gz_bytes = _make_targz({"datos.csv": csv_bytes})
    url = "https://example.com/datos.tar.gz"
    httpx_mock.add_response(url=url, content=gz_bytes)

    result = await preview_targz(url)

    assert result["headers"] == ["provincia", "monto"]
    assert result["rows"] == [["Pichincha", "100"], ["Guayas", "200"]]
    assert result["format"] == "tar_gz"
    assert result["member_name"] == "datos.csv"
    assert result["truncated"] is False


async def test_preview_targz_picks_csv_member_over_other_files(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    gz_bytes = _make_targz(
        {
            "readme.txt": b"metadata not the data",
            "datos.csv": b"a,b\n1,2\n",
        }
    )
    url = "https://example.com/mixto.tar.gz"
    httpx_mock.add_response(url=url, content=gz_bytes)

    result = await preview_targz(url)

    assert result["member_name"] == "datos.csv"
    assert result["headers"] == ["a", "b"]


def _make_zip(members: dict[str, bytes]) -> bytes:
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w") as zf:
        for name, content in members.items():
            zf.writestr(name, content)
    return zip_buf.getvalue()


async def test_preview_zip_reads_embedded_csv(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    csv_bytes = b"provincia,monto\nPichincha,100\nGuayas,200\n"
    zip_bytes = _make_zip({"datos.csv": csv_bytes})
    url = "https://example.com/datos.zip"
    httpx_mock.add_response(url=url, content=zip_bytes)

    result = await preview_zip(url)

    assert result["headers"] == ["provincia", "monto"]
    assert result["rows"] == [["Pichincha", "100"], ["Guayas", "200"]]
    assert result["format"] == "zip"
    assert result["member_name"] == "datos.csv"
    assert result["truncated"] is False


async def test_preview_zip_picks_csv_member_over_other_files(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    zip_bytes = _make_zip(
        {
            "readme.txt": b"metadata not the data",
            "datos.csv": b"a,b\n1,2\n",
        }
    )
    url = "https://example.com/mixto.zip"
    httpx_mock.add_response(url=url, content=zip_bytes)

    result = await preview_zip(url)

    assert result["member_name"] == "datos.csv"
    assert result["headers"] == ["a", "b"]


async def test_preview_zip_rejects_corrupt_archive(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    url = "https://example.com/corrupto.zip"
    httpx_mock.add_response(url=url, content=b"not a real zip file")

    with pytest.raises(ValueError, match="no se pudo leer"):
        await preview_zip(url)


async def test_sniff_content_type_returns_header(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    url = "https://example.com/download?id=123"
    httpx_mock.add_response(
        url=url, headers={"content-type": "text/csv; charset=utf-8"}, content=b"a,b\n1,2\n"
    )

    content_type = await sniff_content_type(url)

    assert content_type == "text/csv; charset=utf-8"


async def test_download_bytes_retries_with_os_trust_on_cert_error(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    url = "https://www.censoecuador.gob.ec/data-y-resultados/"
    exc = httpx.ConnectError("cert failure", request=httpx.Request("GET", url))
    exc.__context__ = ssl.SSLCertVerificationError("unable to get local issuer certificate")
    httpx_mock.add_exception(exc)
    httpx_mock.add_response(url=url, content=b"real page content")

    content, truncated = await download_bytes(url, raise_for_status=False)

    assert content == b"real page content"
    assert truncated is False


async def test_download_bytes_raise_for_status_false_tolerates_error_status(
    httpx_mock, monkeypatch
):
    # censoecuador.gob.ec's /data-y-resultados/ page returns HTTP 404 (a
    # WordPress/Elementor bug) while still serving its real page content --
    # confirmed live. Every other caller keeps the default (raise on error).
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    url = "https://example.com/broken-status-real-content"
    httpx_mock.add_response(url=url, status_code=404, content=b"real content anyway")

    content, truncated = await download_bytes(url, raise_for_status=False)

    assert content == b"real content anyway"
    assert truncated is False


async def test_download_bytes_default_still_raises_on_error_status(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    url = "https://example.com/genuinely-missing"
    httpx_mock.add_response(url=url, status_code=404, content=b"not found")

    with pytest.raises(httpx.HTTPStatusError):
        await download_bytes(url)


async def test_sniff_content_type_returns_none_on_connection_failure(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    url = "https://example.com/download?id=123"
    httpx_mock.add_exception(httpx.ConnectError("boom", request=httpx.Request("GET", url)))

    assert await sniff_content_type(url) is None


async def test_preview_zip_over_5mb_gives_actionable_truncation_message(httpx_mock, monkeypatch):
    # Confirmed against a real 17MB .zip on the live portal: a download cut
    # off at MAX_DOWNLOAD_BYTES is missing the zip's central directory
    # (always at the end of the file), so zipfile fails outright with "File
    # is not a zip file" -- not a partial/degraded read. This reproduces
    # that with a real (uncompressed, so size is predictable) zip padded
    # past the cap, and checks we say why instead of just "corrupt".
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    padding = b"1,2\n" * (MAX_DOWNLOAD_BYTES // 4 + 10)
    big_zip = _make_zip({"datos.csv": b"a,b\n" + padding})
    assert len(big_zip) > MAX_DOWNLOAD_BYTES

    url = "https://example.com/grande.zip"
    httpx_mock.add_response(url=url, content=big_zip)

    with pytest.raises(ValueError, match="supera el límite de 5 MB"):
        await preview_zip(url)


async def test_preview_xlsb_over_20mb_gives_actionable_truncation_message(httpx_mock, monkeypatch):
    # .xlsb is a ZIP container too (BIFF12 records instead of XLSX's XML),
    # so it fails the exact same way as a truncated .zip: confirmed live
    # that zipfile can't open it at all once the central directory is cut
    # off. Uses the raised _MAX_DECOMPRESSED_BYTES cap (20MB), not the
    # default MAX_DOWNLOAD_BYTES (5MB) -- see preview_xlsb's docstring for
    # why these ZIP-container spreadsheet formats get the higher cap. A
    # real 9.3MB resource (Registro Civil's "Defunciones Generales") is
    # comfortably inside 20MB and previews correctly (verified live, not
    # covered by this test since it needs a real file over the network).
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    # The truncation check happens before any parsing, so the padding
    # doesn't need to be valid xlsb content -- only its size matters.
    big_body = b"0" * (_MAX_DECOMPRESSED_BYTES + 10)
    url = "https://example.com/defunciones.xlsb"
    httpx_mock.add_response(url=url, content=big_body)

    with pytest.raises(ValueError, match="supera el límite de 20 MB"):
        await preview_xlsb(url)


async def test_preview_zip_with_no_tabular_member_gives_clear_message(httpx_mock, monkeypatch):
    # Confirmed against a real GIS raster .zip on the live portal
    # (.lyr/.tif/.tif.aux.xml, no CSV at all): silently parsing the first
    # binary file as CSV crashed with a raw csv.Error. Now it should say
    # plainly that there's no tabular content, listing what is actually
    # inside.
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    zip_bytes = _make_zip({"mapa.tif": b"\x00\x01\x02not really a tiff"})
    url = "https://example.com/raster.zip"
    httpx_mock.add_response(url=url, content=zip_bytes)

    with pytest.raises(ValueError, match="no contiene ningún archivo"):
        await preview_zip(url)


async def test_preview_targz_with_no_tabular_member_gives_clear_message(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    gz_bytes = _make_targz({"mapa.tif": b"\x00\x01\x02not really a tiff"})
    url = "https://example.com/raster.tar.gz"
    httpx_mock.add_response(url=url, content=gz_bytes)

    with pytest.raises(ValueError, match="no contiene ningún archivo"):
        await preview_targz(url)


def test_parse_csv_bytes_raises_actionable_error_for_malformed_csv():
    # Real repro of a bare, unquoted carriage return inside a field --
    # Python's csv module refuses to parse this at all. Found for real
    # while investigating why a live-portal .zip's picked member crashed
    # with a raw, unhandled csv.Error instead of a message.
    raw = b'a,b\r"x\ry,2\r'

    with pytest.raises(ValueError, match="no se pudo parsear como CSV"):
        _parse_csv_bytes(raw, max_rows=20)


def test_parse_csv_bytes_picks_semicolon_over_comma_heavy_prose_field():
    # Real repro against Contraloría's audit-report CSVs: a naive whole-
    # sample character count picked ',' because free-text description
    # fields (Spanish prose) contained more commas than the file's actual
    # ';' delimiter had occurrences, splitting every row into one giant
    # unparsed field instead of real columns.
    raw = (
        b"id;entidad;diligencia\r\n"
        b"1;MINISTERIO A;Examen sobre procesos, contratos, convenios y anexos\r\n"
        b"2;MINISTERIO B;Auditoria de gastos, ingresos, activos y pasivos\r\n"
    )

    result = _parse_csv_bytes(raw, max_rows=20)

    assert result["headers"] == ["id", "entidad", "diligencia"]
    assert result["rows"][0] == [
        "1",
        "MINISTERIO A",
        "Examen sobre procesos, contratos, convenios y anexos",
    ]


def _make_ods(rows: list[list[str]], pad_columns: int = 0, pad_rows: int = 0) -> bytes:
    """Build a real .ods file with `rows`, optionally followed by a padded
    trailing empty column (on the header row) and/or a padded trailing block
    of empty rows -- both are how real spreadsheet editors encode unused
    grid space, via numbercolumnsrepeated/numberrowsrepeated attributes."""
    from odf.opendocument import OpenDocumentSpreadsheet
    from odf.table import Table, TableCell, TableRow
    from odf.text import P

    doc = OpenDocumentSpreadsheet()
    table = Table(name="Hoja1")
    for i, row_values in enumerate(rows):
        row = TableRow()
        for value in row_values:
            cell = TableCell(valuetype="string")
            cell.addElement(P(text=value))
            row.addElement(cell)
        if i == 0 and pad_columns:
            row.addElement(TableCell(valuetype="string", numbercolumnsrepeated=pad_columns))
        table.addElement(row)
    if pad_rows:
        blank_row = TableRow(numberrowsrepeated=pad_rows)
        blank_row.addElement(TableCell(valuetype="string", numbercolumnsrepeated=10))
        table.addElement(blank_row)
    doc.spreadsheet.addElement(table)
    buf = io.BytesIO()
    doc.write(buf)
    return buf.getvalue()


def test_parse_eocd_rejects_zip64_sentinels():
    tail = struct.pack("<4sHHHHIIH", b"PK\x05\x06", 0, 0, 0xFFFF, 0xFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0)
    with pytest.raises(ValueError, match="ZIP64"):
        _parse_eocd(tail)


async def test_list_zip_contents_lists_members_via_single_range(httpx_mock, monkeypatch):
    # A small archive: the central directory sits well inside the default
    # tail window, so this should resolve with a single Range request.
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    zip_bytes = _make_zip({"data.csv": b"a,b\n1,2\n", "readme.txt": b"hello world"})
    total = len(zip_bytes)
    url = "https://example.com/small.zip"

    httpx_mock.add_response(
        url=url,
        status_code=206,
        content=zip_bytes,
        headers={"Content-Range": f"bytes 0-{total - 1}/{total}"},
    )

    result = await list_zip_contents(url)

    assert result["total_size_bytes"] == total
    assert result["total_entries"] == 2
    members = {m["name"]: m for m in result["members"]}
    assert members["data.csv"]["uncompressed_size"] == len(b"a,b\n1,2\n")
    assert members["data.csv"]["is_dir"] is False
    assert members["readme.txt"]["uncompressed_size"] == len(b"hello world")


async def test_list_zip_contents_fetches_central_directory_separately_when_outside_tail(
    httpx_mock, monkeypatch
):
    # Force a tiny tail window so the central directory (which precedes the
    # EOCD record) falls outside the first Range fetch, exercising the
    # second Range request for the central directory itself.
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    monkeypatch.setattr(csv_reader_module, "_EOCD_TAIL_BYTES", 30)

    zip_bytes = _make_zip({"data.csv": b"a,b\n1,2\n", "readme.txt": b"hello world"})
    total = len(zip_bytes)
    tail = zip_bytes[-30:]
    cd_offset, cd_size, _entries = _parse_eocd(tail)
    url = "https://example.com/tiny-tail.zip"

    httpx_mock.add_response(
        url=url,
        method="GET",
        match_headers={"Range": "bytes=-30"},
        status_code=206,
        content=tail,
        headers={"Content-Range": f"bytes {total - 30}-{total - 1}/{total}"},
    )
    httpx_mock.add_response(
        url=url,
        method="GET",
        match_headers={"Range": f"bytes={cd_offset}-{cd_offset + cd_size - 1}"},
        status_code=206,
        content=zip_bytes[cd_offset : cd_offset + cd_size],
        headers={"Content-Range": f"bytes {cd_offset}-{cd_offset + cd_size - 1}/{total}"},
    )

    result = await list_zip_contents(url)

    assert result["total_entries"] == 2
    assert {m["name"] for m in result["members"]} == {"data.csv", "readme.txt"}


async def test_list_zip_contents_falls_back_to_a_whole_download_without_range(
    httpx_mock, monkeypatch
):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    csv_reader_module._blob_cache.clear()

    # A host that ignores Range answers 200 with the whole file every time.
    url = "https://example.com/no-range.zip"
    blob = _make_zip({"data.csv": b"a,b\n1,2\n", "readme.txt": b"hola"})
    httpx_mock.add_response(url=url, status_code=200, content=blob, is_reusable=True)

    result = await list_zip_contents(url)
    csv_reader_module._blob_cache.clear()

    assert result["total_entries"] == 2
    assert result["total_size_bytes"] == len(blob)
    assert {m["name"] for m in result["members"]} == {"data.csv", "readme.txt"}


async def test_list_zip_contents_over_the_no_range_cap_points_to_the_direct_link(
    httpx_mock, monkeypatch
):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    monkeypatch.setattr(csv_reader_module, "_MAX_NO_RANGE_ZIP_BYTES", 64)
    csv_reader_module._blob_cache.clear()

    url = "https://example.com/no-range-grande.zip"
    httpx_mock.add_response(
        url=url,
        status_code=200,
        content=_make_zip({"data.csv": b"a,b\n" * 100}),
        is_reusable=True,
    )

    with pytest.raises(ValueError, match="no soporta HTTP Range"):
        await list_zip_contents(url)


async def test_preview_ods_reads_header_and_rows(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    ods_bytes = _make_ods([["producto", "precio"], ["cacao", "174.77"], ["banano", "12.5"]])
    url = "https://example.com/precios.ods"
    httpx_mock.add_response(url=url, content=ods_bytes)

    result = await preview_ods(url)

    assert result["headers"] == ["producto", "precio"]
    assert result["rows"] == [["cacao", "174.77"], ["banano", "12.5"]]
    assert result["format"] == "ods"
    assert result["sheet"] == "Hoja1"
    assert result["truncated"] is False


async def test_preview_ods_strips_padded_trailing_columns_and_rows(httpx_mock, monkeypatch):
    # Real-world ODS files pad unused grid space with huge repeat counts on
    # trailing empty cells/rows (spreadsheet editors reserve a full grid,
    # e.g. 1000+ columns/rows) -- these must not leak into the preview as
    # bogus empty columns or blank data rows.
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    ods_bytes = _make_ods(
        [["producto", "precio"], ["cacao", "174.77"]],
        pad_columns=1000,
        pad_rows=500,
    )
    url = "https://example.com/padded.ods"
    httpx_mock.add_response(url=url, content=ods_bytes)

    result = await preview_ods(url)

    assert result["headers"] == ["producto", "precio"]
    assert result["rows"] == [["cacao", "174.77"]]


async def test_preview_ods_truncates_at_max_rows(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    rows = [["producto", "precio"]] + [[f"item{i}", str(i)] for i in range(5)]
    ods_bytes = _make_ods(rows)
    url = "https://example.com/muchas_filas.ods"
    httpx_mock.add_response(url=url, content=ods_bytes)

    result = await preview_ods(url, max_rows=3)

    assert result["total_rows_in_preview"] == 3
    assert result["truncated"] is True


async def test_preview_ods_empty_sheet(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)

    ods_bytes = _make_ods([])
    url = "https://example.com/vacio.ods"
    httpx_mock.add_response(url=url, content=ods_bytes)

    result = await preview_ods(url)

    assert result["headers"] == []
    assert result["rows"] == []


def test_normalize_eu_decimal_columns_leaves_us_thousands_alone():
    # Every cell matches the "\d+,\d+" branch of the EU pattern, but each
    # one is exactly a US thousands group: converting would shrink the
    # column 1000x under a confident "normalised" label.
    headers = ["monto"]
    rows = [["1,234"], ["12,500"], ["987,000"]]

    new_rows, converted = normalize_eu_decimal_columns(headers, rows)

    assert converted == []
    assert new_rows == rows


def test_normalize_eu_decimal_leaves_us_thousands_untouched():
    headers = ["monto"]
    rows = [["1,500"], ["23,000"]]

    new_rows, converted = normalize_eu_decimal_columns(headers, rows)

    assert converted == []
    assert new_rows == rows


def test_normalize_eu_decimal_columns_converts_dot_thousands_once_column_is_eu():
    # Sampled cells decide the column; "1.000" past the sample window is a
    # whole thousand in that notation, not 1.0.
    headers = ["monto"]
    rows = [["1,5"], ["1,5"], ["1,5"], ["1,5"], ["1,5"], ["2.5"], ["1.000"]]

    new_rows, converted = normalize_eu_decimal_columns(headers, rows)

    assert converted == ["monto"]
    assert [r[0] for r in new_rows] == ["1.5", "1.5", "1.5", "1.5", "1.5", "2.5", "1000"]


def test_normalize_eu_decimal_columns_dot_thousands_alone_is_not_enough():
    headers = ["monto"]
    rows = [["1.000"], ["2.500"]]

    new_rows, converted = normalize_eu_decimal_columns(headers, rows)

    assert converted == []
    assert new_rows == rows


def test_normalize_eu_decimal_skips_column_mixing_ambiguous_value_after_sample():
    headers = ["monto"]
    rows = [["168,15"], ["7,5"], ["1,25"], ["3,10"], ["9,99"], ["1,500"]]

    new_rows, converted = normalize_eu_decimal_columns(headers, rows)

    assert converted == []
    assert new_rows == rows


def test_normalize_eu_decimal_still_converts_dot_thousands():
    new_rows, converted = normalize_eu_decimal_columns(
        ["v"], [["7.760,2"], ["1.500,000"], ["168,15"]]
    )

    assert converted == ["v"]
    assert new_rows == [["7760.2"], ["1500.000"], ["168.15"]]


async def test_insecure_client_rejects_cross_host_requests(monkeypatch):
    monkeypatch.setenv("CKAN_INSECURE_TLS", "1")
    client = csv_reader_module._insecure_client("https://datosabiertos.gob.ec/a")
    hook = client.event_hooks["request"][0]
    try:
        await hook(httpx.Request("GET", "https://datosabiertos.gob.ec/b"))
        with pytest.raises(csv_reader_module.UnsafeUrlError):
            await hook(httpx.Request("GET", "https://evil.example.com/x"))
    finally:
        await client.aclose()


async def test_preview_json_truncated_raises_actionable_error(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    url = "https://example.com/grande.json"
    httpx_mock.add_response(url=url, content=b"[" + b"1," * MAX_DOWNLOAD_BYTES)

    with pytest.raises(ValueError, match="supera el límite de 5 MB"):
        await csv_reader_module.preview_json(url)


async def test_preview_xls_over_20mb_raises_actionable_error(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    url = "https://example.com/grande.xls"
    httpx_mock.add_response(url=url, content=b"0" * (_MAX_DECOMPRESSED_BYTES + 10))

    with pytest.raises(ValueError, match="supera el límite de 20 MB"):
        await csv_reader_module.preview_xls(url)


async def test_preview_xlsb_checks_zip_container_size(httpx_mock, monkeypatch):
    def _fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    seen = []
    monkeypatch.setattr(
        csv_reader_module,
        "_check_zip_container_size",
        lambda raw, label: seen.append(label) or (_ for _ in ()).throw(ValueError("stop")),
    )
    url = "https://example.com/a.xlsb"
    httpx_mock.add_response(url=url, content=b"PK")

    with pytest.raises(ValueError, match="stop"):
        await preview_xlsb(url)
    assert seen == [".xlsb"]


async def test_fetch_range_own_client_uses_proxy_and_user_agent(monkeypatch):
    captured = {}

    class _FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        async def aclose(self):
            pass

    monkeypatch.setattr(csv_reader_module.httpx, "AsyncClient", _FakeClient)
    monkeypatch.setattr(http_client, "proxy_for", lambda url: "http://proxy:1")

    async def _boom(*a, **k):
        raise RuntimeError("stop")

    class _CM:
        async def __aenter__(self):
            await _boom()

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(csv_reader_module, "safe_stream", lambda *a, **k: _CM())

    with pytest.raises(RuntimeError):
        await csv_reader_module._fetch_range("https://example.com/x", "bytes=0-1", 10)
    assert captured["proxy"] == "http://proxy:1"
    assert "User-Agent" in captured["headers"]


@pytest.fixture
def _allow_test_hosts(monkeypatch):
    # The SSRF guard resolves hosts; tests use a fake host, so resolve it to
    # a public address the way the other csv_reader tests do.
    monkeypatch.setattr(
        csv_reader_module,
        "assert_public_url",
        lambda url: None,
        raising=False,
    )
    from helpers import safe_download

    monkeypatch.setattr(safe_download, "assert_public_url", lambda url: None)


# -- run_parser_off_loop ----------------------------------------------


async def test_run_parser_off_loop_returns_parser_result():
    assert await run_parser_off_loop(lambda a, b: a + b, 2, 3) == 5


async def test_run_parser_off_loop_times_out_with_spanish_message(monkeypatch):
    monkeypatch.setattr(csv_reader_module, "PARSE_TIMEOUT_SECONDS", 0.05)

    def slow() -> None:
        import time

        time.sleep(0.5)

    with pytest.raises(ValueError, match="tardó más de"):
        await run_parser_off_loop(slow)


# -- Content-Length is advisory -----------------------------------------


@pytest.mark.usefixtures("_allow_test_hosts")
async def test_download_ignores_overstated_content_length(httpx_mock):
    body = b"a,b\n1,2\n"
    httpx_mock.add_response(
        url="https://example.org/small.csv",
        content=body,
        headers={"content-length": str(MAX_DOWNLOAD_BYTES * 10)},
    )

    raw, truncated = await download_bytes("https://example.org/small.csv")

    assert raw == body
    assert truncated is False


@pytest.mark.usefixtures("_allow_test_hosts")
async def test_download_tolerates_malformed_content_length(httpx_mock):
    httpx_mock.add_response(
        url="https://example.org/odd.csv",
        content=b"x\n",
        headers={"content-length": "not-a-number"},
    )

    raw, truncated = await download_bytes("https://example.org/odd.csv")

    assert raw == b"x\n"
    assert truncated is False


# -- zip central directory bounds ----------------------------------------


def test_parse_central_directory_stops_on_short_entry():
    # A valid signature followed by fewer than the 46 header bytes used to
    # raise struct.error from unpack_from.
    data = b"PK\x01\x02" + b"\x00" * 10

    assert _parse_central_directory(data, expected_entries=3) == []


def test_parse_central_directory_reads_a_complete_entry_then_stops():
    name = b"datos.csv"
    header = struct.pack(
        "<4sHHHHHHIIIHHHHHII",
        b"PK\x01\x02",
        20,
        20,
        0x0800,
        8,
        0,
        0,
        0,
        10,
        20,
        len(name),
        0,
        0,
        0,
        0,
        0,
        0,
    )
    data = header + name + b"PK\x01\x02" + b"\x00" * 5

    members = _parse_central_directory(data, expected_entries=5)

    assert [m["name"] for m in members] == ["datos.csv"]
    assert members[0]["compression"] == "deflate"


# -- truncated .xls --------------------------------------------------------


@pytest.mark.usefixtures("_allow_test_hosts")
async def test_preview_xls_over_cap_gives_actionable_message(httpx_mock):
    httpx_mock.add_response(
        url="https://example.org/big.xls",
        content=b"\xd0\xcf" * (_MAX_DECOMPRESSED_BYTES // 2 + 8),
    )

    with pytest.raises(ValueError, match=r"supera el límite de 20 MB"):
        await preview_xls("https://example.org/big.xls")


# -- decoding, EU decimals, archive members --------------------------------


def test_decode_text_tolerates_truncated_multibyte_tail():
    raw = ("nombre,valor\n" + "ñandú,1\n" * 50).encode()[:-1]  # cut inside 'ú'

    text = csv_reader_module._decode_text(raw, truncated=True)

    assert text.startswith("nombre,valor\nñandú,1")


def test_decode_text_prefers_cp1252_over_latin1():
    assert csv_reader_module._decode_text("x “q” €".encode("cp1252")) == "x “q” €"


def test_eu_decimal_only_converts_cells_that_match_the_pattern():
    headers = ["valor"]
    rows = [["1,5"], ["2,5"], ["3,5"], ["4,5"], ["5,5"], ["7.5"], ["1.234,5"]]

    new_rows, converted = csv_reader_module.normalize_eu_decimal_columns(headers, rows)

    assert converted == ["valor"]
    assert [r[0] for r in new_rows][-2:] == ["7.5", "1234.5"]


def test_pick_member_skips_macos_resource_forks():
    names = ["__MACOSX/._data.csv", "data.csv"]

    assert csv_reader_module._pick_member(names) == "data.csv"


def test_zip_container_size_guard_rejects_expanding_archives():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/sharedStrings.xml", b"a" * (210 * 1024 * 1024))

    with pytest.raises(ValueError, match="se expande"):
        csv_reader_module._check_zip_container_size(buf.getvalue(), ".xlsx")


# -- cells that came back as the wrong figure -------------------------------------


def test_xls_dates_and_errors_are_not_numbers():
    # Saved by LibreOffice: xlrd gives 45322 for the first date, 7 for #DIV/0!
    # and 42 for #N/A.
    raw = (Path(__file__).parent / "fixtures" / "fechas_y_errores.xls").read_bytes()
    result = tabular._parse_xls_bytes(raw, 20, False)

    assert result["headers"] == ["Fecha", "Valor", "Tasa"]
    assert result["rows"] == [
        ["2024-01-31 00:00:00", "10", "#DIV/0!"],
        ["2024-02-29 00:00:00", "20", "#N/A"],
        ["2024-03-31 00:00:00", "30", "1"],
        ["2024-04-30 00:00:00", "", "2"],
    ]


def test_xlsb_dates_and_errors_are_not_numbers():
    rows = [
        ["Fecha", "Otra", "Valor", "Tasa"],
        [(45322, DATE), (45351.5, CUSTOM_DATE), 45322, b"*"],
    ]
    result = tabular._parse_xlsb_bytes(make_xlsb({"H": rows}), 20, False)

    assert result["rows"] == [["2024-01-31 00:00:00", "2024-02-29 12:00:00", "45322", "#N/A"]]


@pytest.mark.parametrize(
    ("serial", "date1904", "text"),
    [
        (45322.0, False, "2024-01-31 00:00:00"),
        (43860.0, True, "2024-01-31 00:00:00"),
        (0.5, False, "12:00:00"),
        (1.5, False, "1.5"),
        (-3.0, False, "-3"),
        (1e9, False, "1000000000"),
    ],
)
def test_excel_date_text_keeps_the_number_when_it_is_no_date(serial, date1904, text):
    assert tabular._excel_date_text(serial, date1904) == text


def _ods_bytes(rows: list[list]) -> bytes:
    """Rows of text cells; None is a cell covered by a merge, (text, n) a repeat."""
    from odf.opendocument import OpenDocumentSpreadsheet
    from odf.table import CoveredTableCell, Table, TableCell, TableRow
    from odf.text import P

    doc = OpenDocumentSpreadsheet()
    table = Table(name="Hoja1")
    for values in rows:
        row = TableRow()
        for value in values:
            if value is None:
                row.addElement(CoveredTableCell())
                continue
            text, repeat = value if isinstance(value, tuple) else (value, 1)
            cell = TableCell(valuetype="string", numbercolumnsrepeated=repeat)
            if text:
                cell.addElement(P(text=text))
            row.addElement(cell)
        table.addElement(row)
    doc.spreadsheet.addElement(table)
    buf = io.BytesIO()
    doc.write(buf)
    return buf.getvalue()


def test_ods_covered_cells_keep_the_columns_in_place():
    raw = _ods_bytes([["Fecha", "Valor", "Tasa"], ["enero", "30", "1"], ["febrero", None, "2"]])

    assert tabular._parse_ods_bytes(raw, 20, False)["rows"][1] == ["febrero", "", "2"]


def test_ods_long_repeats_keep_the_columns_in_place():
    result = tabular._parse_ods_bytes(_ods_bytes([["a", ("", 80), "b", ("0", 60), "c"]]), 20, False)

    assert result["headers"] == ["a", *[""] * 80, "b", *["0"] * 60, "c"]


def test_xlsx_with_a_wrong_dimension_is_read_whole():
    from openpyxl import Workbook

    book = Workbook()
    for row in (["Año", "Total"], [2023, 5, "nota"], [2024, 6]):
        book.active.append(row)
    saved, raw = io.BytesIO(), io.BytesIO()
    book.save(saved)
    with zipfile.ZipFile(saved) as source, zipfile.ZipFile(raw, "w") as target:
        for name in source.namelist():
            part = source.read(name)
            if name.endswith("sheet1.xml"):
                assert b'<dimension ref="A1:C3"' in part
                part = part.replace(b'<dimension ref="A1:C3"', b'<dimension ref="A1"')
            target.writestr(name, part)
    result = tabular._parse_xlsx_bytes(raw.getvalue(), 20, False)

    assert result["headers"] == ["Año", "Total", ""]
    assert result["rows"] == [["2023", "5", "nota"], ["2024", "6", ""]]


def test_the_row_cut_by_the_size_cap_is_left_out():
    raw = b"id,v\n1,1234567\n2,1234567\n"

    assert _parse_csv_bytes(raw[:-4], 20, truncated=True)["rows"] == [["1", "1234567"]]
    assert len(_parse_csv_bytes(raw, 20)["rows"]) == 2


async def test_preview_zip_names_the_files_it_does_not_show(httpx_mock, _allow_test_hosts):
    url = "https://example.com/anios.zip"
    members = {"2023.csv": b"a\n1\n", "2024.csv": b"a\n2\n", "logo.png": b"x"}
    httpx_mock.add_response(url=url, content=_make_zip(members))

    result = await preview_zip(url)

    assert result["member_name"] == "2023.csv"
    assert result["other_members"] == ["2024.csv"]


def _ods_typed(cells: list[tuple[dict, str, str]]) -> bytes:
    """One row of (cell attributes, displayed text, comment) under a header."""
    from odf.office import Annotation
    from odf.opendocument import OpenDocumentSpreadsheet
    from odf.table import Table, TableCell, TableRow
    from odf.text import P

    doc = OpenDocumentSpreadsheet()
    table = Table(name="Hoja1")
    header, row = TableRow(), TableRow()
    for i, (attributes, shown, comment) in enumerate(cells):
        title = TableCell(valuetype="string")
        title.addElement(P(text=f"c{i}"))
        header.addElement(title)
        cell = TableCell(**attributes)
        if comment:
            note = Annotation()
            note.addElement(P(text=comment))
            cell.addElement(note)
        if shown:
            cell.addElement(P(text=shown))
        row.addElement(cell)
    table.addElement(header)
    table.addElement(row)
    doc.spreadsheet.addElement(table)
    buf = io.BytesIO()
    doc.write(buf)
    return buf.getvalue()


@pytest.mark.parametrize(
    ("attributes", "shown", "comment", "expected"),
    [
        ({"valuetype": "float", "value": "1234"}, "1.234", "", ["1234"]),
        ({"valuetype": "float", "value": "12.3456"}, "12,3", "", ["12.3456"]),
        ({"valuetype": "float", "value": "0.004"}, "0,00", "", ["0.004"]),
        ({"valuetype": "float", "value": "0"}, "", "", ["0"]),
        ({"valuetype": "float", "value": "500"}, "500", "revisar 2019", ["500"]),
        ({"valuetype": "float", "value": "0"}, "#¡DIV/0!", "", ["#¡DIV/0!"]),
        ({"valuetype": "percentage", "value": "0.125"}, "12,5%", "", ["0.125"]),
        (
            {"valuetype": "currency", "currency": "USD", "value": "1500.5"},
            "$1.500,50",
            "",
            ["1500.5"],
        ),
        ({"valuetype": "date", "datevalue": "2024-01-31"}, "31/01/24", "", ["2024-01-31"]),
        (
            {"valuetype": "date", "datevalue": "2024-01-31T10:30:00"},
            "31/01/24",
            "",
            ["2024-01-31 10:30:00"],
        ),
        ({"valuetype": "boolean", "booleanvalue": "true"}, "VERDADERO", "", ["True"]),
        ({"valuetype": "boolean", "booleanvalue": "false"}, "FALSO", "", ["False"]),
        ({"valuetype": "string"}, "1.234", "nota", ["1.234"]),
        ({"valuetype": "string"}, "", "solo una nota", [""]),
        (
            {"valuetype": "float", "value": "1234", "numbercolumnsrepeated": 3},
            "1.234",
            "",
            ["1234"] * 3,
        ),
    ],
)
def test_ods_cells_return_the_stored_value(attributes, shown, comment, expected):
    end = ({"valuetype": "string"}, "fin", "")
    raw = _ods_typed([(attributes, shown, comment), end])

    assert tabular._parse_ods_bytes(raw, 20, False)["rows"] == [[*expected, "fin"]]


async def test_preview_json_reads_the_records_inside_an_api_answer(httpx_mock):
    url = "https://www.datosabiertos.gob.ec/api.json"
    records = [{"anio": 2000, "v": i} for i in range(50)]
    httpx_mock.add_response(url=url, json={"success": True, "total": 900, "data": records})

    result = await tabular.preview_json(url, max_rows=5)

    assert (result["headers"], result["rows"][1]) == (["anio", "v"], ["2000", "1"])
    assert (result["total_records"], result["truncated"]) == (50, True)
    assert result["records_key"] == "data"
    assert result["other_keys"] == {"success": "True", "total": "900"}


async def test_preview_json_of_a_plain_object_does_not_count_its_keys_as_records(httpx_mock):
    url = "https://www.datosabiertos.gob.ec/objeto.json"
    httpx_mock.add_response(url=url, json={"nombre": "x", "serie": list(range(500))})
    httpx_mock.add_response(url=url, json={"nombre": "x", "anio": 2024})

    cut = await tabular.preview_json(url)
    whole = await tabular.preview_json(url)

    assert "total_records" not in cut and "total_records" not in whole
    assert cut["truncated"] is True and cut["rows"][1][1].endswith("…")
    assert whole["truncated"] is False and whole["rows"] == [["nombre", "x"], ["anio", "2024"]]


async def test_preview_json_marks_the_cells_it_cuts(httpx_mock):
    url = "https://www.datosabiertos.gob.ec/largo.json"
    httpx_mock.add_response(url=url, json=[{"id": 1, "texto": "a" * 300}])

    result = await tabular.preview_json(url)

    assert result["rows"] == [["1", "a" * 120 + "…"]]
    assert (result["truncated"], result["cut_columns"]) == (True, ["texto"])


def test_csv_with_a_title_line_counts_every_column():
    raw = b"Ventas por provincia\nprovincia,mes,valor\nAzuay,1,10\nGuayas,1,20,\n"
    result = tabular._parse_csv_bytes(raw, 20)
    assert result["headers"] == ["Ventas por provincia", "", ""]
    assert result["rows"][1] == ["Azuay", "1", "10"]


def test_a_huge_ods_gives_its_first_rows(monkeypatch):
    ns = (
        'xmlns:o="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:t="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
        'xmlns:x="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
    )
    name = '<t:table-cell o:value-type="string"><x:p>{}</x:p></t:table-cell>'
    number = '<t:table-cell o:value-type="float" o:value="1234"><x:p>1.234</x:p></t:table-cell>'
    header = f"<t:table-row>{name.format('canton')}{name.format('causas')}</t:table-row>"
    row = f"<t:table-row>{name.format('CUENCA')}{number}</t:table-row>"
    body = f'<t:table t:name="Hoja1">{header}{row * 50}</t:table>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("content.xml", f"<o:document-content {ns}>{body}</o:document-content>")
    monkeypatch.setattr(tabular, "_expanded_size", lambda raw: 10**12)
    monkeypatch.setattr(tabular, "_MAX_CONTAINER_UNCOMPRESSED_BYTES", 10**6)

    result = tabular._parse_ods_bytes(buf.getvalue(), 2, False)

    assert result["headers"] == ["canton", "causas"]
    assert result["rows"] == [["CUENCA", "1234"], ["CUENCA", "1234"]]
    assert result["sheet"] == "Hoja1"
    assert result["truncated"]
