# 4. Guard the page fetcher against SSRF

Date: 2026-12-10

## Status

Accepted

## Context

The baseline and drift functions fetch any URL someone shortened. Without a guard, a
link to `http://169.254.169.254/` or `http://10.0.0.5/admin` makes our function
request internal addresses and store part of the answer in the excerpt, which the
interstitial then shows to anyone. Lambda outside a VPC has no metadata endpoint, but
the code should not depend on where it is deployed.

## Decision

- Resolve the host and refuse it if any address is not globally routable
  (`ipaddress.is_global`), including IPv4-mapped IPv6 addresses.
- Connect to the checked IP, not the name, sending the name in the Host header and as
  TLS SNI. The certificate is still verified against the name. This closes the gap
  where a second DNS lookup returns an internal address (DNS rebinding).
- Follow redirects in our own loop (at most 5) so every hop is checked.
- Read at most 2 MB, only text and HTML content types, with a 5 s timeout.

## Consequences

- Pages behind proxies that need a specific IP or SNI mismatch fail to fetch; they
  are recorded as check errors.
- `resolve_host` uses the system resolver. A hostile DNS server can still answer with
  a public address it controls, which is fine: that is just an ordinary external page.
