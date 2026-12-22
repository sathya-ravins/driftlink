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
    table -->|stream: new links| baseline[baseline Lambda]
    scheduler2([EventBridge Scheduler, daily]) --> driftjob[drift Lambda]
    baseline -->|fetch| web((Destination pages))
    driftjob -->|fetch| web
    baseline -->|fingerprint| table
    driftjob -->|drift_bits, drifted_at, gone_since| table
```

## Table layout

One table, partition key `pk`, sort key `sk`. Everything about a link shares its
partition, so the dashboard reads a link and its counts with one query.

| Item | pk | sk | Attributes |
|------|----|----|------------|
| Link | `LINK#<code>` | `META` | `url`, `created_at`, baseline and last-check fields |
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
4. The stats endpoint returns published counts only, for the 24 hours ending two hours
   ago. The hour that just closed is held back until the publish job has run. An hour
   since the link was created with no published count had no clicks; the first read
   stores a noisy zero for it, so every hour has a number and repeated reads agree.
   Exact counts are never served.

The noise is discrete Laplace with scale 1/epsilon (default epsilon 1.0), see
[ADR 0003](decisions/0003-differentially-private-counts.md).

### Known limits

- Streams delivery is at least once. If the aggregate function fails partway through
  a batch, Lambda retries the whole batch and some clicks are counted twice. Fixing
  this needs a per-event idempotency record, which doubles the writes per click; with
  noise of a few clicks either way already on every count, I left it.
- A count that grows after it was shown reveals that late clicks arrived for that hour,
  though not how many (ADR 0003).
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

## Drift checks

1. A new link reaches the baseline function through the stream. It fetches the page,
   and stores a 64-bit SimHash of the visible text (3-word shingles; scripts, styles
   and SVG ignored), the title and the first 280 characters. Pages that answer with
   an error get no baseline and are never checked.
2. The drift function re-fetches every link with a baseline and stores the Hamming
   distance to the baseline. At 18 bits or more the link is marked drifted
   ([measurements](results/drift-threshold.md)); a 404 or 410 marks it gone. Both
   keep the time they were first seen and clear when the page recovers. Timeouts and
   connection errors are recorded in `check_error` and change nothing else.
3. A redirect for a drifted or gone link answers 200 with an interstitial that shows
   the title and excerpt from when the link was shared next to the latest ones, and a
   link to continue. Page text is HTML-escaped and the response carries a CSP that
   allows no scripts.

Fetching URLs chosen by strangers is an SSRF risk, handled in `fetch.py`
([ADR 0004](decisions/0004-ssrf-guard.md)).

### Known limits

- The drift job scans the whole table and fetches pages one after another, 5 s
  timeout each, so one 15-minute Lambda run covers about 180 slow links. Past that it
  needs a sparse "next check due" index and a fan-out (SQS) to parallel workers.
- Pages that render their text with JavaScript have little visible text in the HTML,
  so their fingerprint says little. Such pages rarely show drift, rather than often.

## Dashboard

`web/` is a SvelteKit 3 app built as static files (adapter-static, SPA fallback),
meant for S3 + CloudFront, that calls the API from the browser:

- `/` shortens a URL and shows the short link in large type, and lists links made in
  this browser (localStorage; the API has no accounts and no "list links" route).
- `/links/{code}` shows the drift state, the last 24 settled hours of published counts
  as a bar chart with a table alternative, and what the noise means in clicks.

Locally, `tools/local_api.py` serves the API Lambda over HTTP with moto in the same
process, and stands in for the stream by draining click events before each request.
