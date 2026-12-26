import ast
import io
import shutil
import subprocess
import sys
import zipfile

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import tools.get_download_script as module
from helpers.sources import ckan_client
from tools.get_download_script import (
    build_python_script,
    build_r_script,
    register_get_download_script_tool,
)

ZIP_URL = "https://appscvsmovil.supercias.gob.ec/portal/balances_2014_2.zip"


def _make_tool():
    mcp = MCPServer("test")
    register_get_download_script_tool(mcp)
    return mcp._tool_manager.get_tool("get_download_script").fn


def _mock_zip(monkeypatch, names, total=40_000_000):
    calls = []

    async def fake_list(url, session=None):
        calls.append(url)
        return {
            "url": url,
            "total_size_bytes": total,
            "total_entries": len(names),
            "members": [
                {
                    "name": n,
                    "uncompressed_size": 82_000_000,
                    "compressed_size": 1,
                    "compression": "deflate",
                    "is_dir": n.endswith("/"),
                }
                for n in names
            ],
        }

    monkeypatch.setattr(module, "list_zip_contents", fake_list)
    return calls


def _mock_headers(monkeypatch, headers):
    async def fake_probe(url):
        return httpx.Headers(headers) if headers is not None else None

    monkeypatch.setattr(module, "probe_headers", fake_probe)


async def test_zip_picks_csv_over_readme_and_builds_r_script(monkeypatch):
    _mock_zip(monkeypatch, ["LEEME.txt", "balances_2014_2.csv"])
    tool = _make_tool()

    result = await tool(url=ZIP_URL, format="json")
    data = result.structured_content

    assert data["member"] == "balances_2014_2.csv"
    assert data["size_bytes"] == 40_000_000
    assert data["total_members"] == 2
    script = data["script"]
    assert 'download.file(file_url, file_path, mode = "wb")' in script
    assert "unzip(file_path, files = member, exdir = extract_dir)" in script
    assert "file.remove(file_path)" in script
    assert "balances_2014_2 <- text_data" in script
    assert "delim = file_delim," in script
    assert "options(timeout = 3600)" in script


async def test_python_script_is_valid_python(monkeypatch):
    _mock_zip(monkeypatch, ["balances_2014_2.csv"])
    tool = _make_tool()

    result = await tool(url=ZIP_URL, language="python", format="json")
    script = result.structured_content["script"]

    ast.parse(script)
    assert "archive.extract(member, extract_dir)" in script
    assert "pl.read_csv(" in script
    assert "file_path.unlink()" in script


async def test_member_not_in_zip_is_refused(monkeypatch):
    _mock_zip(monkeypatch, ["a.csv"])
    tool = _make_tool()

    with pytest.raises(ToolError, match="no está en el .zip"):
        await tool(url=ZIP_URL, member="b.csv")


async def test_zip_listing_failure_still_returns_a_script(monkeypatch):
    async def failing_list(url, session=None):
        raise ValueError("El servidor no admite HTTP Range")

    monkeypatch.setattr(module, "list_zip_contents", failing_list)
    _mock_headers(monkeypatch, {"content-length": "123456"})
    tool = _make_tool()

    result = await tool(url=ZIP_URL, format="json")
    data = result.structured_content

    assert data["listing_error"] == "El servidor no admite HTTP Range"
    assert data["size_bytes"] == 123456
    assert "unzip(file_path, exdir = extract_dir)" in data["script"]


