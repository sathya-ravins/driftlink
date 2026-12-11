# 5. AWS managed keys for the table, logs and function settings

Date: 2026-12-10

## Status

Accepted

## Context

Semgrep flags the DynamoDB table, the log groups and the Lambda environment for not
using a customer managed KMS key (CMK). Everything is still encrypted at rest; the
question is who controls the key.

## Decision

Use the AWS owned or service keys. The table holds URLs that people chose to shorten
and anonymous hourly counts, the logs hold request ids, routes and status codes, and
the function environment holds the table name and two tuning numbers. None of it is
personal data or a secret. A CMK costs $1 a month plus requests, more than the rest
of the stack at portfolio traffic, and each log group would need a key policy for the
logs service.

## Consequences

- The findings are suppressed inline with a pointer to this record.
- If the service ever stores something sensitive (owner accounts, private notes), the
  table moves to a CMK first; that is a table replacement, so it is planned, not
  toggled.
