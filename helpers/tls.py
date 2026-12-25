import os
import ssl
from pathlib import Path
from urllib.parse import urlparse

import certifi

# Portal domains known to ship an expired/broken cert. Keep this narrow so
# third-party resource hosts are never silently downgraded.
_INSECURE_TLS_HOST_SUFFIXES = (
    "datosabiertos.gob.ec",
    "datosabiertos.presidencia.gob.ec",
    "mercadodevalores.supercias.gob.ec",
)


def insecure_tls_enabled() -> bool:
    """Allow insecure TLS retry, opt-in only.

    datosabiertos.gob.ec's cert was expired 2026-07-28 through early August;
    this defaulted on during that window. Renewed 2026-08-07 (valid through
    2026-11-05), so the fallback now defaults off. mercadodevalores uses a
    separate *.supercias.gob.ec cert, valid 2026-08-19 through 2027-03-05
    (both checked live 2026-10-27). Set CKAN_INSECURE_TLS=1 if either
    breaks again before the code is updated.
    """
    raw = os.getenv("CKAN_INSECURE_TLS", "0").strip().lower()
    # Whitelist the opt-in: an empty value must not disable verification.
    return raw in {"1", "true", "yes", "on"}


def host_allows_insecure_tls(url: str) -> bool:
    """Return True only for government open-data hosts on the allowlist."""
    if not insecure_tls_enabled():
        return False
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return False
    return any(
        host == suffix or host.endswith("." + suffix) for suffix in _INSECURE_TLS_HOST_SUFFIXES
    )


def is_cert_verification_error(exc: BaseException) -> bool:
    """Walk an exception's cause/context chain for ssl.SSLCertVerificationError.

    httpx/httpcore re-wrap the raw ssl error as they propagate it, and only
    preserve it via __context__ (implicit chaining), not __cause__ — so both
    have to be checked to tell a real cert failure apart from other connect
    errors (DNS, refused connection, etc.) that must not be silently retried
    without verification.
    """
    seen: set[int] = set()
    stack: list[BaseException | None] = [exc]
    while stack:
        e = stack.pop()
        if e is None or id(e) in seen:
            continue
        seen.add(id(e))
        if isinstance(e, ssl.SSLCertVerificationError):
            return True
        stack.append(e.__cause__)
        stack.append(e.__context__)
    return False


def should_retry_insecure(exc: BaseException, url: str) -> bool:
    """True when a cert failure on an allowlisted host may be retried insecurely."""
    return host_allows_insecure_tls(url) and is_cert_verification_error(exc)


# Hosts whose server never sends its intermediate CA certificate in the TLS
# handshake -- a real server misconfiguration, not a broken/expired/
# self-signed leaf cert. certifi already trusts the root each of these
# chains up to ("Sectigo Public Server Authentication Root R46", confirmed
# live for all three below); only the intermediate is missing, so it's
# bundled locally (helpers/certs/sectigo_public_server_auth_intermediates.pem,
# both the DV R36 and OV R36 intermediates Sectigo issues under that root)
# and loaded alongside certifi's roots instead.
#
# This used to retry against ssl.create_default_context()'s OS trust store
# instead -- that worked on a developer's own Windows/macOS machine (which
# opportunistically fetches and caches a missing intermediate via the AIA
# extension during verification) but confirmed FAILING the same way on a
# clean GitHub Actions Linux runner 2026-09-02 (get_cenace_tablero smoke-test
# failure: OpenSSL/Linux does not do AIA chasing, and a fresh runner's
# ca-certificates package doesn't have this specific intermediate cached
# either). Bundling the intermediate explicitly is deterministic across
# platforms instead of depending on OS-specific, non-guaranteed behavior.
# Unlike _INSECURE_TLS_HOST_SUFFIXES, this keeps full certificate
# verification on -- not a security downgrade, so it isn't gated behind
# CKAN_INSECURE_TLS and is kept in its own list rather than merged with
# either existing one. censoecuador.gob.ec and superbancos.gob.ec use the DV
# and OV R36 intermediates respectively; cenace.gob.ec and eeq.com.ec use
# DV R36 too; evaluaciones.evaluacion.gob.ec (INEVAL) the OV R36, confirmed
# 2026-09-27. reportes.arconel.gob.ec is the same misconfiguration under a
# different CA: its leaf is issued by "GoGetSSL RSA DV CA" (chains to
# USERTrust RSA, in certifi), bundled separately in gogetssl_rsa_dv_ca.pem
# (fetched from the leaf's AIA URL 2026-09-25, valid to 2028-09-05).
# sipa.agricultura.gob.ec (SIPA) sends that same "GoGetSSL RSA DV CA" but its
# leaf is issued by "GoGetSSL RSA DV SSL CA 2", which no bundle held: bundled
# in gogetssl_rsa_dv_ssl_ca_2.pem (AIA URL
# http://crt.sectigo.com/GoGetSSLRSADVSSLCA2.crt, 2026-12-10, valid to
# 2035-08-19); the verified handshake against the live host passes with it.
_OS_TRUST_HOST_SUFFIXES = (
    "censoecuador.gob.ec",
    "superbancos.gob.ec",
    "cenace.gob.ec",
    "eeq.com.ec",
    "arconel.gob.ec",
    "evaluacion.gob.ec",
    # SIPA's 2026-12-03 smoke test reported a missing local issuer. Retry
    # with the bundled intermediates; the issuer still has to verify.
    "sipa.agricultura.gob.ec",
    # Confirmed 2026-12-12: informes.igepn.edu.ec serves only its leaf
    # (issuer Sectigo Public Server Authentication CA DV R36), and both
    # report search and PDF download work with the bundled intermediate.
    "informes.igepn.edu.ec",
)

