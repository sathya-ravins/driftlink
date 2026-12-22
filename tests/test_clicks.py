from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
from botocore.exceptions import ClientError

from driftlink import api, clicks, privacy
from driftlink.store import LinkStore

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

NOON = datetime(2026, 12, 10, 12, 30, tzinfo=UTC)


def stream_records(table: Table) -> list[dict[str, Any]]:
    """Build the stream batch DynamoDB would deliver for the click events in the table."""
    events = [item for item in table.scan()["Items"] if str(item["pk"]).startswith("CLICK#")]
    return [
        {
            "eventName": "INSERT",
            "dynamodb": {
                "NewImage": {
                    "pk": {"S": item["pk"]},
                    "code": {"S": item["code"]},
                    "hour": {"S": item["hour"]},
                }
            },
        }
        for item in events
    ]


@pytest.fixture
def no_noise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clicks, "noisy_count", lambda count, _epsilon: count)


def test_hour_bucket_is_utc() -> None:
    assert (
        clicks.hour_bucket(datetime.fromisoformat("2026-06-01T00:15:00+01:00")) == "2026-05-31T23"
    )


def test_click_events_hold_no_visitor_data(table: Table) -> None:
    clicks.record_click(table, "abc1234", NOON)

    [event] = table.scan()["Items"]

    assert set(event) == {"pk", "sk", "code", "hour", "expires_at"}
    assert event["hour"] == "2026-12-10T12"
    assert event["expires_at"] == int(NOON.timestamp()) + 86_400


def test_redirect_records_a_click(table: Table) -> None:
    link = LinkStore(table).create("https://example.org")

    api.handler({"routeKey": "GET /{code}", "pathParameters": {"code": link.code}}, None)

    assert [item["code"] for item in table.scan()["Items"] if "code" in item] == [link.code]


