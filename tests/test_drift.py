from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import httpx
import pytest

from driftlink import api, drift, fetch
from driftlink.store import LinkStore

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

PUBLIC_IP = "93.184.215.14"
CREATED = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
CHECKED = CREATED + timedelta(days=7)
ORIGINAL = (
    "<title>Bold Street plan</title><p>The council approved the new cycle lane on Bold"
    " Street after a six month consultation. Work starts in March and the road stays"
    " open to buses. Residents raised concerns about parking, which the plan addresses"
    " with two new loading bays near the junction with Concert Square.</p>"
)
TYPO_FIX = ORIGINAL.replace("Concert Square", "Concert Sq.")
REWRITTEN = (
    "<title>Cycle lane withdrawn</title><p>Plans for a cycle lane were withdrawn today."
    " The council said a new consultation would begin next year, and no work is"
    " scheduled on any street in the city centre until the review reports.</p>"
)


class FakeWeb:
    """Serves one page per host from a dict that a test can change between checks."""

    def __init__(self) -> None:
        self.pages: dict[str, tuple[int, str]] = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        status, html = self.pages[request.headers["host"]]
        return httpx.Response(status, html=html)

    @staticmethod
    def resolve(_host: str, _port: int) -> list[str]:
        return [PUBLIC_IP]


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> FakeWeb:
    fake = FakeWeb()
    monkeypatch.setattr(fetch, "resolve_host", fake.resolve)
    monkeypatch.setattr(
        fetch,
        "new_client",
        lambda: httpx.Client(transport=httpx.MockTransport(fake.handler)),
    )
    return fake


def link_insert(code: str, url: str) -> dict[str, Any]:
    image = {"pk": {"S": f"LINK#{code}"}, "sk": {"S": "META"}, "url": {"S": url}}
    return {"eventName": "INSERT", "dynamodb": {"NewImage": image}}


def create_with_baseline(table: Table, web: FakeWeb, html: str) -> str:
    web.pages["news.example"] = (200, html)
    link = LinkStore(table).create("https://news.example/bold-street")
    drift.baseline_handler({"Records": [link_insert(link.code, link.url)]}, None)
    return link.code


def run_check(table: Table, web: FakeWeb, code: str) -> drift.CheckResult:
    item = table.get_item(Key={"pk": f"LINK#{code}", "sk": "META"})["Item"]
    with httpx.Client(transport=httpx.MockTransport(web.handler)) as client:
        return drift.check_link(table, item, client, CHECKED, 18, FakeWeb.resolve)


def redirect(code: str) -> dict[str, Any]:
    return api.handler({"routeKey": "GET /{code}", "pathParameters": {"code": code}}, None)


def test_new_links_get_a_baseline(table: Table, web: FakeWeb) -> None:
    code = create_with_baseline(table, web, ORIGINAL)

    item = table.get_item(Key={"pk": f"LINK#{code}", "sk": "META"})["Item"]

    assert item["baseline_title"] == "Bold Street plan"
    assert str(item["baseline_excerpt"]).startswith("The council approved")
    assert len(str(item["baseline_fingerprint"])) == 16


def test_stream_records_other_than_new_links_are_ignored() -> None:
    click = {"pk": {"S": "CLICK#1"}, "sk": {"S": "EVENT"}}
    records = [
        {"eventName": "INSERT", "dynamodb": {"NewImage": click}},
        {"eventName": "MODIFY", "dynamodb": {"NewImage": link_insert("a", "b")["dynamodb"]}},
        link_insert("abc1234", "https://example.org"),
    ]

    assert list(drift.new_links(records)) == [("abc1234", "https://example.org")]


@pytest.mark.parametrize("status", [404, 500])
def test_no_baseline_when_the_page_is_an_error(table: Table, web: FakeWeb, status: int) -> None:
    web.pages["news.example"] = (status, "<p>Not here</p>")
    link = LinkStore(table).create("https://news.example/missing")

    drift.baseline_handler({"Records": [link_insert(link.code, link.url)]}, None)

    item = table.get_item(Key={"pk": f"LINK#{link.code}", "sk": "META"})["Item"]
    assert "baseline_fingerprint" not in item


