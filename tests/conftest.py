from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

import boto3
import pytest
from moto import mock_aws

from driftlink import api

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

TABLE = "driftlink-test"


@pytest.fixture(autouse=True)
def table(monkeypatch: pytest.MonkeyPatch) -> Iterator[Table]:
    monkeypatch.setenv("TABLE_NAME", TABLE)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://drift.example/")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-2")
    # moto intercepts calls, but boto3 still needs credentials to sign them.
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        boto3.client("dynamodb").create_table(
            TableName=TABLE,
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        api.link_store.cache_clear()
        yield boto3.resource("dynamodb").Table(TABLE)
    api.link_store.cache_clear()
