"""Unit tests for validators.py."""

import datetime
from pathlib import Path
import sys

# Ensure module can be imported when running pytest directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from validators import (
    clean_attempt_input,
    clean_tags,
    parse_csv_attempt_row,
)
from sample_data import get_sample_attempts


def test_sample_data_attempts_are_all_valid():
    today = datetime.date(2025, 6, 1)
    attempts = get_sample_attempts(today=today)
    assert len(attempts) >= 20
    for idx, raw in enumerate(attempts):
        cleaned, errors = clean_attempt_input(raw, today=today)
        assert errors == [], f"Sample attempt at index {idx} failed validation: {errors}"


def test_clean_tags_normalizes_case_and_whitespace():
    raw = ["  Array ", "DYNAMIC   PROGRAMMING  ", "two pointers"]
    result = clean_tags(raw)
    assert result == ["array", "dynamic programming", "two pointers"]


def test_clean_tags_removes_duplicates_preserving_order():
    raw = ["array", "tree", "array", "binary search", "tree"]
    result = clean_tags(raw)
    assert result == ["array", "tree", "binary search"]


def test_clean_tags_handles_delimited_string_pipe_and_semicolon():
    raw = "array | hash table ; two pointers"
    result = clean_tags(raw)
    assert result == ["array", "hash table", "two pointers"]


def test_clean_tags_drops_empty_elements():
    raw = ["array", "", "   ", "string"]
    result = clean_tags(raw)
    assert result == ["array", "string"]


def test_valid_attempt_passes_all_checks():
    raw = {
        "title": "  Two   Sum  ",
        "number": 1,
        "difficulty": "easy",
        "url": "https://leetcode.com/problems/two-sum/",
        "tags": ["array", "hash table"],
        "attempted_on": "2025-01-01",
        "time_minutes": 25,
        "outcome": "Solved cleanly",
        "notes": "Used a single pass hash map.",
    }
    cleaned, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2))
    assert errors == []
    assert cleaned["title"] == "Two Sum"
    assert cleaned["number"] == 1
    assert cleaned["difficulty"] == "Easy"
    assert cleaned["url"] == "https://leetcode.com/problems/two-sum/"
    assert cleaned["tags"] == ["array", "hash table"]
    assert cleaned["attempted_on"] == datetime.date(2025, 1, 1)
    assert cleaned["time_minutes"] == 25
    assert cleaned["outcome"] == "solved_clean"
    assert cleaned["notes"] == "Used a single pass hash map."


