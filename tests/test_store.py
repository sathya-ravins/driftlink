from __future__ import annotations

import json
from collections.abc import Iterator
from typing import TYPE_CHECKING

import pytest
from botocore.exceptions import ClientError

from driftlink import api, codes
from driftlink.store import MAX_CODE_ATTEMPTS, CodeSpaceExhaustedError, LinkStore

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


def draw_codes(monkeypatch: pytest.MonkeyPatch, *sequence: str) -> list[str]:
    """Make random_code return the given codes in order, and record each draw."""
    drawn: list[str] = []
    upcoming: Iterator[str] = iter(sequence)

    def next_code() -> str:
        drawn.append(next(upcoming))
        return drawn[-1]

    monkeypatch.setattr(codes, "random_code", next_code)
    return drawn


def test_a_taken_code_is_never_overwritten(table: Table, monkeypatch: pytest.MonkeyPatch) -> None:
    store = LinkStore(table)
    draw_codes(monkeypatch, "aaaaaaa", "aaaaaaa", "bbbbbbb")

    first = store.create("https://example.org/first")
    second = store.create("https://example.org/second")

    assert (first.code, second.code) == ("aaaaaaa", "bbbbbbb")
    assert store.get("aaaaaaa") == first
    assert store.get("bbbbbbb") == second


def test_create_gives_up_after_the_retry_limit(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = LinkStore(table)
    draw_codes(monkeypatch, *["ccccccc"] * (MAX_CODE_ATTEMPTS + 1))
    store.create("https://example.org/taken")

    with pytest.raises(CodeSpaceExhaustedError):
        store.create("https://example.org/unlucky")


def test_api_answers_503_when_no_code_is_free(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    draw_codes(monkeypatch, *["ddddddd"] * (MAX_CODE_ATTEMPTS + 1))
    LinkStore(table).create("https://example.org/taken")

    response = api.handler(
        {"routeKey": "POST /links", "body": json.dumps({"url": "https://example.org/x"})}, None
    )

    assert response["statusCode"] == 503


def test_other_dynamodb_errors_are_not_retried(
    table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    drawn = draw_codes(monkeypatch, "eeeeeee", "fffffff")
    throttled = ClientError(
        {"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "slow down"}},
        "PutItem",
    )

    def put_item(**_kwargs: object) -> None:
        raise throttled

    store = LinkStore(table)
    monkeypatch.setattr(
        store, "_table", type("Throttled", (), {"put_item": staticmethod(put_item)})
    )

    with pytest.raises(ClientError) as raised:
        store.create("https://example.org/y")

    assert raised.value is throttled
    assert drawn == ["eeeeeee"]
