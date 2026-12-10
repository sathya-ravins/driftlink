from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from driftlink.fetch import (
    MAX_BODY_BYTES,
    BlockedAddressError,
    FetchError,
    fetch_page,
    new_client,
    public_address,
    resolve_host,
)

Handler = Callable[[httpx.Request], httpx.Response]
PUBLIC_IP = "93.184.215.14"


def resolver(table: dict[str, list[str]]) -> Callable[[str, int], list[str]]:
    return lambda host, _port: table[host]


def client_for(handler: Handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.9",
        "192.168.1.1",
        "169.254.169.254",  # cloud metadata endpoints
        "100.64.0.1",  # carrier-grade NAT
        "0.0.0.0",
        "::1",
        "fd00::1",
        "fe80::1",
        "::ffff:10.0.0.1",
    ],
)
def test_non_public_addresses_are_blocked(address: str) -> None:
    with pytest.raises(BlockedAddressError):
        public_address("internal.example", 80, resolver({"internal.example": [address]}))


def test_one_private_address_among_public_ones_blocks_the_host() -> None:
    with pytest.raises(BlockedAddressError):
        public_address("mixed.example", 80, resolver({"mixed.example": [PUBLIC_IP, "10.0.0.5"]}))


def test_public_addresses_pass() -> None:
    assert public_address("ok.example", 443, resolver({"ok.example": [PUBLIC_IP]})) == PUBLIC_IP


def test_a_name_with_no_addresses_fails() -> None:
    with pytest.raises(FetchError, match="no addresses"):
        public_address("empty.example", 80, resolver({"empty.example": []}))


def test_resolving_a_name_that_does_not_exist_fails() -> None:
    with pytest.raises(FetchError, match="cannot resolve"):
        resolve_host("does-not-exist.invalid", 80)


def test_request_goes_to_the_checked_ip_with_the_original_host() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, html="<p>hello</p>")

    page = fetch_page(
        "https://user:pw@example.org/a?b=1",
        client_for(handler),
        resolver({"example.org": [PUBLIC_IP]}),
    )

    [request] = seen
    assert request.url.host == PUBLIC_IP
    assert request.url.raw_path == b"/a?b=1"
    assert request.headers["host"] == "example.org"
    assert request.extensions["sni_hostname"] == "example.org"
    assert (page.status, page.text) == (200, "<p>hello</p>")


def test_redirects_are_followed_with_a_check_at_every_hop() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers["host"] == "start.example":
            return httpx.Response(302, headers={"location": "http://metadata.internal/latest"})
        return httpx.Response(200, text="secret")

    addresses = {"start.example": [PUBLIC_IP], "metadata.internal": ["169.254.169.254"]}
    with pytest.raises(BlockedAddressError):
        fetch_page("http://start.example/", client_for(handler), resolver(addresses))


def test_relative_redirects_resolve_against_the_current_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/new"})
        return httpx.Response(200, html="<p>moved</p>")

    page = fetch_page(
        "https://example.org/old", client_for(handler), resolver({"example.org": [PUBLIC_IP]})
    )

    assert page.final_url == "https://example.org/new"


def test_redirect_loops_stop() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "/again"})

    with pytest.raises(FetchError, match="redirects"):
        fetch_page(
            "https://example.org/", client_for(handler), resolver({"example.org": [PUBLIC_IP]})
        )


def test_redirect_without_location_fails() -> None:
    with pytest.raises(FetchError, match="without a location"):
        fetch_page(
            "https://example.org/",
            client_for(lambda _request: httpx.Response(302)),
            resolver({"example.org": [PUBLIC_IP]}),
        )


@pytest.mark.parametrize("url", ["file:///etc/passwd", "gopher://example.org/", "https:///x"])
def test_unsupported_urls_are_refused(url: str) -> None:
    with pytest.raises(FetchError, match="unsupported"):
        fetch_page(url, client_for(lambda _request: httpx.Response(200)), resolver({}))


def test_binary_content_is_not_read() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"\x89PNG...", headers={"content-type": "image/png"})

    page = fetch_page(
        "https://example.org/", client_for(handler), resolver({"example.org": [PUBLIC_IP]})
    )

    assert page.text == ""


def test_large_bodies_are_cut_off() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="a" * (MAX_BODY_BYTES * 2))

    page = fetch_page(
        "https://example.org/", client_for(handler), resolver({"example.org": [PUBLIC_IP]})
    )

    assert len(page.text) == MAX_BODY_BYTES


def test_the_default_client_does_not_follow_redirects_itself() -> None:
    with new_client() as client:
        assert client.follow_redirects is False