def test_title_required_and_collapsed():
    raw = {"title": "   ", "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2))
    assert any("Problem title is required." in e for e in errors)


def test_title_max_length():
    raw = {"title": "a" * 151, "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2))
    assert any("Title must be at most 150 characters." in e for e in errors)


def test_number_optional_and_allows_none():
    raw = {"title": "Valid Title", "number": "", "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    cleaned, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2))
    assert errors == []
    assert cleaned["number"] is None


def test_number_rejects_zero_and_negative():
    raw_zero = {"title": "Valid Title", "number": 0, "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw_zero, today=datetime.date(2025, 1, 2))
    assert any("positive whole number" in e for e in errors)

    raw_neg = {"title": "Valid Title", "number": -5, "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw_neg, today=datetime.date(2025, 1, 2))
    assert any("positive whole number" in e for e in errors)


def test_number_rejects_decimals_and_text():
    raw_float = {"title": "Valid Title", "number": 1.5, "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw_float, today=datetime.date(2025, 1, 2))
    assert any("positive whole number" in e for e in errors)

    raw_text = {"title": "Valid Title", "number": "abc", "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw_text, today=datetime.date(2025, 1, 2))
    assert any("positive whole number" in e for e in errors)


def test_difficulty_validation():
    raw_invalid = {"title": "Valid", "difficulty": "Insane", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw_invalid, today=datetime.date(2025, 1, 2))
    assert any("Difficulty must be Easy, Medium, or Hard." in e for e in errors)


def test_url_validation():
    raw_bad_url = {"title": "Valid", "difficulty": "Easy", "url": "ftp://bad.com", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw_bad_url, today=datetime.date(2025, 1, 2))
    assert any("URL must start with http:// or https://." in e for e in errors)


def test_tags_requires_at_least_one():
    raw = {"title": "Valid", "difficulty": "Easy", "tags": [], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2))
    assert any("At least one tag is required." in e for e in errors)


def test_tags_max_eight_allowed():
    raw = {"title": "Valid", "difficulty": "Easy", "tags": [f"tag{i}" for i in range(9)], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2))
    assert any("At most 8 tags are allowed." in e for e in errors)


def test_tags_max_length_thirty():
    raw = {"title": "Valid", "difficulty": "Easy", "tags": ["a" * 31], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2))
    assert any("exceeds maximum length of 30 characters" in e for e in errors)


def test_attempted_on_rejects_future_date():
    raw = {"title": "Valid", "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-05", "time_minutes": 10, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2))
    assert any("cannot be in the future" in e for e in errors)


def test_time_minutes_bounds():
    # 0 is rejected
    raw_zero = {"title": "Valid", "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 0, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw_zero, today=datetime.date(2025, 1, 2))
    assert any("Time must be between 1 and 600 minutes." in e for e in errors)

    # 601 is rejected
    raw_over = {"title": "Valid", "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 601, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw_over, today=datetime.date(2025, 1, 2))
    assert any("Time must be between 1 and 600 minutes." in e for e in errors)

    # 600 is accepted
    raw_max = {"title": "Valid", "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 600, "outcome": "solved_clean"}
    _, errors = clean_attempt_input(raw_max, today=datetime.date(2025, 1, 2))
    assert errors == []


def test_outcome_accepts_ui_labels_and_raw_keys():
    for label, expected in [
        ("Solved cleanly", "solved_clean"),
        ("Solved, but struggled", "solved_with_struggle"),
        ("Needed a hint or solution", "needed_hint"),
        ("Could not solve", "failed"),
        ("solved_clean", "solved_clean"),
        ("failed", "failed"),
    ]:
        raw = {"title": "Valid", "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": label}
        cleaned, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2))
        assert errors == []
        assert cleaned["outcome"] == expected


def test_notes_length_limit():
    raw_long_notes = {"title": "Valid", "difficulty": "Easy", "tags": ["array"], "attempted_on": "2025-01-01", "time_minutes": 10, "outcome": "solved_clean", "notes": "x" * 501}
    _, errors = clean_attempt_input(raw_long_notes, today=datetime.date(2025, 1, 2))
    assert any("Notes must be at most 500 characters." in e for e in errors)


def test_clean_attempt_input_require_time_false_permits_none():
    raw = {
        "title": "Valid Problem",
        "difficulty": "Easy",
        "tags": ["array"],
        "attempted_on": "2025-01-01",
        "time_minutes": "",
        "outcome": "solved_clean",
    }
    # When require_time is False, blank time_minutes produces None without errors
    cleaned, errors = clean_attempt_input(raw, today=datetime.date(2025, 1, 2), require_time=False)
    assert errors == []
    assert cleaned["time_minutes"] is None

    # When require_time is True, it errors
    _, errors_required = clean_attempt_input(raw, today=datetime.date(2025, 1, 2), require_time=True)
    assert any("Time must be between 1 and 600 minutes." in e for e in errors_required)


def test_wrong_tries_validation():
    base = {
        "title": "Valid Problem",
        "difficulty": "Easy",
        "tags": ["array"],
        "attempted_on": "2025-01-01",
        "time_minutes": 20,
        "outcome": "solved_clean",
    }

    # Blank/missing -> None
    c1, e1 = clean_attempt_input({**base, "wrong_tries": ""}, today=datetime.date(2025, 1, 2))
    assert e1 == []
    assert c1["wrong_tries"] is None

    # Valid integers 0 and 1000
    c2, e2 = clean_attempt_input({**base, "wrong_tries": 0}, today=datetime.date(2025, 1, 2))
    assert e2 == []
    assert c2["wrong_tries"] == 0

    c3, e3 = clean_attempt_input({**base, "wrong_tries": "3"}, today=datetime.date(2025, 1, 2))
    assert e3 == []
    assert c3["wrong_tries"] == 3

    # Negative integer -> error
    _, e4 = clean_attempt_input({**base, "wrong_tries": -1}, today=datetime.date(2025, 1, 2))
    assert any("whole number between 0 and 1000" in e for e in e4)

    # Over 1000 -> error
    _, e5 = clean_attempt_input({**base, "wrong_tries": 1001}, today=datetime.date(2025, 1, 2))
    assert any("whole number between 0 and 1000" in e for e in e5)

    # Boolean -> error
    _, e6 = clean_attempt_input({**base, "wrong_tries": True}, today=datetime.date(2025, 1, 2))
    assert any("whole number between 0 and 1000" in e for e in e6)


def test_parse_csv_attempt_row_handles_missing_time_and_wrong_tries():
    header = ["title", "difficulty", "tags", "date", "time_minutes", "outcome", "number", "url", "notes", "wrong_tries"]
    col_index = {col: i for i, col in enumerate(header)}

    row = ["Two Sum", "Easy", "array|hash table", "2025-01-01", "", "Solved cleanly", "1", "", "note", "2"]
    cleaned, errors = parse_csv_attempt_row(row, col_index, today=datetime.date(2025, 1, 2))

    assert errors == []
    assert cleaned is not None
    assert cleaned["title"] == "Two Sum"
    assert cleaned["time_minutes"] is None
    assert cleaned["wrong_tries"] == 2


def test_csv_round_trip_with_blank_time_and_wrong_tries():
    # Item 35: CSV export and re-import with blank time_minutes and wrong_tries
    header = ["title", "difficulty", "tags", "date", "time_minutes", "outcome", "number", "url", "notes", "wrong_tries"]
    col_index = {col: i for i, col in enumerate(header)}

    # Exported row has blank time_minutes and wrong_tries=4
    row = ["Course Schedule", "Medium", "graph|bfs", "2025-01-01", "", "Needed a hint or solution", "207", "https://leetcode.com/problems/course-schedule/", "Synced attempt", "4"]
    cleaned, errors = parse_csv_attempt_row(row, col_index, today=datetime.date(2025, 1, 2))

    assert errors == []
    assert cleaned is not None
    assert cleaned["title"] == "Course Schedule"
    assert cleaned["time_minutes"] is None
    assert cleaned["wrong_tries"] == 4
    assert cleaned["outcome"] == "needed_hint"


