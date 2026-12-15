"""URL shape and public-address policy for every Organic Discovery fetch.

The address ranges, the blocked metadata hostnames and the authority-confusion
rules are adapted from scripts/url_safety.py in AgriciDaniel/claude-seo v3.0.0
(MIT License, https://github.com/AgriciDaniel/claude-seo). This version is
standard library only and has no local-target or proxy allowlist.

od_fetch.py resolves a host once, checks every returned address here, and
then connects to that exact address, so a second DNS answer cannot swap a
public address for a private one (DNS rebinding).
"""
from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse

# Refused before DNS. Cloud metadata names are the usual SSRF target.
BLOCKED_HOSTNAMES = frozenset({
    "localhost",
    "ip6-localhost",
    "ip6-loopback",
    "metadata",
    "metadata.google.internal",
    "metadata.goog",
    "metadata.azure.com",
    "metadata.ec2.internal",
    "metadata.oraclecloud.com",
})
BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")

# RFC 6598 carrier-grade NAT space. Alibaba metadata and Tailscale live here.
_SHARED_V4 = ipaddress.ip_network("100.64.0.0/10")
# Spelled out because the ipaddress flags differ between Python releases.
_UNSAFE_V6 = tuple(ipaddress.ip_network(net) for net in (
    "::/96",           # IPv4-compatible, holds :: and ::1
    "64:ff9b::/96",    # NAT64 well-known prefix
    "64:ff9b:1::/48",  # NAT64 local-use prefix
    "2001::/32",       # Teredo
    "2001:10::/28",    # ORCHID
    "2001:20::/28",    # ORCHIDv2
    "2001:db8::/32",   # documentation
    "2002::/16",       # 6to4
    "3fff::/20",       # documentation
    "fc00::/7",        # unique local
    "fe80::/10",       # link local
    "fec0::/10",       # site local
    "ff00::/8",        # multicast
))
# 127.1, 0x7f.0.0.1, 2130706433 and similar forms that inet_aton accepts.
_NUMERIC_HOST_RE = re.compile(r"^(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+)){0,3}$", re.IGNORECASE)
_AUTHORITY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://([^/?#]*)")


class UnsafeURL(ValueError):
    """The URL or one of its addresses is not a public web target."""


def is_public_ip(value: str) -> bool:
    """True only for a public unicast address."""
    if "%" in value:  # a zone id only means something on this machine
        return False
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif any(ip in net for net in _UNSAFE_V6):
            return False
    if ip.version == 4 and ip in _SHARED_V4:
        return False
    return ip.is_global and not any((
        ip.is_private, ip.is_loopback, ip.is_link_local,
        ip.is_multicast, ip.is_reserved, ip.is_unspecified,
    ))


def canonical_host(hostname: str) -> str:
    """Lowercase the host and turn obfuscated IPv4 forms into dotted quads."""
    host = hostname.strip().rstrip(".").lower()
    if _NUMERIC_HOST_RE.match(host):
        try:
            return socket.inet_ntoa(socket.inet_aton(host))
        except OSError as exc:
            raise UnsafeURL(f"invalid numeric host: {hostname}") from exc
    return host


def check_url_shape(url: str) -> urllib.parse.SplitResult:
    """Reject URL forms that two parsers can read differently, before any DNS."""
    if not isinstance(url, str) or url != url.strip() or any(ord(c) <= 0x20 or ord(c) == 0x7F for c in url):
        raise UnsafeURL("URL contains whitespace or control characters")
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError as exc:
        raise UnsafeURL(f"URL cannot be parsed: {exc}") from exc
    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeURL("remote targets must use http or https")
    match = _AUTHORITY_RE.match(url)
    authority = match.group(1) if match else ""
    if "\\" in authority or "\\" in parsed.netloc:
        raise UnsafeURL("URL authority contains a backslash")
    if "@" in authority or parsed.username is not None or parsed.password is not None:
        raise UnsafeURL("URLs with embedded credentials are not allowed")
    if "%" in authority:
        raise UnsafeURL("URL authority contains percent-encoding")
    if not parsed.hostname:
        raise UnsafeURL("URL has no hostname")
    try:
        parsed.port
    except ValueError as exc:
        raise UnsafeURL(f"invalid URL port: {exc}") from exc
    host = canonical_host(parsed.hostname)
    if host in BLOCKED_HOSTNAMES or host.endswith(BLOCKED_SUFFIXES):
        raise UnsafeURL(f"refusing internal hostname: {host}")
    literal = host.strip("[]")
    try:
        ipaddress.ip_address(literal)
    except ValueError:
        return parsed
    if not is_public_ip(literal):
        raise UnsafeURL(f"refusing non-public address: {literal}")
    return parsed
