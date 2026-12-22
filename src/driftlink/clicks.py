"""Click events, hourly aggregation and publication of noisy counts.

A redirect writes one small event item and returns. DynamoDB Streams hands those
events to ``aggregate_handler`` in batches, which adds them to an exact count for
the link and hour. Once the hour is over, ``publish_handler`` adds a noisy copy
of that count to the public hourly total and deletes the exact one, so exact
counts exist only for the current hour and are never served.

Events carry the code and the hour, nothing about the visitor.
"""

from __future__ import annotations

import os
import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from driftlink.privacy import noisy_count
from driftlink.store import default_table

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

EVENT_PREFIX = "CLICK#"
OPEN_PREFIX = "OPEN#"
HOUR_PREFIX = "HOUR#"
OPEN_HOURS_INDEX = "open-hours"
EVENT_TTL = timedelta(days=1)
# Hours to look back for counts not yet published, so one failed run of the
# hourly job is caught by the next.
PUBLISH_LOOKBACK_HOURS = 24
STATS_HOURS = 24
# The newest hour the stats show. The hour that has just closed may still be waiting
# for the hourly job, and a gap there would say that it had clicks.
SETTLED_HOURS_BACK = 2


def hour_bucket(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H")


def record_click(table: Table, code: str, now: datetime) -> None:
    # A random partition key per event spreads writes for a popular link across
    # partitions, instead of every click landing on that link's partition.
    table.put_item(
        Item={
            "pk": f"{EVENT_PREFIX}{uuid.uuid4()}",
            "sk": "EVENT",
            "code": code,
            "hour": hour_bucket(now),
            "expires_at": int((now + EVENT_TTL).timestamp()),
        }
    )


def count_click_events(records: Iterable[dict[str, Any]]) -> Counter[tuple[str, str]]:
    """Count stream INSERTs of click events by (code, hour)."""
    counts: Counter[tuple[str, str]] = Counter()
    for record in records:
        if record.get("eventName") != "INSERT":
            continue
        image = record["dynamodb"]["NewImage"]
        if not image["pk"]["S"].startswith(EVENT_PREFIX):
            continue
        counts[image["code"]["S"], image["hour"]["S"]] += 1
    return counts


def add_to_open_counts(table: Table, counts: Counter[tuple[str, str]]) -> None:
    # One ADD per (code, hour) in the batch rather than one per click: a link
    # clicked 100 times in a batch costs one write here.
    for (code, hour), clicks in counts.items():
        table.update_item(
            Key={"pk": f"LINK#{code}", "sk": f"{OPEN_PREFIX}{hour}"},
            UpdateExpression="ADD exact_count :clicks SET open_hour = :hour",
            ExpressionAttributeValues={":clicks": clicks, ":hour": hour},
        )


@dataclass(frozen=True)
class PublishedCount:
    code: str
    hour: str
    noisy_clicks: int


def publish_closed_hours(table: Table, now: datetime, epsilon: float) -> list[PublishedCount]:
    published = []
    current_hour = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    for hours_back in range(1, PUBLISH_LOOKBACK_HOURS + 1):
        hour = hour_bucket(current_hour - timedelta(hours=hours_back))
        for item in _open_counts_for(table, hour):
            code = str(item["pk"]).removeprefix("LINK#")
            exact = int(item["exact_count"])
            noisy = noisy_count(exact, epsilon)
            if _move_to_published(table, code, hour, exact, noisy):
                published.append(PublishedCount(code, hour, noisy))
    return published


def _open_counts_for(table: Table, hour: str) -> list[dict[str, Any]]:
    return _query_all(
        table,
        IndexName=OPEN_HOURS_INDEX,
        KeyConditionExpression="open_hour = :hour",
        ExpressionAttributeValues={":hour": hour},
    )


def _query_all(table: Table, **query: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    while True:
        page = table.query(**query)
        items.extend(page["Items"])
        if "LastEvaluatedKey" not in page:
            return items
        query["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def _move_to_published(table: Table, code: str, hour: str, exact: int, noisy: int) -> bool:
    client = table.meta.client
    try:
        # Both writes or neither. The condition fails if late clicks raised the
        # exact count after we read it; that hour is then retried next run with
        # the new total, rather than publishing and losing the late clicks.
        client.transact_write_items(
            TransactItems=[
                {
                    "Update": {
                        "TableName": table.name,
                        "Key": {"pk": f"LINK#{code}", "sk": f"{HOUR_PREFIX}{hour}"},
                        # ADD, not SET: clicks that arrive after an hour was
                        # published are published later as a second noisy part.
                        "UpdateExpression": "ADD noisy_count :noisy",
                        "ExpressionAttributeValues": {":noisy": noisy},
                    }
                },
                {
                    "Delete": {
                        "TableName": table.name,
                        "Key": {"pk": f"LINK#{code}", "sk": f"{OPEN_PREFIX}{hour}"},
                        "ConditionExpression": "exact_count = :seen",
                        "ExpressionAttributeValues": {":seen": exact},
                    }
                },
            ]
        )
    except ClientError as error:
        if error.response["Error"]["Code"] != "TransactionCanceledException":
            raise
        return False
    return True


def settled_counts(
    table: Table, code: str, created_at: datetime, now: datetime, epsilon: float
) -> list[tuple[str, int]]:
    """Published counts for the last settled hours, with noise in place of any gap.

    An hour with no clicks has no open count, so the hourly job never publishes it.
    Leaving it out would tell a reader exactly which hours had a click. Each gap
    since the link was created gets one noisy zero, drawn on the first read and stored
    so that asking again cannot average the noise away.
    """
    published = dict(published_counts(table, code))
    current_hour = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    oldest = STATS_HOURS + SETTLED_HOURS_BACK - 1
    settled = []
    for hours_back in range(oldest, SETTLED_HOURS_BACK - 1, -1):
        hour = hour_bucket(current_hour - timedelta(hours=hours_back))
        if hour not in published:
            if hour < hour_bucket(created_at):
                continue
            published[hour] = _publish_empty_hour(table, code, hour, epsilon)
        settled.append((hour, published[hour]))
    return settled


def _publish_empty_hour(table: Table, code: str, hour: str, epsilon: float) -> int:
    key = {"pk": f"LINK#{code}", "sk": f"{HOUR_PREFIX}{hour}"}
    noisy = noisy_count(0, epsilon)
    try:
        table.put_item(
            Item={**key, "noisy_count": noisy},
            ConditionExpression="attribute_not_exists(pk)",
        )
    except ClientError as error:
        if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        # Another reader filled this hour first; both must see the same number.
        stored = table.get_item(Key=key, ConsistentRead=True)["Item"]
        return int(str(stored["noisy_count"]))
    return noisy


def published_counts(table: Table, code: str) -> list[tuple[str, int]]:
    items = _query_all(
        table,
        KeyConditionExpression="pk = :pk AND begins_with(sk, :hour)",
        ExpressionAttributeValues={":pk": f"LINK#{code}", ":hour": HOUR_PREFIX},
    )
    return [(str(item["sk"]).removeprefix(HOUR_PREFIX), int(item["noisy_count"])) for item in items]


def privacy_epsilon() -> float:
    return float(os.environ.get("PRIVACY_EPSILON", "1.0"))


def aggregate_handler(event: dict[str, Any], _context: object) -> None:
    """DynamoDB Streams entry point."""
    add_to_open_counts(default_table(), count_click_events(event["Records"]))


def publish_handler(_event: dict[str, Any], _context: object) -> dict[str, int]:
    """Hourly EventBridge Scheduler entry point."""
    published = publish_closed_hours(default_table(), datetime.now(UTC), privacy_epsilon())
    return {"published": len(published)}
