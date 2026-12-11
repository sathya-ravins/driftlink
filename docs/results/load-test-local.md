# Redirect load test (local)

Run on 2026-12-11 with `loadtest/run-local.sh` (k6 2.4.0), wrapped in
`tools/safe-run.sh`, so k6 and the API ran at low priority on the efficiency cores of
an Apple M4 (10 cores, 16 GB, macOS 27.2.1). The API was `tools/local_api.py`: the
real Lambda handler behind Python's `ThreadingHTTPServer`, with DynamoDB faked by
moto in the same process and every request serialised by one lock.

Each run creates 50 links, then requests them at random for 60 s at a constant
arrival rate, without following the 302. Raw k6 summaries are in the JSON files next
to this one.

| Target rate | Achieved | Failed | p50 | p95 | p99 | max |
|---:|---:|---:|---:|---:|---:|---:|
| 50/s | 50.6/s | 0 of 3,050 | 6.6 ms | 8.2 ms | 32.3 ms | 199.7 ms |
| 200/s | 171.1/s (1,641 iterations dropped) | 0 of 10,410 | 577.5 ms | 590.3 ms | 767.7 ms | 804.3 ms |

## What this does and does not show

- At 50/s the handler (code check, one GetItem, one PutItem for the click event)
  costs a few milliseconds of Python and moto time.
- The local server tops out at about 170 requests a second. That ceiling is the
  single lock around moto, which is not thread-safe, so requests queue and latency
  climbs to ~0.6 s. It says nothing about Lambda, where each concurrent request gets
  its own execution environment.
- These are not AWS numbers. Real p95 would add API Gateway, Lambda cold starts and
  network round trips to DynamoDB (single-digit ms each), and needs the same script
  run against the deployed API: `k6 run -e API_URL=<api_url> loadtest/redirect.js`.

## First attempt

The first 50/s run failed 27% of requests with connection errors after 0 ms. The
local server used the default listen backlog of 5, so bursts of new connections
were refused, and it also scanned the table for click events on every request.
Raising the backlog to 128 and draining click events only before stats requests
fixed both; those failed numbers are not in the table above.
