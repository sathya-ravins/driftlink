# 2. Random short codes instead of a counter

Date: 2026-12-10

## Status

Accepted

## Context

Short codes can come from a global counter (1, 2, 3 ... in base62) or from random
draws. A counter gives the shortest codes and never collides, but it needs a single
atomic counter item that every create call writes to, and it makes codes guessable:
anyone can step through `/1`, `/2`, `/3` and read every link, including ones people
meant to share privately.

## Decision

Each code is 7 base62 characters drawn with `secrets.randbelow(62**7)`, about 3.5
trillion possible codes. The write uses a DynamoDB condition so an existing code is
never overwritten (`attribute_not_exists(pk)`), and a collision means drawing again.

## Consequences

- Codes are 7 characters even for the first link.
- By the birthday bound the chance that a new draw hits an existing code is
  `n / 62**7`: about 1 in 3,500 when the table holds a billion links. A retry
  limit of 5 means a create only fails if 5 draws in a row collide.
- No hot counter item, so create calls spread across partitions.
