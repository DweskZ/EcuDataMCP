import asyncio
import gzip
import ipaddress
import socket
import zlib

import httpcore
import httpx
import pytest

from helpers import download
from helpers.safe_download import (
    UnsafeUrlError,
    _is_public_ip,
    assert_public_url,
    iter_body,
    safe_stream,
)


def _fake_getaddrinfo(ip: str):
    def _inner(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]

    return _inner


def _fake_getaddrinfo6(ip: str):
    def _inner(host, port, *args, **kwargs):
        return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", (ip, 0, 0, 0))]

    return _inner


def test_assert_public_url_accepts_public_ip(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
    assert_public_url("https://example.com/file.csv")  # must not raise


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",  # loopback
        "10.0.0.5",  # RFC1918 private
        "192.168.1.1",  # RFC1918 private
        "172.16.0.1",  # RFC1918 private
        "169.254.169.254",  # link-local / cloud metadata endpoint
        "224.0.0.1",  # multicast
        "0.0.0.0",  # unspecified
    ],
)
def test_assert_public_url_rejects_non_public_ips(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo(ip))
    with pytest.raises(UnsafeUrlError):
        assert_public_url("https://attacker-controlled.example/x")


def test_assert_public_url_rejects_bad_scheme():
    with pytest.raises(UnsafeUrlError, match="Esquema"):
        assert_public_url("file:///etc/passwd")


def test_assert_public_url_rejects_unresolvable_host(monkeypatch):
    def _raise(*args, **kwargs):
        raise socket.gaierror("no such host")

    monkeypatch.setattr(socket, "getaddrinfo", _raise)
    with pytest.raises(UnsafeUrlError, match="resolver"):
        assert_public_url("https://this-does-not-resolve.invalid/x")


async def test_safe_stream_follows_redirect_to_public_host(monkeypatch, httpx_mock):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
    httpx_mock.add_response(
        url="https://example.com/redirect",
        status_code=302,
        headers={"location": "https://example.com/final"},
    )
    httpx_mock.add_response(url="https://example.com/final", content=b"hola")

    async with (
        httpx.AsyncClient() as session,
        safe_stream(session, "https://example.com/redirect") as resp,
    ):
        body = await resp.aread()
    assert body == b"hola"


async def test_safe_stream_rejects_redirect_to_private_ip(monkeypatch, httpx_mock):
    # First hop resolves publicly; the redirect target resolves privately.
    calls = {"n": 0}

    def getaddrinfo(host, port, *args, **kwargs):
        calls["n"] += 1
        ip = "93.184.216.34" if calls["n"] == 1 else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    httpx_mock.add_response(
        url="https://example.com/redirect",
        status_code=302,
        headers={"location": "http://internal.example/secret"},
    )

    async with httpx.AsyncClient() as session:
        with pytest.raises(UnsafeUrlError):
            async with safe_stream(session, "https://example.com/redirect") as resp:
                await resp.aread()


async def test_safe_stream_caps_redirect_count(monkeypatch, httpx_mock):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
    # max_redirects=3 below means hops 0-3 get requested (the 4th hop's
    # response, still a redirect, is where the cap kicks in) -- hop4+ must
    # never be requested, so only registering up to hop3 doubles as a
    # regression guard against following one hop too many.
    for i in range(4):
        httpx_mock.add_response(
            url=f"https://example.com/hop{i}",
            status_code=302,
            headers={"location": f"https://example.com/hop{i + 1}"},
        )

    async with httpx.AsyncClient() as session:
        with pytest.raises(UnsafeUrlError, match="redirecciones"):
            async with safe_stream(session, "https://example.com/hop0", max_redirects=3) as resp:
                await resp.aread()


@pytest.mark.parametrize(
    "ip",
    [
        "::1",  # IPv6 loopback
        "::ffff:10.0.0.1",  # IPv4-mapped RFC1918 address
        "::ffff:127.0.0.1",  # IPv4-mapped loopback
        "64:ff9b::a00:1",  # NAT64 well-known prefix wrapping 10.0.0.1
        "fe80::1",  # link-local
        "fc00::1",  # unique local (private)
        "::",  # unspecified
    ],
)
def test_assert_public_url_rejects_non_public_ipv6(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo6(ip))
    assert not _is_public_ip(ipaddress.ip_address(ip))
    with pytest.raises(UnsafeUrlError):
        assert_public_url("https://attacker-controlled.example/x")


def test_assert_public_url_accepts_public_ipv6(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo6("2606:4700::1111"))
    assert _is_public_ip(ipaddress.ip_address("2606:4700::1111"))
    assert _is_public_ip(ipaddress.ip_address("::ffff:93.184.216.34"))
    assert_public_url("https://example.com/file.csv")  # must not raise


@pytest.mark.parametrize(
    ("ip", "public"),
    [
        ("93.184.216.34", True),
        ("100.64.0.1", False),  # CGNAT / tailnet
        ("10.0.0.1", False),
        ("64:ff9b::808:808", False),  # NAT64
        ("::ffff:127.0.0.1", False),
    ],
)
def test_is_public_ip(ip, public):
    assert _is_public_ip(ipaddress.ip_address(ip)) is public


# -- the connection itself ---------------------------------------------