def test_redirect_still_works_when_the_click_write_fails(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = LinkStore(table).create("https://example.org")

    def failing_record(*_args: object) -> None:
        raise ClientError({"Error": {"Code": "InternalServerError", "Message": "x"}}, "PutItem")

    monkeypatch.setattr(clicks, "record_click", failing_record)
    response = api.handler({"routeKey": "GET /{code}", "pathParameters": {"code": link.code}}, None)

    assert response["statusCode"] == 302


def test_counting_ignores_other_stream_records() -> None:
    def record(name: str, pk: str) -> dict[str, Any]:
        image = {"pk": {"S": pk}, "code": {"S": "abc1234"}, "hour": {"S": "2026-12-10T12"}}
        return {"eventName": name, "dynamodb": {"NewImage": image}}

    counts = clicks.count_click_events(
        [
            record("INSERT", "CLICK#1"),
            record("INSERT", "CLICK#2"),
            record("MODIFY", "CLICK#3"),
            {"eventName": "REMOVE", "dynamodb": {}},
            record("INSERT", "LINK#abc1234"),
        ]
    )

    assert counts == {("abc1234", "2026-12-10T12"): 2}


def test_stream_batches_add_up_per_link_and_hour(table: Table) -> None:
    for _ in range(3):
        clicks.record_click(table, "abc1234", NOON)
    clicks.record_click(table, "xyz9876", NOON)
    records = stream_records(table)

    clicks.aggregate_handler({"Records": records[:2]}, None)
    clicks.aggregate_handler({"Records": records[2:]}, None)

    open_items = {
        item["pk"]: item["exact_count"]
        for item in table.scan()["Items"]
        if str(item["sk"]).startswith("OPEN#")
    }
    assert open_items == {"LINK#abc1234": 3, "LINK#xyz9876": 1}


@pytest.mark.usefixtures("no_noise")
def test_publishing_moves_closed_hours_only(table: Table) -> None:
    clicks.record_click(table, "abc1234", NOON.replace(hour=11))
    clicks.record_click(table, "abc1234", NOON)
    clicks.aggregate_handler({"Records": stream_records(table)}, None)

    published = clicks.publish_closed_hours(table, NOON, epsilon=1.0)

    assert published == [clicks.PublishedCount("abc1234", "2026-12-10T11", 1)]
    assert clicks.published_counts(table, "abc1234") == [("2026-12-10T11", 1)]
    still_open = [i["sk"] for i in table.scan()["Items"] if str(i["sk"]).startswith("OPEN#")]
    assert still_open == ["OPEN#2026-12-10T12"]


@pytest.mark.usefixtures("no_noise")
def test_late_clicks_are_added_to_an_already_published_hour(table: Table) -> None:
    clicks.add_to_open_counts(table, Counter({("abc1234", "2026-12-10T11"): 4}))
    clicks.publish_closed_hours(table, NOON, epsilon=1.0)
    clicks.add_to_open_counts(table, Counter({("abc1234", "2026-12-10T11"): 2}))
    clicks.publish_closed_hours(table, NOON, epsilon=1.0)

    assert clicks.published_counts(table, "abc1234") == [("2026-12-10T11", 6)]


def test_a_count_that_changed_after_reading_is_left_for_the_next_run(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    clicks.add_to_open_counts(table, Counter({("abc1234", "2026-12-10T11"): 4}))

    def noise_then_late_click(count: int, _epsilon: float) -> int:
        # A stream batch lands between the read and the transaction.
        clicks.add_to_open_counts(table, Counter({("abc1234", "2026-12-10T11"): 1}))
        return count

    monkeypatch.setattr(clicks, "noisy_count", noise_then_late_click)
    assert clicks.publish_closed_hours(table, NOON, epsilon=1.0) == []

    monkeypatch.setattr(clicks, "noisy_count", lambda count, _epsilon: count)
    assert clicks.publish_closed_hours(table, NOON, epsilon=1.0) == [
        clicks.PublishedCount("abc1234", "2026-12-10T11", 5)
    ]


def test_published_counts_are_noised(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(privacy, "discrete_laplace", lambda _epsilon, _rng=None: -2)
    clicks.add_to_open_counts(table, Counter({("abc1234", "2026-12-10T11"): 10}))

    clicks.publish_closed_hours(table, NOON, epsilon=1.0)

    assert clicks.published_counts(table, "abc1234") == [("2026-12-10T11", 8)]


def test_publish_handler_reports_how_many_counts_it_published(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIVACY_EPSILON", "0.5")
    clicks.add_to_open_counts(table, Counter({("abc1234", "2020-01-01T00"): 1}))

    # Older than the lookback window, so it stays open: a sign the job was down
    # for more than a day, which the stats would show as a gap.
    assert clicks.publish_handler({}, None) == {"published": 0}


def test_every_settled_hour_since_creation_has_a_count(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clicks, "noisy_count", lambda count, _epsilon: count + 1)
    clicks.add_to_open_counts(table, Counter({("abc1234", "2026-12-10T09"): 5}))
    clicks.publish_closed_hours(table, NOON, epsilon=1.0)

    created = NOON - timedelta(hours=4)
    counts = clicks.settled_counts(table, "abc1234", created, NOON, epsilon=1.0)

    # 11:00 has only just closed, so it waits until the hourly job has surely run.
    assert counts == [("2026-12-10T08", 1), ("2026-12-10T09", 6), ("2026-12-10T10", 1)]


def test_an_empty_hour_keeps_its_first_noise(table: Table) -> None:
    created = NOON - timedelta(days=3)
    first = clicks.settled_counts(table, "abc1234", created, NOON, epsilon=0.1)

    assert len(first) == clicks.STATS_HOURS
    assert clicks.settled_counts(table, "abc1234", created, NOON, epsilon=0.1) == first


def test_two_readers_of_an_empty_hour_get_the_same_count(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    table.put_item(Item={"pk": "LINK#abc1234", "sk": "HOUR#2026-12-10T10", "noisy_count": 3})
    # This reader queried before the other one stored its number.
    monkeypatch.setattr(clicks, "published_counts", lambda _table, _code: [])

    created = NOON - timedelta(hours=2)
    counts = clicks.settled_counts(table, "abc1234", created, NOON, epsilon=1.0)

    assert counts == [("2026-12-10T10", 3)]


def test_stats_endpoint_hides_open_and_just_closed_hours(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clicks, "noisy_count", lambda count, _epsilon: count)
    link = LinkStore(table).create("https://example.org")
    now = datetime.now(UTC)
    settled = clicks.hour_bucket(now - timedelta(hours=3))
    clicks.add_to_open_counts(table, Counter({(link.code, settled): 7}))
    clicks.add_to_open_counts(table, Counter({(link.code, clicks.hour_bucket(now)): 3}))
    clicks.publish_closed_hours(table, now, epsilon=1.0)

    response = api.handler(
        {"routeKey": "GET /links/{code}/stats", "pathParameters": {"code": link.code}}, None
    )
    body = json.loads(response["body"])

    assert response["statusCode"] == 200
    assert body["hourly_clicks"] == [{"hour": settled, "clicks": 7}]
    assert body["privacy_epsilon"] == 1.0


def test_stats_for_an_unknown_code_is_404() -> None:
    response = api.handler(
        {"routeKey": "GET /links/{code}/stats", "pathParameters": {"code": "zzzzzzz"}}, None
    )
    assert response["statusCode"] == 404
