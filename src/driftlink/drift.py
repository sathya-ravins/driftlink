"""Baseline fingerprints for new links and the scheduled drift check.

When a link is created, the DynamoDB stream triggers ``baseline_handler``, which
fetches the destination and stores its fingerprint, title and an excerpt. The
scheduled ``drift_handler`` re-fetches every link with a baseline and records
how many fingerprint bits differ. Past the threshold, the redirect shows an
interstitial with the old and new title and excerpt instead of redirecting.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import httpx

from driftlink import fetch
from driftlink.fingerprint import hamming_distance, simhash, visible_text
from driftlink.store import META, default_table, link_key

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

logger = logging.getLogger(__name__)

EXCERPT_CHARS = 280
# Chosen from the measurements in docs/results/drift-threshold.md.
DEFAULT_THRESHOLD_BITS = 18
GONE_STATUSES = frozenset({404, 410})


@dataclass(frozen=True)
class Snapshot:
    status: int
    fingerprint: int
    title: str
    excerpt: str


def take_snapshot(
    url: str, client: httpx.Client, resolve: fetch.Resolver | None = None
) -> Snapshot:
    page = fetch.fetch_page(url, client, resolve)
    title, text = visible_text(page.text)
    return Snapshot(page.status, simhash(text), title[:EXCERPT_CHARS], text[:EXCERPT_CHARS])


def save_baseline(table: Table, code: str, snapshot: Snapshot, now: datetime) -> None:
    table.update_item(
        Key=link_key(code),
        UpdateExpression=(
            "SET baseline_fingerprint = :fp, baseline_title = :title,"
            " baseline_excerpt = :excerpt, baseline_at = :now"
        ),
        ExpressionAttributeValues={
            ":fp": f"{snapshot.fingerprint:016x}",
            ":title": snapshot.title,
            ":excerpt": snapshot.excerpt,
            ":now": now.isoformat(timespec="seconds"),
        },
    )


@dataclass(frozen=True)
class CheckResult:
    code: str
    drift_bits: int | None
    drifted: bool
    gone: bool
    error: str | None = None


def check_link(
    table: Table,
    link: dict[str, Any],
    client: httpx.Client,
    now: datetime,
    threshold_bits: int,
    resolve: fetch.Resolver | None = None,
) -> CheckResult:
    code = str(link["pk"]).removeprefix("LINK#")
    checked_at = now.isoformat(timespec="seconds")
    try:
        snapshot = take_snapshot(str(link["url"]), client, resolve)
    except (fetch.FetchError, httpx.HTTPError) as error:
        # A timeout or refused connection says nothing about the content, so
        # it is recorded but does not count as drift.
        table.update_item(
            Key=link_key(code),
            UpdateExpression="SET checked_at = :now, check_error = :error",
            ExpressionAttributeValues={":now": checked_at, ":error": str(error)[:200]},
        )
        return CheckResult(code, None, drifted=False, gone=False, error=str(error))

    gone = snapshot.status in GONE_STATUSES
    drift_bits = hamming_distance(int(str(link["baseline_fingerprint"]), 16), snapshot.fingerprint)
    drifted = not gone and drift_bits >= threshold_bits

    updates = [
        "checked_at = :now",
        "drift_bits = :bits",
        "current_title = :title",
        "current_excerpt = :excerpt",
    ]
    values: dict[str, Any] = {
        ":now": checked_at,
        ":bits": drift_bits,
        ":title": snapshot.title,
        ":excerpt": snapshot.excerpt,
    }
    removals = ["check_error"]
    # if_not_exists keeps the time drift (or the 404) was first seen, which is
    # what the interstitial reports, rather than the time of the latest check.
    if drifted:
        updates.append("drifted_at = if_not_exists(drifted_at, :now)")
    else:
        removals.append("drifted_at")
    if gone:
        updates.append("gone_since = if_not_exists(gone_since, :now)")
    else:
        removals.append("gone_since")

    table.update_item(
        Key=link_key(code),
        UpdateExpression=f"SET {', '.join(updates)} REMOVE {', '.join(removals)}",
        ExpressionAttributeValues=values,
    )
    return CheckResult(code, drift_bits, drifted, gone)


def links_with_baseline(table: Table) -> Iterator[dict[str, Any]]:
    # A scan reads the whole table, click events included. Fine for a portfolio
    # project; past a few thousand links this wants a sparse index of links
    # due for a check (see docs/architecture.md).
    query: dict[str, Any] = {
        "FilterExpression": "sk = :meta AND attribute_exists(baseline_fingerprint)",
        "ExpressionAttributeValues": {":meta": META},
        "ProjectionExpression": "pk, #url, baseline_fingerprint",
        "ExpressionAttributeNames": {"#url": "url"},
    }
    while True:
        page = table.scan(**query)
        yield from page["Items"]
        if "LastEvaluatedKey" not in page:
            return
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def new_links(records: Iterable[dict[str, Any]]) -> Iterator[tuple[str, str]]:
    """(code, url) for each link created in a stream batch."""
    for record in records:
        if record.get("eventName") != "INSERT":
            continue
        image = record["dynamodb"]["NewImage"]
        if image["pk"]["S"].startswith("LINK#") and image["sk"]["S"] == META:
            yield image["pk"]["S"].removeprefix("LINK#"), image["url"]["S"]


def threshold_bits() -> int:
    return int(os.environ.get("DRIFT_THRESHOLD_BITS", DEFAULT_THRESHOLD_BITS))


def baseline_handler(event: dict[str, Any], _context: object) -> None:
    """DynamoDB Streams entry point for newly created links."""
    table = default_table()
    with fetch.new_client() as client:
        for code, url in new_links(event["Records"]):
            try:
                snapshot = take_snapshot(url, client)
            except (fetch.FetchError, httpx.HTTPError) as error:
                # No baseline means no drift checks for this link; retrying the
                # whole stream batch for one dead URL would block the others.
                logger.warning("no baseline for %s: %s", code, error)
                continue
            if snapshot.status >= 400:
                logger.warning("no baseline for %s: HTTP %s", code, snapshot.status)
                continue
            save_baseline(table, code, snapshot, datetime.now(UTC))


def drift_handler(_event: dict[str, Any], _context: object) -> dict[str, int]:
    """Scheduled entry point: re-check every link that has a baseline."""
    table = default_table()
    now = datetime.now(UTC)
    results = []
    with fetch.new_client() as client:
        for link in links_with_baseline(table):
            results.append(check_link(table, link, client, now, threshold_bits()))
    return {
        "checked": len(results),
        "drifted": sum(result.drifted for result in results),
        "gone": sum(result.gone for result in results),
        "errors": sum(result.error is not None for result in results),
    }