@pytest.mark.parametrize("ip", ["168.63.129.16", "fec0::1"])
def test_assert_public_url_rejects_infrastructure_addresses(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo(ip))
    with pytest.raises(UnsafeUrlError):
        assert_public_url("https://attacker-controlled.example/x")


def test_assert_public_url_checks_the_name_httpx_connects_to(monkeypatch):
    seen = []

    def getaddrinfo(host, *args, **kwargs):
        seen.append(host)
        return _fake_getaddrinfo("93.184.216.34")(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    assert_public_url("http://faß.example/x")
    assert seen == ["xn--fa-hia.example"]


class _RecordingBackend(httpcore.AsyncNetworkBackend):
    def __init__(self, failing=()):
        self.hosts = []
        self.failing = failing

    async def connect_tcp(self, host, port, *args, **kwargs):
        self.hosts.append(host)
        if host in self.failing:
            raise httpcore.ConnectError("caído")
        return httpcore.AsyncMockStream([b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\nhola"])


def _direct_session(backend):
    session = httpx.AsyncClient(trust_env=False)
    session._transport._pool._network_backend = backend
    return session


async def test_safe_stream_connects_to_the_address_it_checked(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
    backend = _RecordingBackend()
    async with (
        _direct_session(backend) as session,
        safe_stream(session, "http://example.com/x") as resp,
    ):
        assert await resp.aread() == b"hola"
    assert backend.hosts == ["93.184.216.34"]


async def test_safe_stream_rejects_dns_rebinding(monkeypatch):
    # Public when the URL is checked, loopback when the connection is opened.
    answers = iter(["93.184.216.34", "127.0.0.1"])
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: _fake_getaddrinfo(next(answers))(*a, **k)
    )
    backend = _RecordingBackend()
    async with _direct_session(backend) as session:
        with pytest.raises(UnsafeUrlError):
            async with safe_stream(session, "http://rebind.example/x") as resp:
                await resp.aread()
    assert backend.hosts == []


async def test_safe_stream_tries_the_next_address(monkeypatch):
    def getaddrinfo(host, port, *args, **kwargs):
        return [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2606:4700::1", 0, 0, 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    backend = _RecordingBackend(failing={"93.184.216.34"})
    async with (
        _direct_session(backend) as session,
        safe_stream(session, "http://example.com/x") as resp,
    ):
        assert await resp.aread() == b"hola"
    assert backend.hosts == ["93.184.216.34", "2606:4700::1"]


# -- iter_body ---------------------------------------------------------


class _Raw(httpx.AsyncByteStream):
    def __init__(self, *chunks):
        self.chunks = chunks

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk


def _response(encoding, *chunks):
    headers = {"content-encoding": encoding} if encoding else {}
    request = httpx.Request("GET", "https://example.com/x")
    return httpx.Response(200, headers=headers, stream=_Raw(*chunks), request=request)


def _raw_deflate(data):
    packer = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    return packer.compress(data) + packer.flush()


@pytest.mark.parametrize(
    ("encoding", "pack"),
    [
        ("", bytes),
        ("identity", bytes),
        ("gzip", gzip.compress),
        ("deflate", zlib.compress),
        ("deflate", _raw_deflate),
    ],
)
async def test_iter_body_decodes(encoding, pack):
    data = b"provincia;total\n" * 20_000
    packed = pack(data)
    chunks = [packed[i : i + 700] for i in range(0, len(packed), 700)]
    assert b"".join([c async for c in iter_body(_response(encoding, *chunks))]) == data


async def test_iter_body_keeps_a_compression_bomb_in_small_pieces():
    bomb = gzip.compress(b"\0" * 50_000_000)
    seen = 0
    async for piece in iter_body(_response("gzip", bomb)):
        assert len(piece) <= 64 * 1024
        seen += len(piece)
        if seen > 1_000_000:
            break
    assert seen < 1_100_000


async def test_iter_body_refuses_stacked_encodings_and_bad_data():
    with pytest.raises(ValueError, match="Compresión"):
        [c async for c in iter_body(_response("gzip, gzip", b"x"))]
    with pytest.raises(httpx.DecodingError):
        [c async for c in iter_body(_response("gzip", b"no es gzip"))]


async def test_a_dripping_download_has_a_total_deadline(monkeypatch, httpx_mock):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo("93.184.216.34"))
    monkeypatch.setattr(download, "_DEADLINE_BASE_SECONDS", 0.05)

    class Drip(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:
                yield b"x"
                await asyncio.sleep(0.01)

    httpx_mock.add_response(stream=Drip())
    with pytest.raises(httpx.ReadTimeout):
        await download.download_bytes("https://example.com/lento", max_bytes=1000)


@pytest.mark.parametrize("header", ["UTF-8", "none", "binary"])
async def test_a_charset_sent_as_content_encoding_is_ignored(header):
    resp = httpx.Response(200, headers={"content-encoding": header}, stream=_Wire(b"a;b\n"))
    assert b"".join([chunk async for chunk in iter_body(resp)]) == b"a;b\n"


class _Wire(httpx.AsyncByteStream):
    def __init__(self, body: bytes) -> None:
        self.body = body

    async def __aiter__(self):
        yield self.body
