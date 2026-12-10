"""HTTP API entry point (API Gateway HTTP API, payload format 2.0).

Routes:
    POST /links   create a short link from {"url": ...}
    GET  /{code}  redirect to the link's destination
"""

from __future__ import annotations

import base64
import json
import os
from functools import cache
from typing import Any
from urllib.parse import urlsplit

import boto3
from pydantic import ValidationError

from driftlink.codes import is_valid_code
from driftlink.models import CreateLinkRequest
from driftlink.store import CodeSpaceExhaustedError, Link, LinkStore

Response = dict[str, Any]


@cache
def link_store() -> LinkStore:
    return LinkStore(boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"]))


def public_base_url() -> str:
    return os.environ["PUBLIC_BASE_URL"].rstrip("/")


def _json(status: int, body: dict[str, Any]) -> Response:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(body),
    }


def _link_body(link: Link) -> dict[str, Any]:
    return {
        "code": link.code,
        "short_url": f"{public_base_url()}/{link.code}",
        "url": link.url,
        "created_at": link.created_at,
    }


def create_link(raw_body: str | None) -> Response:
    try:
        request = CreateLinkRequest.model_validate_json(raw_body or "")
    except ValidationError as error:
        problems = [
            {"field": ".".join(str(part) for part in issue["loc"]), "message": issue["msg"]}
            for issue in error.errors()
        ]
        return _json(422, {"error": "invalid request", "problems": problems})

    # A link to our own domain would redirect to itself, or chain through
    # other short links and hide the real destination.
    if request.url.host == urlsplit(public_base_url()).hostname:
        return _json(422, {"error": "links to this shortener are not allowed"})

    try:
        link = link_store().create(str(request.url))
    except CodeSpaceExhaustedError:
        return _json(503, {"error": "could not allocate a short code, try again"})
    return _json(201, _link_body(link))


def redirect(code: str) -> Response:
    link = link_store().get(code) if is_valid_code(code) else None
    if link is None:
        return _json(404, {"error": "no link with that code"})
    # 302, not 301: browsers cache a 301 forever and stop asking us, which
    # would hide clicks and make a changed destination impossible to flag.
    return {
        "statusCode": 302,
        "headers": {"location": link.url, "cache-control": "private, max-age=0"},
        "body": "",
    }


def handler(event: dict[str, Any], _context: object) -> Response:
    route = event.get("routeKey")
    if route == "POST /links":
        body = event.get("body")
        if body and event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode("utf-8", errors="replace")
        return create_link(body)
    if route == "GET /{code}":
        return redirect(event["pathParameters"]["code"])
    return _json(404, {"error": "not found"})
