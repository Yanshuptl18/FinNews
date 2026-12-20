"""Defensive URL validation and SSRF protection for external financial feeds.

Blocks localhost, private/loopback/link-local/reserved/multicast IP literals and
DNS-resolved addresses, non-HTTP(S) schemes, and unexpected ports.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

ALLOWED_SCHEMES = frozenset({"http", "https"})
ALLOWED_PORTS = frozenset({None, 80, 443})
BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
    }
)


class UnsafeUrlError(ValueError):
    """Raised when an external URL violates SSRF safety rules."""


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if an IP must never be contacted by FinNews."""
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_public_http_url(
    url: str,
    *,
    resolve_dns: bool = True,
) -> str:
    """Validate that a URL is a public HTTP(S) endpoint on port 80 or 443.

    When `resolve_dns=True`, resolves hostnames and rejects any endpoint that
    maps to a private, loopback, link-local (e.g. 169.254.169.254), reserved,
    unspecified, or multicast address.
    """
    cleaned = url.strip()
    if not cleaned:
        raise UnsafeUrlError("URL must not be empty.")
    if len(cleaned) > 2048:
        raise UnsafeUrlError("URL exceeds maximum allowed length (2048 chars).")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ALLOWED_SCHEMES:
        raise UnsafeUrlError(f"Unsupported URL scheme '{scheme}'. Only http/https are allowed.")
    if parsed.username is not None or parsed.password is not None:
        raise UnsafeUrlError("Embedded credentials in URLs are not allowed.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise UnsafeUrlError("URL is missing a valid hostname.")
    if hostname in BLOCKED_HOSTNAMES or hostname.endswith((".local", ".internal")):
        raise UnsafeUrlError(f"Hostname '{hostname}' is blocked for security reasons.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise UnsafeUrlError("URL contains an invalid port number.") from exc
    if port not in ALLOWED_PORTS:
        raise UnsafeUrlError(f"Port {port} is blocked; only standard ports 80 and 443 are allowed.")

    # Direct IP literal check (IPv4 and IPv6).
    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if _is_disallowed_ip(literal_ip):
            raise UnsafeUrlError(f"IP address '{literal_ip}' is non-public and blocked.")
        return cleaned

    if resolve_dns:
        try:
            addr_infos = socket.getaddrinfo(hostname, port or (443 if scheme == "https" else 80))
        except socket.gaierror as exc:
            raise UnsafeUrlError(f"Hostname '{hostname}' could not be resolved safely.") from exc
        if not addr_infos:
            raise UnsafeUrlError(f"Hostname '{hostname}' returned no IP addresses.")
        for info in addr_infos:
            raw_ip = info[4][0]
            try:
                resolved_ip = ipaddress.ip_address(raw_ip)
            except ValueError as exc:
                raise UnsafeUrlError(f"Invalid resolved address for '{hostname}'.") from exc
            if _is_disallowed_ip(resolved_ip):
                raise UnsafeUrlError(
                    f"Hostname '{hostname}' resolves to non-public address '{resolved_ip}'."
                )

    return cleaned
