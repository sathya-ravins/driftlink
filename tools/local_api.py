"""Run the API Lambda locally over HTTP, against DynamoDB faked by moto.

API Gateway is replaced by a small translation from HTTP requests to payload
format 2.0 events, so the dashboard and the k6 load test exercise the same
handler code that runs in Lambda. Click events are moved into hourly counts
in-process, standing in for the stream, just before a stats request is answered.

    uv run python tools/local_api.py [--port 8787] [--demo]

--demo adds two links with a day of synthetic clicks, so the dashboard has
something to draw. Those counts are made up for display and are not results.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import random
import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from typing import Any
from urllib.parse import urlsplit

TABLE = "driftlink-local"
STATS_PATH = re.compile(r"^/links/([^/]+)/stats$")
CODE_PATH = re.compile(r"^/([^/]+)$")

os.environ.setdefault("AWS_DEFAULT_REGION", "eu-west-2")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "local")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "local")
os.environ.setdefault("TABLE_NAME", TABLE)

import boto3  # noqa: E402  (credentials above must be set before boto3 is used)
from moto import mock_aws  # noqa: E402

from driftlink import api, clicks, store  # noqa: E402

# moto keeps state in process memory and is not thread-safe, so requests are
# handled one at a time even though the server accepts connections in parallel.
handler_lock = Lock()


def create_table() -> None:
    boto3.client("dynamodb").create_table(
        TableName=TABLE,
        KeySchema=[
            {"AttributeName": "pk", "KeyType": "HASH"},
            {"AttributeName": "sk", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "pk", "AttributeType": "S"},
            {"AttributeName": "sk", "AttributeType": "S"},
            {"AttributeName": "open_hour", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": clicks.OPEN_HOURS_INDEX,
                "KeySchema": [{"AttributeName": "open_hour", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )


def drain_click_events() -> None:
    """Stand-in for DynamoDB Streams: move click events into open hourly counts."""
    table = store.default_table()
    events = table.scan(
        FilterExpression="begins_with(pk, :prefix)",
        ExpressionAttributeValues={":prefix": clicks.EVENT_PREFIX},
    )["Items"]
    counts: Counter[tuple[str, str]] = Counter((str(e["code"]), str(e["hour"])) for e in events)
    clicks.add_to_open_counts(table, counts)
    for event in events:
        table.delete_item(Key={"pk": event["pk"], "sk": event["sk"]})


def seed_demo() -> None:
    table = store.default_table()
    link_store = api.link_store()
    rng = random.Random(42)
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    for url, daily_peak in (
        ("https://www.legislation.gov.uk/ukpga/2018/12/contents", 30),
        ("https://docs.python.org/3/library/secrets.html", 8),
    ):
        link = link_store.create(url)
        # Older than the chart, so its quiet hours get counts like a real link's.
        table.update_item(
            Key=store.link_key(link.code),
            UpdateExpression="SET created_at = :created",
            ExpressionAttributeValues={":created": (now - timedelta(days=2)).isoformat()},
        )
        counts: Counter[tuple[str, str]] = Counter()
        for hours_back in range(1, clicks.PUBLISH_LOOKBACK_HOURS + 1):
            hour = now - timedelta(hours=hours_back)
            daytime = 8 <= hour.hour <= 20
            counts[link.code, clicks.hour_bucket(hour)] = rng.randint(
                0, daily_peak if daytime else 3
            )
        clicks.add_to_open_counts(table, +counts)
        print(f"demo link {link.code} -> {url}", flush=True)
    clicks.publish_closed_hours(table, now, clicks.privacy_epsilon())


class LocalServer(ThreadingHTTPServer):
    quiet = False
    # The default listen backlog of 5 refuses connections as soon as a load
    # test opens more than a handful at once.
    request_queue_size = 128


class LambdaProxy(BaseHTTPRequestHandler):
    server_version = "driftlink-local"

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if match := STATS_PATH.match(path):
            self._invoke("GET /links/{code}/stats", {"code": match[1]})
        elif match := CODE_PATH.match(path):
            self._invoke("GET /{code}", {"code": match[1]})
        else:
            self._invoke("GET /", {})

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        route = "POST /links" if urlsplit(self.path).path == "/links" else "POST /"
        self._invoke(route, {}, body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _invoke(self, route: str, path_parameters: dict[str, str], body: str = "") -> None:
        event: dict[str, Any] = {
            "routeKey": route,
            "pathParameters": path_parameters,
            "body": body,
            "isBase64Encoded": False,
        }
        with handler_lock:
            # Only the stats route reads counts, so only it waits for the
            # stand-in stream; redirects stay as cheap as they are in Lambda.
            if route == "GET /links/{code}/stats":
                drain_click_events()
            response = api.handler(event, None)
        payload = str(response.get("body", "")).encode()
        self.send_response(int(response["statusCode"]))
        for name, value in response.get("headers", {}).items():
            self.send_header(name, value)
        self._cors()
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _cors(self) -> None:
        # Same settings as the API Gateway CORS block in infra/api.tf.
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-allow-methods", "GET, POST")
        self.send_header("access-control-allow-headers", "content-type")

    def log_message(self, format: str, *args: Any) -> None:
        if not (isinstance(self.server, LocalServer) and self.server.quiet):
            super().log_message(format, *args)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--demo", action="store_true", help="seed two links with demo clicks")
    parser.add_argument("--quiet", action="store_true", help="no per-request log lines")
    args = parser.parse_args()
    os.environ.setdefault("PUBLIC_BASE_URL", f"http://127.0.0.1:{args.port}")

    with mock_aws():
        create_table()
        if args.demo:
            seed_demo()
        server = LocalServer(("127.0.0.1", args.port), LambdaProxy)
        server.quiet = args.quiet
        print(f"driftlink API on http://127.0.0.1:{args.port}", flush=True)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()


if __name__ == "__main__":
    main()
