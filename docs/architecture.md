# Architecture

driftlink runs as Lambda functions behind an API Gateway HTTP API, with one
DynamoDB table holding links and click counts.

```mermaid
flowchart LR
    browser([Browser]) -->|POST /links, GET /code, GET stats| apigw[API Gateway HTTP API]
    apigw --> api[api Lambda]
    api --> table[(DynamoDB table)]
    table -->|stream: click events| aggregate[aggregate Lambda]
    aggregate -->|ADD exact_count| table
    scheduler([EventBridge Scheduler, hourly]) --> publish[publish Lambda]
    publish -->|noisy count in, exact count out| table
```

## Table layout

One table, partition key `pk`, sort key `sk`. Everything about a link shares its
partition, so the dashboard reads a link and its counts with one query.

| Item | pk | sk | Attributes |
|------|----|----|------------|
| Link | `LINK#<code>` | `META` | `url`, `created_at` |
| Click event | `CLICK#<uuid>` | `EVENT` | `code`, `hour`, `expires_at` (TTL, 1 day) |
| Open hour | `LINK#<code>` | `OPEN#<hour>` | `exact_count`, `open_hour` (GSI key) |
| Published hour | `LINK#<code>` | `HOUR#<hour>` | `noisy_count` |

The `open-hours` index is keyed on `open_hour`, which only open-hour items carry, so
it stays small and the hourly job finds unpublished counts without a scan.

## Click counts

1. A redirect writes a click event: the code and the UTC hour, nothing about the
   visitor. Each event gets a random partition key, so a link going viral does not
   push all its writes onto one partition. If the write fails, the redirect still
   happens and the click is lost.
2. DynamoDB Streams delivers events in batches to the aggregate function, which adds
   them to the open count for that link and hour, one update per link and hour.
3. Every hour the publish function looks at the previous 24 hours. For each open
   count it adds a noisy copy to the published count and deletes the exact count in
   one transaction, conditional on the exact count not having changed since it was
   read. Clicks that arrive after an hour was published are published later as a
   second noisy part.
4. The stats endpoint returns published counts only. Exact counts are never served.

The noise is discrete Laplace with scale 1/epsilon (default epsilon 1.0), see
[ADR 0003](decisions/0003-differentially-private-counts.md).

### Known limits

- Streams delivery is at least once. If the aggregate function fails partway through
  a batch, Lambda retries the whole batch and some clicks are counted twice. Fixing
  this needs a per-event idempotency record, which doubles the writes per click; with
  noise of a few clicks either way already on every count, I left it.
- Privacy is per click, not per person. Someone who clicks 10 times changes a count
  by 10, and the guarantee for them weakens to 10 x epsilon.
- An hour that stays unpublished for more than 24 hours (the job was down) is not
  picked up again without a manual run with a longer lookback.

## Requests

- `POST /links` validates the body with Pydantic (http and https only, no extra
  fields), refuses links that point back at the shortener, and stores the link
  under a random code with `attribute_not_exists(pk)`. A collision draws a new code;
  after 5 collisions in a row the API answers 503
  ([ADR 0002](decisions/0002-random-short-codes.md)).
- `GET /{code}` checks the code's shape before touching DynamoDB, then answers with
  a 302. A 301 would be cached by browsers indefinitely, so later clicks would never
  reach the service and a changed destination could not be flagged.