_INTERMEDIATE_BUNDLE_PATH = (
    Path(__file__).parent / "certs" / "sectigo_public_server_auth_intermediates.pem"
)
_GOGETSSL_INTERMEDIATE_PATH = Path(__file__).parent / "certs" / "gogetssl_rsa_dv_ca.pem"
_GOGETSSL_SSL_CA2_PATH = Path(__file__).parent / "certs" / "gogetssl_rsa_dv_ssl_ca_2.pem"


def host_needs_os_trust_store(url: str) -> bool:
    """Return True only for hosts known to need the bundled intermediate CA
    instead of httpx's bundled certifi CAs alone (still fully verified
    either way). Name kept for backward compatibility even though the fix
    is no longer literally "the OS trust store" -- see the comment above
    _OS_TRUST_HOST_SUFFIXES."""
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return False
    return any(host == suffix or host.endswith("." + suffix) for suffix in _OS_TRUST_HOST_SUFFIXES)


def should_retry_with_os_trust(exc: BaseException, url: str) -> bool:
    """True when a cert failure on an allowlisted host may be retried with
    the bundled intermediate CA -- still fully verified, just a complete
    chain this time."""
    return host_needs_os_trust_store(url) and is_cert_verification_error(exc)


def os_trust_context() -> ssl.SSLContext:
    """Full certificate verification via certifi's CA roots plus the
    intermediate CA certificates these specific hosts fail to send
    themselves (see the comment above _OS_TRUST_HOST_SUFFIXES). Build fresh
    per use, same reasoning as legacy_cipher_context(): SSLContext isn't
    guaranteed safe to share across concurrent connections.
    """
    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.load_verify_locations(cafile=str(_INTERMEDIATE_BUNDLE_PATH))
    ctx.load_verify_locations(cafile=str(_GOGETSSL_INTERMEDIATE_PATH))
    ctx.load_verify_locations(cafile=str(_GOGETSSL_SSL_CA2_PATH))
    return ctx


# Hosts that fail the TLS handshake outright under OpenSSL 3's default
# SECLEVEL=2 (SSLV3_ALERT_HANDSHAKE_FAILURE) because they only offer legacy
# cipher suites — a different failure mode than an expired/invalid cert
# (should_retry_insecure, above). Verified against
# appscvsmovil.supercias.gob.ec: default httpx/OpenSSL settings fail the
# handshake before a certificate is ever presented; lowering the cipher
# security level to 1 connects fine and still verifies the certificate
# normally. Keep this list separate from _INSECURE_TLS_HOST_SUFFIXES — the
# two are not interchangeable and must not be merged into one allowlist.
# info.desarrollohumano.gob.ec (infoMIES) offers a 1024-bit DH key, which
# OpenSSL 3.5 (python:3.14-slim, the Render image) rejects at SECLEVEL=2 with
# DH_KEY_TOO_SMALL (checked 2026-10-24); SECLEVEL=1 connects and verifies.
_LEGACY_CIPHER_HOST_SUFFIXES = (
    "appscvsmovil.supercias.gob.ec",
    "info.desarrollohumano.gob.ec",
)


def host_needs_legacy_ciphers(url: str) -> bool:
    """Return True only for hosts known to require SECLEVEL=1 to negotiate TLS."""
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return False
    return any(
        host == suffix or host.endswith("." + suffix) for suffix in _LEGACY_CIPHER_HOST_SUFFIXES
    )


def legacy_cipher_context() -> ssl.SSLContext:
    """SSLContext accepting legacy cipher suites, for hosts with old TLS configs.

    Unlike the insecure-retry fallback above, this does not skip certificate
    verification — it only lowers OpenSSL's minimum cipher strength
    requirement (SECLEVEL) so the handshake with an old server config
    completes at all. Build fresh per use; ssl.SSLContext is not guaranteed
    safe to share/reuse across concurrent connections.
    """
    ctx = ssl.create_default_context()
    ctx.set_ciphers("DEFAULT@SECLEVEL=1")
    return ctx
