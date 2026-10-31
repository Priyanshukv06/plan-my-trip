import json
import random

import pytest

from app.streaming.day_scanner import DayScanner


def scan_in_pieces(text: str, size: int) -> list[str]:
    scanner = DayScanner()
    found: list[str] = []
    for start in range(0, len(text), size):
        found.extend(scanner.feed(text[start : start + size]))
    assert scanner.text == text
    return found


DOC = {
    "title": 'Trip with "quotes" and {braces} and [brackets]',
    "summary": 'Has a fake key: "days": [{"x": 1}] inside text',
    "meta": {"days": [{"nested": "not a day"}]},
    "days": [
        {"title": "Day {1}", "stops": [{"title": "A \\ backslash", "tip": 'say "hi"'}]},
        {"title": "Day 2", "stops": []},
        {"title": "Day 3 ]}", "stops": [{"title": "x"}, {"title": "y"}]},
    ],
    "tips": ["after days"],
}


@pytest.mark.parametrize("size", [1, 2, 3, 7, 50, 10_000])
def test_finds_exactly_the_top_level_days_whatever_the_chunk_size(size: int) -> None:
    text = json.dumps(DOC)
    days = [json.loads(d) for d in scan_in_pieces(text, size)]
    assert days == DOC["days"]


def test_pretty_printed_json_with_crlf() -> None:
    text = json.dumps(DOC, indent=2).replace("\n", "\r\n")
    assert [json.loads(d) for d in scan_in_pieces(text, 5)] == DOC["days"]


def test_days_are_reported_as_soon_as_they_close() -> None:
    scanner = DayScanner()
    assert scanner.feed('{"days": [{"title": "one"') == []
    assert scanner.feed('}, {"title": "tw') == ['{"title": "one"}']
    assert scanner.feed('o"}]}') == ['{"title": "two"}']


def test_unfinished_day_is_never_reported() -> None:
    assert scan_in_pieces('{"days": [{"title": "cut off", "stops": [{', 4) == []


def test_unicode_escapes_and_random_chunking() -> None:
    doc = {"days": [{"title": "Café \u00e9 \\u00e9 \u65e5\u672c"} for _ in range(5)]}
    text = json.dumps(doc, ensure_ascii=False)
    rng = random.Random(42)
    scanner, found, pos = DayScanner(), [], 0
    while pos < len(text):
        step = rng.randint(1, 9)
        found.extend(scanner.feed(text[pos : pos + step]))
        pos += step
    assert [json.loads(d) for d in found] == doc["days"]


def test_malformed_input_does_not_crash() -> None:
    assert scan_in_pieces("]]}}{{[[", 2) == []
