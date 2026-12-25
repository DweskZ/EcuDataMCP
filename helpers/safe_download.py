"""SSRF guard for downloading URLs sourced from external, untrusted metadata.

`preview_resource_data` downloads whatever URL a CKAN resource's `url` field
contains -- and that field is set by whoever published or last edited that
dataset on the portal, not by this codebase. A malicious or compromised
publisher account could point it at `http://localhost/...`, an RFC1918
address, a link-local address, or a cloud metadata endpoint
(`169.254.169.254`) and use this server as an SSRF proxy into whatever
network it's deployed on.

`assert_public_url` / `safe_stream` below must be used for any download
whose URL comes from such external metadata. Hardcoded, first-party URLs
defined as module constants elsewhere in this codebase (e.g. Supercías'
own export endpoints) don't need this: they're not attacker-influenceable,
so there's no boundary to guard.

What this does and doesn't cover: this validates the initial URL and every
redirect hop (`follow_redirects=True` alone would happily follow a public
URL's redirect to an internal address), which blocks the straightforward
cases. The connection itself is guarded too: `_PublicOnlyBackend` resolves the
host once, rejects it unless every address is public, and connects to one of
those same addresses, so a name that answers with a public IP at validation
and a private one a moment later (DNS rebinding) gets nowhere. When a proxy
carries the request, the proxy resolves the name, and only the first check
applies.

`iter_body` reads a response without letting a small compressed body expand
past what the caller has agreed to hold.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import zlib
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from typing import Any

import httpcore
import httpx

_ALLOWED_SCHEMES = {"http", "https"}
_MAX_REDIRECTS = 5


class UnsafeUrlError(ValueError):
    """A URL was rejected by the SSRF guard: bad scheme, unresolvable host,
    a non-public target IP, or too many redirects."""


_NAT64 = ipaddress.ip_network("64:ff9b::/96")
# Global by registry, but only reachable from inside an Azure network.
_AZURE_HOST = ipaddress.ip_address("168.63.129.16")


def _is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip in _NAT64 or ip.is_site_local:
            return False
    if ip == _AZURE_HOST:
        return False
    # is_global also excludes shared address space (100.64.0.0/10, used by
    # carrier NAT and tailnets), which the individual is_* flags let through.
    return ip.is_global and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def assert_public_url(url: str) -> None:
    """Raise UnsafeUrlError unless `url` is http(s) and resolves only to public IPs."""
    try:
        parsed = httpx.URL(url)
    except httpx.InvalidURL as exc:
        raise UnsafeUrlError(f"URL no válida: {exc}") from exc
    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise UnsafeUrlError(f"Esquema de URL no permitido: {parsed.scheme!r}")
    # raw_host is the name httpx connects to. urllib encodes some international
    # names differently ("faß" as "fass"), so it could check another host.
    host = parsed.raw_host.decode("ascii")
    if not host:
        raise UnsafeUrlError("URL sin host")
    _public_addresses(host)


def _public_addresses(host: str, port: int | None = None) -> list[str]:
    """The addresses of `host`, IPv4 first; UnsafeUrlError if any is not public."""
    try:
        addr_infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise UnsafeUrlError(f"No se pudo resolver el host: {host}") from exc
    if not addr_infos:
        raise UnsafeUrlError(f"El host no resolvió a ninguna IP: {host}")

    ips = {ipaddress.ip_address(info[4][0]): None for info in addr_infos}
    for ip in ips:
        if not _is_public_ip(ip):
            raise UnsafeUrlError(
                f"El host '{host}' resuelve a una IP no pública ({ip}); descarga rechazada"
            )
    return [str(ip) for ip in sorted(ips, key=lambda ip: ip.version)]


class _PublicOnlyBackend(httpcore.AsyncNetworkBackend):
    """Opens connections only to addresses it has just checked."""

    def __init__(self, inner: httpcore.AsyncNetworkBackend) -> None:
        self._inner = inner

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        addresses = await asyncio.to_thread(_public_addresses, host, port)
        # TLS still verifies the certificate against the host name: httpcore
        # takes it from the request, not from the address connected to.
        for address in addresses[:-1]:
            try:
                return await self._inner.connect_tcp(
                    address, port, timeout, local_address, socket_options
                )
            except (httpcore.ConnectError, httpcore.ConnectTimeout):
                continue
        return await self._inner.connect_tcp(
            addresses[-1], port, timeout, local_address, socket_options
        )

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise UnsafeUrlError("Conexión a un socket local rechazada")

    async def sleep(self, seconds: float) -> None:
        await self._inner.sleep(seconds)


def _guard_connections(session: httpx.AsyncClient) -> None:
    """Make the session's direct connections go through _PublicOnlyBackend.

    httpx has no public setting for this. Passing a custom transport instead
    would turn off the proxies httpx reads from the environment. Proxied
    requests use other transports, which stay as they are.
    """
    transport = getattr(session, "_transport", None)
    if not isinstance(transport, httpx.AsyncHTTPTransport):
        return
    pool = transport._pool
    if not isinstance(pool._network_backend, _PublicOnlyBackend):
        pool._network_backend = _PublicOnlyBackend(pool._network_backend)


@asynccontextmanager
async def safe_stream(
    session: httpx.AsyncClient,
    url: str,
    max_redirects: int = _MAX_REDIRECTS,
    **kwargs: Any,
) -> AsyncIterator[httpx.Response]:
    """Drop-in replacement for `session.stream("GET", url)` that validates
    the URL and every redirect hop before following it.

    Usage matches session.stream() exactly (extra kwargs, e.g. `timeout`,
    are forwarded as-is; `follow_redirects` is not accepted since this
    function owns redirect handling itself):
        async with safe_stream(session, url, timeout=30.0) as resp:
            async for chunk in resp.aiter_bytes(): ...
    """
    _guard_connections(session)
    current = url
    for hop in range(max_redirects + 1):
        # getaddrinfo blocks; a slow resolver must not freeze other requests.
        await asyncio.to_thread(assert_public_url, current)
        async with session.stream("GET", current, follow_redirects=False, **kwargs) as resp:
            if resp.is_redirect:
                if hop == max_redirects:
                    raise UnsafeUrlError(f"Demasiadas redirecciones (más de {max_redirects})")
                location = resp.headers.get("location")
                if not location:
                    raise UnsafeUrlError("Redirect sin header Location")
                current = str(httpx.URL(current).join(location))
                continue
            yield resp
            return


_CODINGS = {"gzip", "x-gzip", "deflate", "br", "zstd", "compress", "x-compress"}


async def iter_body(resp: httpx.Response, chunk_size: int = 64 * 1024) -> AsyncIterator[bytes]:
    """Like `resp.aiter_bytes()`, but no piece is ever larger than `chunk_size`.

    httpx decompresses each network chunk whole and applies every encoding the
    server names, so under 1 KB can become hundreds of MB before a caller
    counting bytes sees any of it. Here a compressed body comes out in small
    pieces, the caller stops at its own limit, and stacked encodings are refused.
    """
    encodings = [
        name
        for part in resp.headers.get("content-encoding", "").lower().split(",")
        # Some servers put a charset here ("UTF-8", "none"): the body is as is.
        if (name := part.strip()) in _CODINGS
    ]
    if not encodings:
        async for chunk in resp.aiter_raw(chunk_size):
            yield chunk
        return
    if len(encodings) > 1 or encodings[0] not in {"gzip", "x-gzip", "deflate"}:
        raise ValueError(f"Compresión no admitida en la respuesta: {', '.join(encodings)}")

    # 47: gzip or zlib, whichever the header says.
    inflater = zlib.decompressobj(47)
    first = True
    try:
        async for data in resp.aiter_raw(chunk_size):
            while data:
                try:
                    piece = inflater.decompress(data, chunk_size)
                except zlib.error:
                    # Some servers send "deflate" without the zlib header.
                    if not first or encodings[0] != "deflate":
                        raise
                    inflater = zlib.decompressobj(-zlib.MAX_WBITS)
                    piece = inflater.decompress(data, chunk_size)
                first = False
                if piece:
                    yield piece
                data = inflater.unconsumed_tail
        if tail := inflater.flush():
            yield tail
    except zlib.error as exc:
        raise httpx.DecodingError(str(exc), request=resp.request) from exc
