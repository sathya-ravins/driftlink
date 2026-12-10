"""Page fingerprints that change a little when the page changes a little.

SimHash (Charikar, 2002): every 3-word shingle of the page's visible text is
hashed to 64 bits; each bit position takes a vote across shingles (+1 if the
bit is set, -1 if not) and the fingerprint keeps the sign of each total. Two
pages that share most shingles end up with fingerprints a few bits apart, so
the Hamming distance between fingerprints measures how much the text changed.
"""

from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser

BITS = 64
SHINGLE_WORDS = 3
# Text inside these tags is never shown as page content, and scripts change on
# every deploy (bundle hashes, nonces), which would read as constant drift.
HIDDEN_TAGS = frozenset({"script", "style", "noscript", "template", "svg"})
WORD = re.compile(r"\w+")


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._hidden_depth = 0
        self._in_title = False
        self.title = ""
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
        elif tag in HIDDEN_TAGS:
            self._hidden_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag in HIDDEN_TAGS and self._hidden_depth:
            self._hidden_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif not self._hidden_depth:
            self.chunks.append(data)


def visible_text(html: str) -> tuple[str, str]:
    """Return (title, body text) with whitespace collapsed."""
    parser = _VisibleText()
    parser.feed(html)
    parser.close()
    return " ".join(parser.title.split()), " ".join(" ".join(parser.chunks).split())


def _shingles(text: str) -> list[str]:
    words = WORD.findall(text.lower())
    if len(words) < SHINGLE_WORDS:
        return [" ".join(words)] if words else []
    return [" ".join(words[i : i + SHINGLE_WORDS]) for i in range(len(words) - SHINGLE_WORDS + 1)]


def simhash(text: str) -> int:
    votes = [0] * BITS
    for shingle in _shingles(text):
        # blake2b, not Python's hash(): hash() is salted per process, so the
        # same page would get a different fingerprint on every Lambda cold start.
        value = int.from_bytes(hashlib.blake2b(shingle.encode(), digest_size=8).digest())
        for bit in range(BITS):
            votes[bit] += 1 if value >> bit & 1 else -1
    return sum(1 << bit for bit in range(BITS) if votes[bit] > 0)


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()
