# Architecture

driftlink runs as Lambda functions behind an API Gateway HTTP API, with one
DynamoDB table holding links and click counts.

```mermaid
flowchart LR
    browser([Browser]) -->|POST /links, GET /code| apigw[API Gateway HTTP API]
    apigw --> api[api Lambda]
    api --> table[(DynamoDB table)]
```

## Table layout

One table, partition key `pk`, sort key `sk`. Everything about a link shares its
partition, so the dashboard reads a link and its counts with one query.

| Item | pk | sk | Attributes |
|------|----|----|------------|
| Link | `LINK#<code>` | `META` | `url`, `created_at` |

## Requests

- `POST /links` validates the body with Pydantic (http and https only, no extra
  fields), refuses links that point back at the shortener, and stores the link.
- `GET /{code}` checks the code's shape before touching DynamoDB, then answers with
  a 302. A 301 would be cached by browsers indefinitely, so later clicks would never
  reach the service and a changed destination could not be flagged.
