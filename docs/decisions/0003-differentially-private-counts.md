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
- Which hours have a published count must not depend on clicks. The first version left
  empty hours out, so a reader could tell "no clicks" from "at least one click"
  exactly. Changed on 2026-12-22: the stats cover the 24 hours ending two hours ago,
  and the first read of an hour with no count draws a noisy zero and stores it with a
  conditional write. Storing it matters, because fresh noise on every read could be
  averaged away. Doing it on read costs at most 24 writes for a link someone looks at,
  against one write per link per hour in the publish job.
- One gap is left. If clicks reach an hour after its number was shown, the publish job
  adds a second noisy part and the number can change, which reveals that something
  arrived late. It takes a stream delay of about an hour or a failed publish run.
- The guarantee is per click. Repeat visits by one person are not bounded; that would
  need a visitor identifier, which is what this design avoids storing.
