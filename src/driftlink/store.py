"""Links in the single DynamoDB table.

Every item for a link shares the partition key ``LINK#<code>``, so a link and
its click counts come back from one query. The link itself is the ``META`` item.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from typing import TYPE_CHECKING, Any

import boto3
from botocore.exceptions import ClientError

from driftlink import codes

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

META = "META"
# Five draws in a row only collide if the table is close to full; at that point
# failing loudly is better than looping (docs/decisions/0002-random-short-codes.md).
MAX_CODE_ATTEMPTS = 5


class CodeSpaceExhaustedError(RuntimeError):
    """Every attempted code was already taken."""


@cache
def default_table() -> Table:
    return boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def link_key(code: str) -> dict[str, str]:
    return {"pk": f"LINK#{code}", "sk": META}


@dataclass(frozen=True)
class DriftNotice:
    """Why a visitor should see the interstitial before being sent on."""

    gone: bool
    since: str
    baseline_at: str
    baseline_title: str
    baseline_excerpt: str
    current_title: str
    current_excerpt: str
    drift_bits: int


@dataclass(frozen=True)
class Link:
    code: str
    url: str
    created_at: str
    drift: DriftNotice | None = None


class LinkStore:
    def __init__(self, table: Table) -> None:
        self._table = table

    def create(self, url: str) -> Link:
        created_at = _now_iso()
        for _ in range(MAX_CODE_ATTEMPTS):
            link = Link(code=codes.random_code(), url=url, created_at=created_at)
            try:
                # The condition is checked inside DynamoDB as part of the write,
                # so two creates that draw the same code cannot both succeed.
                self._table.put_item(
                    Item={**link_key(link.code), "url": link.url, "created_at": created_at},
                    ConditionExpression="attribute_not_exists(pk)",
                )
            except ClientError as error:
                if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                    raise
                continue
            return link
        raise CodeSpaceExhaustedError(f"no free code after {MAX_CODE_ATTEMPTS} attempts")

    def get(self, code: str) -> Link | None:
        item = self._table.get_item(Key=link_key(code)).get("Item")
        if item is None:
            return None
        return Link(
            code=code,
            url=str(item["url"]),
            created_at=str(item["created_at"]),
            drift=_drift_notice(item),
        )


def _drift_notice(item: dict[str, Any]) -> DriftNotice | None:
    since = item.get("gone_since") or item.get("drifted_at")
    if since is None:
        return None
    return DriftNotice(
        gone="gone_since" in item,
        since=str(since),
        baseline_at=str(item["baseline_at"]),
        baseline_title=str(item.get("baseline_title", "")),
        baseline_excerpt=str(item.get("baseline_excerpt", "")),
        current_title=str(item.get("current_title", "")),
        current_excerpt=str(item.get("current_excerpt", "")),
        drift_bits=int(item.get("drift_bits", 0)),
    )


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
