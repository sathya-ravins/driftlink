"""Links in the single DynamoDB table.

Every item for a link shares the partition key ``LINK#<code>``, so a link and
its click counts come back from one query. The link itself is the ``META`` item.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from driftlink.codes import random_code

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

META = "META"


def link_key(code: str) -> dict[str, str]:
    return {"pk": f"LINK#{code}", "sk": META}


@dataclass(frozen=True)
class Link:
    code: str
    url: str
    created_at: str


class LinkStore:
    def __init__(self, table: Table) -> None:
        self._table = table

    def create(self, url: str) -> Link:
        link = Link(code=random_code(), url=url, created_at=_now_iso())
        self._table.put_item(
            Item={**link_key(link.code), "url": link.url, "created_at": link.created_at}
        )
        return link

    def get(self, code: str) -> Link | None:
        item = self._table.get_item(Key=link_key(code)).get("Item")
        if item is None:
            return None
        return Link(code=code, url=str(item["url"]), created_at=str(item["created_at"]))


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
