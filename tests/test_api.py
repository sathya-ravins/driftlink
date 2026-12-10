from __future__ import annotations

import base64
import json
from typing import TYPE_CHECKING, Any

import pytest

from driftlink import api

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


def post_link(body: str, *, base64_encoded: bool = False) -> tuple[int, dict[str, Any]]:
    if base64_encoded:
        body = base64.b64encode(body.encode()).decode()
    event = {"routeKey": "POST /links", "body": body, "isBase64Encoded": base64_encoded}
    response = api.handler(event, None)
    return response["statusCode"], json.loads(response["body"])


def follow(code: str) -> dict[str, Any]:
    return api.handler({"routeKey": "GET /{code}", "pathParameters": {"code": code}}, None)


def test_create_returns_a_short_url_on_the_public_domain() -> None:
    status, body = post_link(json.dumps({"url": "https://example.org/report?id=7"}))

    assert status == 201
    assert body["url"] == "https://example.org/report?id=7"
    assert body["short_url"] == f"https://drift.example/{body['code']}"
    assert body["created_at"].endswith("+00:00")


def test_created_link_redirects_with_302() -> None:
    _, body = post_link(json.dumps({"url": "https://example.org/a"}))

    response = follow(body["code"])

    assert response["statusCode"] == 302
    assert response["headers"]["location"] == "https://example.org/a"
    assert "max-age=0" in response["headers"]["cache-control"]


def test_link_is_stored_under_its_code(table: Table) -> None:
    _, body = post_link(json.dumps({"url": "https://example.org/b"}))

    item = table.get_item(Key={"pk": f"LINK#{body['code']}", "sk": "META"})["Item"]

    assert item["url"] == "https://example.org/b"


def test_base64_bodies_from_api_gateway_are_decoded() -> None:
    status, _ = post_link(json.dumps({"url": "https://example.org/c"}), base64_encoded=True)
    assert status == 201


@pytest.mark.parametrize(
    "body",
    [
        "",
        "not json",
        json.dumps({}),
        json.dumps({"url": "ftp://example.org/file"}),
        json.dumps({"url": "javascript:alert(1)"}),
        json.dumps({"url": "https://example.org", "alias": "x"}),
    ],
)
def test_bad_bodies_are_rejected_with_422(body: str) -> None:
    status, response = post_link(body)

    assert status == 422
    assert response["error"] == "invalid request"
    assert response["problems"]


def test_links_back_to_the_shortener_are_refused() -> None:
    status, response = post_link(json.dumps({"url": "https://drift.example/abc1234"}))

    assert status == 422
    assert "not allowed" in response["error"]


@pytest.mark.parametrize("code", ["zzzzzzz", "short", "../etc", "a" * 40])
def test_unknown_or_malformed_codes_are_404(code: str) -> None:
    assert follow(code)["statusCode"] == 404


def test_unknown_routes_are_404() -> None:
    assert api.handler({"routeKey": "DELETE /links"}, None)["statusCode"] == 404
