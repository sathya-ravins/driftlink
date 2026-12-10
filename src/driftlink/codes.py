"""Short codes: random numbers written in base62."""

from __future__ import annotations

import secrets

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
# 62**7 is about 3.5 trillion codes, so random draws rarely collide until the
# table holds billions of links (see docs/decisions/0002-random-short-codes.md).
CODE_LENGTH = 7
CODE_SPACE = len(ALPHABET) ** CODE_LENGTH


def encode_base62(number: int) -> str:
    if number < 0:
        raise ValueError("base62 encodes non-negative integers only")
    digits = []
    while True:
        number, remainder = divmod(number, len(ALPHABET))
        digits.append(ALPHABET[remainder])
        if number == 0:
            return "".join(reversed(digits))


def decode_base62(code: str) -> int:
    number = 0
    for char in code:
        index = ALPHABET.find(char)
        if index < 0:
            raise ValueError(f"{char!r} is not a base62 digit")
        number = number * len(ALPHABET) + index
    return number


def random_code() -> str:
    # secrets, not random: codes must not be guessable from earlier ones, or
    # anyone could walk the table and read every private link.
    return encode_base62(secrets.randbelow(CODE_SPACE)).rjust(CODE_LENGTH, ALPHABET[0])


def is_valid_code(code: str) -> bool:
    return len(code) == CODE_LENGTH and all(char in ALPHABET for char in code)
