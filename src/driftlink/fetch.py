"""Fetch a link's destination without letting it reach private networks (SSRF).

Anyone can create a link, so the drift checker fetches URLs chosen by strangers.
Before every request, including each redirect hop, the host name is resolved
and refused if any address is private, loopback, link-local or otherwise not
public. The request then goes to the checked IP address, with the original
name in the Host header and TLS SNI, so a second DNS lookup cannot swap in an
internal address between the check and the connection (DNS rebinding).
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

MAX_REDIRECTS = 5
MAX_BODY_BYTES = 2_000_000
TIMEOUT = httpx.Timeout(5.0)
TEXT_TYPES = ("text/html", "text/plain", "application/xhtml+xml")
USER_AGENT = "driftlink-checker/0.1 (+link drift check)"

Resolver = Callable[[str, int], list[str]]


class FetchError(Exception):
    """The page could not be fetched; the message says why."""


class BlockedAddressError(FetchError):
    """The host resolves to an address the checker must not contact."""


@dataclass(frozen=True)
class FetchedPage:
    final_url: str
    status: int
    text: str


def resolve_host(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise FetchError(f"cannot resolve {host}") from error
    return sorted({str(info[4][0]) for info in infos})


def public_address(host: str, port: int, resolve: Resolver) -> str:
    """Return one public IP for host, or raise if any of its addresses is not public."""
    addresses = resolve(host, port)
    if not addresses:
        raise FetchError(f"no addresses for {host}")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        # An IPv4 address wrapped in IPv6 (::ffff:10.0.0.1) is checked as IPv4.
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise BlockedAddressError(f"{host} resolves to non-public address {ip}")
    # Refusing the whole name when any address is private stops a name that
    # returns one public and one internal address from passing half the time.
    return addresses[0]


def fetch_page(url: str, client: httpx.Client, resolve: Resolver | None = None) -> FetchedPage:
    # Looked up at call time, not bound as a default, so tests can swap the resolver.
    resolve = resolve or resolve_host
    for _ in range(MAX_REDIRECTS + 1):
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise FetchError(f"unsupported URL {url!r}")
        port = parts.port or (443 if parts.scheme == "https" else 80)
        ip = public_address(parts.hostname, port, resolve)
        request = client.build_request(
            "GET",
            httpx.URL(url).copy_with(host=ip),
            # netloc without any user:password@ part
            headers={
                "host": parts.netloc.rpartition("@")[2],
                "user-agent": USER_AGENT,
                "accept": "text/html",
            },
            extensions={"sni_hostname": parts.hostname},
        )
        response = client.send(request, stream=True)
        try:
            if response.is_redirect:
                location = response.headers.get("location")
                if not location:
                    raise FetchError(f"redirect without a location from {url}")
                url = urljoin(url, location)
                continue
            return FetchedPage(url, response.status_code, _read_text(response))
        finally:
            response.close()
    raise FetchError(f"more than {MAX_REDIRECTS} redirects")


def _read_text(response: httpx.Response) -> str:
    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type and content_type not in TEXT_TYPES:
        return ""
    body = bytearray()
    for chunk in response.iter_bytes():
        body.extend(chunk)
        # Stop reading rather than fail: the first 2 MB is plenty to fingerprint,
        # and it caps memory use when someone links to an endless response.
        if len(body) >= MAX_BODY_BYTES:
            break
    return bytes(body[:MAX_BODY_BYTES]).decode(response.encoding or "utf-8", errors="replace")


def new_client() -> httpx.Client:
    # Redirects are followed by fetch_page so each hop gets the address check.
    return httpx.Client(timeout=TIMEOUT, follow_redirects=False)
