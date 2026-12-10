from __future__ import annotations

import pytest

from driftlink.codes import (
    ALPHABET,
    CODE_LENGTH,
    decode_base62,
    encode_base62,
    is_valid_code,
    random_code,
)


@pytest.mark.parametrize(
    ("number", "code"),
    [(0, "0"), (9, "9"), (10, "A"), (61, "z"), (62, "10"), (62**3 - 1, "zzz")],
)
def test_base62_known_values(number: int, code: str) -> None:
    assert encode_base62(number) == code
    assert decode_base62(code) == number


def test_base62_round_trips_large_numbers() -> None:
    for number in (12345678901234, 2**64, 62**7 - 1):
        assert decode_base62(encode_base62(number)) == number


def test_negative_numbers_are_rejected() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        encode_base62(-1)


def test_decode_rejects_characters_outside_the_alphabet() -> None:
    with pytest.raises(ValueError, match="not a base62 digit"):
        decode_base62("ab-c")


def test_random_codes_have_fixed_length_and_valid_digits() -> None:
    codes = {random_code() for _ in range(500)}
    assert all(len(code) == CODE_LENGTH and set(code) <= set(ALPHABET) for code in codes)
    # 500 draws from 3.5 trillion: a repeat here means the generator is broken.
    assert len(codes) == 500


@pytest.mark.parametrize(
    ("code", "valid"),
    [("abc1234", True), ("abc123", False), ("abc12345", False), ("abc-123", False), ("", False)],
)
def test_is_valid_code(code: str, valid: bool) -> None:
    assert is_valid_code(code) is valid