def test_no_baseline_when_the_destination_is_private(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    def private(_host: str, _port: int) -> list[str]:
        return ["10.0.0.1"]

    monkeypatch.setattr(fetch, "resolve_host", private)
    link = LinkStore(table).create("https://intranet.example/")

    drift.baseline_handler({"Records": [link_insert(link.code, link.url)]}, None)

    item = table.get_item(Key={"pk": f"LINK#{link.code}", "sk": "META"})["Item"]
    assert "baseline_fingerprint" not in item


def test_unchanged_and_lightly_edited_pages_redirect_as_usual(table: Table, web: FakeWeb) -> None:
    code = create_with_baseline(table, web, ORIGINAL)
    web.pages["news.example"] = (200, TYPO_FIX)

    result = run_check(table, web, code)

    assert result.drifted is False
    assert result.drift_bits is not None
    assert result.drift_bits < 18
    assert redirect(code)["statusCode"] == 302


def test_a_rewritten_page_shows_the_interstitial(table: Table, web: FakeWeb) -> None:
    code = create_with_baseline(table, web, ORIGINAL)
    web.pages["news.example"] = (200, REWRITTEN)

    result = run_check(table, web, code)
    response = redirect(code)

    assert result.drifted is True
    assert response["statusCode"] == 200
    assert "default-src 'none'" in response["headers"]["content-security-policy"]
    body = response["body"]
    assert "This page has changed" in body
    assert "Bold Street plan" in body
    assert "Cycle lane withdrawn" in body
    assert 'href="https://news.example/bold-street"' in body


def test_drift_time_is_when_it_was_first_seen(table: Table, web: FakeWeb) -> None:
    code = create_with_baseline(table, web, ORIGINAL)
    web.pages["news.example"] = (200, REWRITTEN)
    run_check(table, web, code)
    item = table.get_item(Key={"pk": f"LINK#{code}", "sk": "META"})["Item"]
    with httpx.Client(transport=httpx.MockTransport(web.handler)) as client:
        drift.check_link(table, item, client, CHECKED + timedelta(days=1), 18, FakeWeb.resolve)

    item = table.get_item(Key={"pk": f"LINK#{code}", "sk": "META"})["Item"]
    assert item["drifted_at"] == CHECKED.isoformat(timespec="seconds")


def test_a_page_that_changes_back_clears_the_flag(table: Table, web: FakeWeb) -> None:
    code = create_with_baseline(table, web, ORIGINAL)
    web.pages["news.example"] = (200, REWRITTEN)
    run_check(table, web, code)
    web.pages["news.example"] = (200, ORIGINAL)

    run_check(table, web, code)

    assert redirect(code)["statusCode"] == 302


def test_a_404_is_reported_as_gone(table: Table, web: FakeWeb) -> None:
    code = create_with_baseline(table, web, ORIGINAL)
    web.pages["news.example"] = (404, "<title>Not found</title><p>Sorry</p>")

    result = run_check(table, web, code)
    response = redirect(code)

    assert (result.gone, result.drifted) == (True, False)
    assert "This page is gone" in response["body"]


def test_fetch_failures_are_recorded_but_are_not_drift(table: Table, web: FakeWeb) -> None:
    code = create_with_baseline(table, web, ORIGINAL)

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    item = table.get_item(Key={"pk": f"LINK#{code}", "sk": "META"})["Item"]
    with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
        result = drift.check_link(table, item, client, CHECKED, 18, FakeWeb.resolve)

    item = table.get_item(Key={"pk": f"LINK#{code}", "sk": "META"})["Item"]
    assert result.error is not None
    assert item["check_error"] == "timed out"
    assert redirect(code)["statusCode"] == 302


def test_page_text_is_escaped_in_the_interstitial(table: Table, web: FakeWeb) -> None:
    code = create_with_baseline(table, web, ORIGINAL)
    web.pages["news.example"] = (
        200,
        "<title>&lt;script&gt;alert(1)&lt;/script&gt;</title>" + REWRITTEN,
    )

    run_check(table, web, code)
    body = redirect(code)["body"]

    assert "<script>" not in body
    assert "&lt;script&gt;" in body


def test_drift_handler_checks_every_link_with_a_baseline(
    table: Table, web: FakeWeb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DRIFT_THRESHOLD_BITS", "18")
    create_with_baseline(table, web, ORIGINAL)
    create_with_baseline(table, web, ORIGINAL)
    LinkStore(table).create("https://never-fetched.example/")
    web.pages["news.example"] = (200, REWRITTEN)

    assert drift.drift_handler({}, None) == {"checked": 2, "drifted": 2, "gone": 0, "errors": 0}


def test_stats_include_the_drift_state(table: Table, web: FakeWeb) -> None:
    code = create_with_baseline(table, web, ORIGINAL)
    web.pages["news.example"] = (200, REWRITTEN)
    run_check(table, web, code)

    response = api.handler(
        {"routeKey": "GET /links/{code}/stats", "pathParameters": {"code": code}}, None
    )

    stats = json.loads(response["body"])
    assert stats["drift"]["gone"] is False
    assert stats["drift"]["drift_bits"] >= 18
