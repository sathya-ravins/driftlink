from __future__ import annotations

from driftlink.fingerprint import hamming_distance, simhash, visible_text

ARTICLE = (
    "The council approved the new cycle lane on Bold Street after a six month"
    " consultation. Work starts in March and the road stays open to buses."
    " Residents raised concerns about parking, which the plan addresses with"
    " two new loading bays near the junction with Concert Square."
)


def test_visible_text_skips_scripts_styles_and_markup() -> None:
    html = """<html><head><title> Bold  Street plan </title>
    <style>p { color: red }</style><script>var build = "a1b2c3";</script></head>
    <body><p>Work starts &amp; ends</p><noscript>enable js</noscript>
    <svg><text>icon</text></svg><p>in March</p></body></html>"""

    assert visible_text(html) == ("Bold Street plan", "Work starts & ends in March")


def test_identical_text_has_identical_fingerprints() -> None:
    assert simhash(ARTICLE) == simhash(ARTICLE)


def test_case_and_spacing_do_not_matter() -> None:
    assert simhash(ARTICLE) == simhash("  " + ARTICLE.upper().replace(" ", "\n  "))


def test_a_small_edit_moves_few_bits_and_a_rewrite_moves_many() -> None:
    small_edit = ARTICLE.replace("March", "April")
    rewrite = (
        "Plans for a cycle lane were withdrawn today. The council said a new"
        " consultation would begin next year, and no work is scheduled."
    )

    assert hamming_distance(simhash(ARTICLE), simhash(small_edit)) < 18
    assert hamming_distance(simhash(ARTICLE), simhash(rewrite)) >= 18


def test_short_and_empty_texts_still_fingerprint() -> None:
    assert simhash("") == 0
    assert simhash("two words") != 0


def test_hamming_distance_counts_differing_bits() -> None:
    assert hamming_distance(0b1011, 0b0010) == 2
