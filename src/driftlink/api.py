"""HTTP API entry point (API Gateway HTTP API, payload format 2.0).

Routes:
    POST /links                create a short link from {"url": ...}
    GET  /{code}               redirect to the link's destination
    GET  /links/{code}/stats   the link and its published hourly click counts
"""

from __future__ import annotations

import base64
import json
import logging
import os
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from botocore.exceptions import ClientError
from pydantic import ValidationError

from driftlink import clicks, interstitial
from driftlink.codes import is_valid_code
from driftlink.models import CreateLinkRequest
from driftlink.store import CodeSpaceExhaustedError, Link, LinkStore, default_table

Response = dict[str, Any]
logger = logging.getLogger(__name__)


def link_store() -> LinkStore:
    return LinkStore(default_table())


def public_base_url() -> str:
    return os.environ["PUBLIC_BASE_URL"].rstrip("/")


def _json(status: int, body: dict[str, Any]) -> Response:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(body),
    }


def _link_body(link: Link) -> dict[str, Any]:
    drift = link.drift
    return {
        "code": link.code,
        "short_url": f"{public_base_url()}/{link.code}",
        "url": link.url,
        "created_at": link.created_at,
        "drift": None
        if drift is None
        else {"gone": drift.gone, "since": drift.since, "drift_bits": drift.drift_bits},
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


def _find_link(code: str) -> Link | None:
    return link_store().get(code) if is_valid_code(code) else None


def redirect(code: str) -> Response:
    link = _find_link(code)
    if link is None:
        return _json(404, {"error": "no link with that code"})
    try:
        clicks.record_click(default_table(), code, datetime.now(UTC))
    except ClientError:
        # Losing one click from the counts is better than failing the visitor's
        # redirect, which is the thing they came for.
        logger.exception("could not record click for %s", code)
    if link.drift is not None:
        return {
            "statusCode": 200,
            "headers": {
                "content-type": "text/html; charset=utf-8",
                "content-security-policy": interstitial.CONTENT_SECURITY_POLICY,
                "cache-control": "private, max-age=0",
                "x-content-type-options": "nosniff",
            },
            "body": interstitial.render(link),
        }
    # 302, not 301: browsers cache a 301 forever and stop asking us, which
    # would hide clicks and make a changed destination impossible to flag.
    return {
        "statusCode": 302,
        "headers": {"location": link.url, "cache-control": "private, max-age=0"},
        "body": "",
    }


def link_stats(code: str) -> Response:
    link = _find_link(code)
    if link is None:
        return _json(404, {"error": "no link with that code"})
    epsilon = clicks.privacy_epsilon()
    created_at = datetime.fromisoformat(link.created_at)
    hourly = clicks.settled_counts(default_table(), code, created_at, datetime.now(UTC), epsilon)
    return _json(
        200,
        {
            **_link_body(link),
            "privacy_epsilon": epsilon,
            "hourly_clicks": [{"hour": hour, "clicks": count} for hour, count in hourly],
        },
    )


def handler(event: dict[str, Any], _context: object) -> Response:
    route = event.get("routeKey")
    if route == "POST /links":
        body = event.get("body")
        if body and event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode("utf-8", errors="replace")
        return create_link(body)
    if route == "GET /{code}":
        return redirect(event["pathParameters"]["code"])
    if route == "GET /links/{code}/stats":
        return link_stats(event["pathParameters"]["code"])
    return _json(404, {"error": "not found"})
