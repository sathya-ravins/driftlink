# 3. Publish click counts with discrete Laplace noise

Date: 2026-12-10

## Status

Accepted

## Context

Link owners want to know how often a link was used and when. The usual way is to
log each click with IP address, user agent and referrer, which is personal data
under UK GDPR and has to be secured, retained and deleted on request. Hourly totals
without visitor data are much safer, but a total can still single someone out: if a
link was shared with one person, a count of 1 at 14:00 says when they opened it.

## Decision

- Store no visitor data at all. Click events hold the code and the hour only and
  expire after a day.
- Publish each hourly count once, after the hour closes, with noise drawn from the
  discrete Laplace distribution, `P(k) ∝ exp(-epsilon |k|)`, epsilon = 1.0 by
  default (`PRIVACY_EPSILON`). One click moves a count by 1, so this is
  epsilon-differentially private per click.
- Use integer noise from `random.SystemRandom`. Floating-point Laplace samples can
  leak the true value through their low bits (Mironov, "On significance of the least
  significant bits for differential privacy", CCS 2012).
- Delete the exact count when publishing, and never serve it.
- Clamp negative results to 0. That is post-processing, so it costs no privacy, but
  it biases small counts upwards.

## Consequences

- With epsilon = 1 the noise has standard deviation about 1.4 clicks per hour. That
  hides whether one visit happened while leaving busy hours readable.
- Totals over many hours add the noise of each hour; over 100 hours the error is
  about 14 clicks either way.
- The current hour is not shown until it closes.
- Which hours have a published count is not hidden. An hour with no clicks never
  gets an open count, so it is never published, and the stats endpoint simply leaves
  it out; an hour with one click is published, possibly as 0. Someone watching the
  stats can therefore tell "no clicks" from "at least one click" exactly. Closing
  this needs a published count, with noise, for every hour of every link, either
  written by the hourly job (one write per link per hour) or derived at read time
  from a keyed hash of code and hour so repeated reads return the same noise. This
  is the main gap in the design and the next thing to fix.
- The guarantee is per click. Repeat visits by one person are not bounded; that would
  need a visitor identifier, which is what this design avoids storing.