async def test_resource_id_uses_ckan_url_and_direct_csv(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://datos.gob.ec/files/ventas.csv", "format": "CSV"}

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    _mock_headers(monkeypatch, {"content-length": "9000000"})
    tool = _make_tool()

    result = await tool(resource_id="abc", format="json")
    data = result.structured_content

    assert data["is_zip"] is False
    assert data["size_bytes"] == 9_000_000
    assert "unzip" not in data["script"]
    assert "ventas <- text_data" in data["script"]


async def test_extensionless_url_uses_content_type(monkeypatch):
    calls = _mock_zip(monkeypatch, ["datos.csv"])
    _mock_headers(monkeypatch, {"content-type": "application/zip"})
    tool = _make_tool()

    result = await tool(url="https://x.gob.ec/descargar?id=7", format="json")
    data = result.structured_content

    assert calls == ["https://x.gob.ec/descargar?id=7"]
    assert data["file_name"] == "descargar.zip"
    assert data["member"] == "datos.csv"


async def test_needs_exactly_one_of_url_or_resource_id():
    tool = _make_tool()
    with pytest.raises(ToolError):
        await tool()
    with pytest.raises(ToolError):
        await tool(url=ZIP_URL, resource_id="abc")


async def test_text_output_carries_the_script(monkeypatch):
    _mock_zip(monkeypatch, ["balances_2014_2.csv"])
    tool = _make_tool()

    result = await tool(url=ZIP_URL)
    text = result.content[0].text

    assert "```r" in text
    assert "<- se lee" in text


def test_names_with_quotes_are_escaped():
    script = build_python_script('https://x/a"b.zip', 'a"b.zip', ".zip", 'año "1".csv', None)
    ast.parse(script)
    assert "año" in script


def test_spreadsheet_and_other_files():
    r_sheet = build_r_script("https://x/r.xlsx", "r.xlsx", ".xlsx", None, 10)
    assert "library(readxl)" in r_sheet
    assert "r <- read_excel(file_path)" in r_sheet

    r_pdf = build_r_script("https://x/informe.pdf", "informe.pdf", ".pdf", None, 10)
    assert "read_" not in r_pdf
    assert "download.file" in r_pdf

    py_digit = build_python_script("https://x/2014.csv", "2014.csv", ".csv", None, 10)
    ast.parse(py_digit)
    assert "datos_2014 = text_data" in py_digit


async def test_encoded_newline_in_url_cannot_inject_code(monkeypatch):
    _mock_headers(monkeypatch, {"content-length": "10"})
    tool = _make_tool()
    url = "https://x.gob.ec/files/a%0Aimport%20os%0A%23.csv"

    for language in ("r", "python"):
        result = await tool(url=url, language=language, format="json")
        data = result.structured_content
        assert "\n" not in data["file_name"]
        code_lines = [ln for ln in data["script"].splitlines() if not ln.startswith("#")]
        assert not any(ln.startswith("import os") for ln in code_lines)
    ast.parse(data["script"])


async def test_encoded_slash_cannot_leave_data_raw(monkeypatch):
    _mock_headers(monkeypatch, {"content-length": "10"})
    tool = _make_tool()

    result = await tool(url="https://x.gob.ec/f/..%2F..%2F.Rprofile", format="json")
    file_name = result.structured_content["file_name"]

    assert "/" not in file_name
    assert ".." not in file_name


def test_comment_text_drops_line_breaks():
    lines = module._header("#", "a\rb c", "https://x/\nd", None)
    assert all(ln.startswith("#") or ln == "" for ln in lines)


async def test_declared_csv_format_without_extension_is_read(monkeypatch):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://datos.gob.ec/dataset/x/download", "format": "CSV"}

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    _mock_headers(monkeypatch, {"content-length": "9000000"})
    tool = _make_tool()

    result = await tool(resource_id="abc", format="json")
    data = result.structured_content

    assert data["file_name"] == "download.csv"
    assert "download <- text_data" in data["script"]


async def test_member_outside_extract_dir_is_refused_or_skipped(monkeypatch):
    _mock_zip(monkeypatch, ["../evil.csv", "datos.csv"])
    tool = _make_tool()

    result = await tool(url=ZIP_URL, format="json")
    assert result.structured_content["member"] == "datos.csv"

    with pytest.raises(ToolError, match="fuera de la carpeta"):
        await tool(url=ZIP_URL, member="../evil.csv")


async def test_member_on_a_non_zip_is_refused(monkeypatch):
    _mock_headers(monkeypatch, {"content-length": "10"})
    tool = _make_tool()

    with pytest.raises(ToolError, match="solo aplica"):
        await tool(url="https://x.gob.ec/ventas.csv", member="a.csv")


def test_reserved_words_get_a_prefix():
    py_script = build_python_script("https://x/class.csv", "class.csv", ".csv", None, 10)
    ast.parse(py_script)
    assert "datos_class = text_data" in py_script

    r_script = build_r_script("https://x/if.csv", "if.csv", ".csv", None, 10)
    assert "datos_if <- text_data" in r_script


def test_python_reads_text_without_sniffer():
    script = build_python_script("https://x/v.csv", "v.csv", ".csv", None, 10)
    assert "Sniffer" not in script
    assert 'errors="replace"' in script
    assert "key=header_line.count" in script


def test_csv_scripts_read_text_first_and_convert_only_clear_notations():
    # Run in real R: readr's guess read "12,5" as 125 and "7.760,2" as 7.7602.
    r_script = build_r_script("https://x/v.csv", "v.csv", ".csv", None, 10)
    assert "col_types = cols(.default = col_character())" in r_script
    assert '"ambigua"' in r_script and "warning(" in r_script
    assert 'sub(",", ".", gsub(".", "", x, fixed = TRUE), fixed = TRUE)' in r_script

    py_script = build_python_script("https://x/v.csv", "v.csv", ".csv", None, 10)
    ast.parse(py_script)
    assert "infer_schema=False" in py_script
    assert "def number_notation(values):" in py_script


_NOTATION_CSV = (
    "Cod;Valor;Miles;Amb;Punto\n0101;12,5;7.760,2;1.250;12.5\n0102;3,75;980,5;980;-0.180\n"
)


_needs_readr = pytest.mark.skipif(
    shutil.which("Rscript") is None
    or subprocess.run(
        ["Rscript", "-e", "library(readr)"], check=False, capture_output=True
    ).returncode
    != 0,
    reason="needs R with readr",
)


@_needs_readr
def test_generated_r_keeps_decimal_commas(tmp_path):
    source = tmp_path / "origen.csv"
    source.write_text(_NOTATION_CSV, encoding="utf-8")
    script = build_r_script(source.as_uri(), "v.csv", ".csv", None, 1)
    script += (
        "\ncat(v$Valor, v$Miles, v$Punto, sep = ' ')\ncat('|', class(v$Amb), v$Amb, v$Cod[1])\n"
    )
    (tmp_path / "s.R").write_text(script, encoding="utf-8")

    run = subprocess.run(
        ["Rscript", "s.R"], check=False, cwd=tmp_path, capture_output=True, text=True
    )

    assert run.returncode == 0, run.stderr
    assert run.stdout.endswith("12.5 3.75 7760.2 980.5 12.5 -0.18| character 1.250 980 0101")
    assert "Amb" in run.stderr


@pytest.mark.parametrize(
    ("headers", "declared"),
    [({"content-type": "application/gzip", "content-length": "9"}, ""), ({}, "ZIP")],
)
async def test_tar_gz_is_not_unzipped(monkeypatch, headers, declared):
    async def fake_get_resource(resource_id, source="nacional", session=None):
        return {"url": "https://x.gob.ec/datos.tar.gz", "format": declared}

    monkeypatch.setattr(ckan_client, "get_resource", fake_get_resource)
    _mock_headers(monkeypatch, headers)

    data = (await _make_tool()(resource_id="abc", format="json")).structured_content

    assert data["file_name"] == "datos.tar.gz"
    assert "unzip(" not in data["script"]


@_needs_readr
@pytest.mark.parametrize("encoding", ["utf-8", "cp1252", "utf-16"])
def test_generated_r_keeps_accents_that_start_after_line_10000(tmp_path, encoding):
    # guess_encoding() reads 10,000 lines and answers "ASCII" for this file.
    source = tmp_path / "origen.csv"
    rows = "".join(f"0{i};nombre\n" for i in range(12_000))
    source.write_bytes(f"cod;nombre\n{rows}0101;Peñafiel Ñandú\n".encode(encoding))
    script = build_r_script(source.as_uri(), "v.csv", ".csv", None, 1)
    script += '\nwriteLines(enc2utf8(unlist(tail(v, 1))), "salida.txt", useBytes = TRUE)\n'
    (tmp_path / "s.R").write_text(script, encoding="utf-8")

    run = subprocess.run(["Rscript", "s.R"], check=False, cwd=tmp_path, capture_output=True)

    assert run.returncode == 0, run.stderr
    salida = (tmp_path / "salida.txt").read_text(encoding="utf-8")
    assert salida.split("\n")[:2] == ["0101", "Peñafiel Ñandú"]


def test_scripts_keep_codes_with_leading_zeros_as_text():
    r_script = build_r_script("https://x/v.csv", "v.csv", ".csv", None, 10)
    py_script = build_python_script("https://x/v.csv", "v.csv", ".csv", None, 10)

    assert 'if (any(grepl("^-?0[0-9]+$", values))) return("codigo")' in r_script
    assert 'if values.str.contains(r"^-?0[0-9]+$").any():\n        return "codigo"' in py_script


def test_generated_python_keeps_leading_zeros(tmp_path):
    pytest.importorskip("polars")
    source = tmp_path / "origen.csv"
    source.write_text(
        "cod;ruc;valor;n\n01;0190000000001;12,5;10\n12;1790000000001;1.250,75;0\n",
        encoding="utf-8",
    )
    script = build_python_script(source.as_uri(), "v.csv", ".csv", None, 1)
    (tmp_path / "s.py").write_text(script + "\nprint(v.rows())\n", encoding="utf-8")

    run = subprocess.run(
        [sys.executable, "s.py"], check=False, cwd=tmp_path, capture_output=True, text=True
    )

    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == (
        "[('01', '0190000000001', 12.5, 10), ('12', '1790000000001', 1250.75, 0)]"
    )


def _zip_with_member(name: str, encoding: str) -> bytes:
    """A .zip whose member name is written in cp850, or in UTF-8 with its flag."""
    buf = io.BytesIO()
    stored = name if encoding == "utf-8" else name.encode("cp850").decode("latin-1")
    placeholder = "".join(c if c.isascii() else "~" for c in stored)
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("otro.pdf", b"otro")
        archive.writestr(name if encoding == "utf-8" else placeholder, b"contenido")
    if encoding == "utf-8":
        return buf.getvalue()
    return buf.getvalue().replace(placeholder.encode(), name.encode("cp850"))


@pytest.mark.parametrize("encoding", ["utf-8", "cp850"])
@pytest.mark.parametrize("member", ["RÍOS/mapa.pdf", "región/año.pdf"])
@pytest.mark.parametrize(
    "language",
    [
        "python",
        pytest.param(
            "r", marks=pytest.mark.skipif(shutil.which("Rscript") is None, reason="needs R")
        ),
    ],
)
def test_generated_scripts_extract_accented_members(tmp_path, language, member, encoding):
    source = tmp_path / "origen.zip"
    source.write_bytes(_zip_with_member(member, encoding))
    if language == "r":
        script = build_r_script(source.as_uri(), "a.zip", ".zip", member, 1)
        command = ["Rscript", "s.txt"]
    else:
        script = build_python_script(source.as_uri(), "a.zip", ".zip", member, 1)
        command = [sys.executable, "s.txt"]
    (tmp_path / "s.txt").write_text(script, encoding="utf-8")

    run = subprocess.run(command, check=False, cwd=tmp_path, capture_output=True)

    assert run.returncode == 0, run.stderr
    assert (tmp_path / "data/raw/a" / member).read_bytes() == b"contenido"
    assert not (tmp_path / "data/raw/a.zip").exists()


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="needs R")
def test_generated_r_keeps_the_zip_when_the_member_is_missing(tmp_path):
    source = tmp_path / "origen.zip"
    source.write_bytes(_zip_with_member("otra.pdf", "utf-8"))
    script = build_r_script(source.as_uri(), "a.zip", ".zip", "mapa.pdf", 1)
    (tmp_path / "s.R").write_text(script, encoding="utf-8")

    subprocess.run(["Rscript", "s.R"], check=False, cwd=tmp_path, capture_output=True)

    assert (tmp_path / "data/raw/a.zip").exists()
