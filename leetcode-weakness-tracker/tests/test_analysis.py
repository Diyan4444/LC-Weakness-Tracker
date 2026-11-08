"""Unit tests for analysis.py."""

import datetime
import math
from pathlib import Path
import sys
import pandas as pd

# Ensure module can be imported when running pytest directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analysis import (
    attempt_effort,
    build_tag_table,
)


def test_empty_attempts_df_returns_empty_table_with_correct_columns():
    empty_df = pd.DataFrame(columns=[
        "attempt_id", "problem_id", "number", "title", "difficulty",
        "url", "tags", "attempted_on", "time_minutes", "outcome", "notes"
    ])
    today = datetime.date(2025, 1, 10)
    result = build_tag_table(empty_df, today)
    assert result.empty
    expected_cols = [
        "tag", "total_attempts", "attempts_used", "outcome_penalty",
        "slowness", "staleness", "score", "label"
    ]
    assert list(result.columns) == expected_cols


def test_three_clean_fast_solves_scores_strong():
    today = datetime.date(2025, 1, 10)
    # 3 clean solves on Easy (15 min expected) in 5 minutes, recent dates
    df = pd.DataFrame([
        {
            "attempt_id": 1,
            "problem_id": 1,
            "title": "Problem 1",
            "difficulty": "Easy",
            "tags": ["array"],
            "attempted_on": datetime.date(2025, 1, 10),
            "time_minutes": 5,
            "outcome": "solved_clean",
        },
        {
            "attempt_id": 2,
            "problem_id": 2,
            "title": "Problem 2",
            "difficulty": "Easy",
            "tags": ["array"],
            "attempted_on": datetime.date(2025, 1, 9),
            "time_minutes": 5,
            "outcome": "solved_clean",
        },
        {
            "attempt_id": 3,
            "problem_id": 3,
            "title": "Problem 3",
            "difficulty": "Easy",
            "tags": ["array"],
            "attempted_on": datetime.date(2025, 1, 8),
            "time_minutes": 5,
            "outcome": "solved_clean",
        },
    ])
    result = build_tag_table(df, today)
    assert len(result) == 1
    row = result.iloc[0]
    assert row["tag"] == "array"
    assert row["total_attempts"] == 3
    assert row["attempts_used"] == 3
    assert row["label"] == "Strong"
    assert row["score"] < 35.0


def test_three_failures_on_hard_with_long_times_scores_weak():
    today = datetime.date(2025, 1, 10)
    # 3 failures on Hard (45 min expected) with 90+ minutes (max capped slowness), 60+ days ago
    df = pd.DataFrame([
        {
            "attempt_id": 1,
            "problem_id": 1,
            "title": "Hard 1",
            "difficulty": "Hard",
            "tags": ["dynamic programming"],
            "attempted_on": datetime.date(2024, 10, 1),
            "time_minutes": 100,
            "outcome": "failed",
        },
        {
            "attempt_id": 2,
            "problem_id": 2,
            "title": "Hard 2",
            "difficulty": "Hard",
            "tags": ["dynamic programming"],
            "attempted_on": datetime.date(2024, 10, 2),
            "time_minutes": 120,
            "outcome": "failed",
        },
        {
            "attempt_id": 3,
            "problem_id": 3,
            "title": "Hard 3",
            "difficulty": "Hard",
            "tags": ["dynamic programming"],
            "attempted_on": datetime.date(2024, 10, 3),
            "time_minutes": 95,
            "outcome": "failed",
        },
    ])
    result = build_tag_table(df, today)
    assert len(result) == 1
    row = result.iloc[0]
    assert row["tag"] == "dynamic programming"
    assert row["label"] == "Weak"
    assert row["score"] >= 60.0


def test_tag_with_two_attempts_shows_not_enough_data():
    today = datetime.date(2025, 1, 10)
    df = pd.DataFrame([
        {
            "attempt_id": 1,
            "problem_id": 1,
            "title": "Graph 1",
            "difficulty": "Medium",
            "tags": ["graph"],
            "attempted_on": datetime.date(2025, 1, 9),
            "time_minutes": 30,
            "outcome": "failed",
        },
        {
            "attempt_id": 2,
            "problem_id": 2,
            "title": "Graph 2",
            "difficulty": "Medium",
            "tags": ["graph"],
            "attempted_on": datetime.date(2025, 1, 10),
            "time_minutes": 30,
            "outcome": "failed",
        },
    ])
    result = build_tag_table(df, today)
    assert len(result) == 1
    row = result.iloc[0]
    assert row["tag"] == "graph"
    assert row["total_attempts"] == 2
    assert row["label"] == "Not enough data"
    assert math.isnan(row["score"])


def test_problem_with_two_tags_counts_toward_both_tags():
    today = datetime.date(2025, 1, 10)
    df = pd.DataFrame([
        {
            "attempt_id": 1,
            "problem_id": 1,
            "title": "Combo Problem",
            "difficulty": "Medium",
            "tags": ["two pointers", "sliding window"],
            "attempted_on": datetime.date(2025, 1, 10),
            "time_minutes": 25,
            "outcome": "solved_clean",
        }
    ])
    result = build_tag_table(df, today)
    assert len(result) == 2
    tags_found = set(result["tag"])
    assert tags_found == {"two pointers", "sliding window"}
    assert result[result["tag"] == "two pointers"].iloc[0]["total_attempts"] == 1
    assert result[result["tag"] == "sliding window"].iloc[0]["total_attempts"] == 1


def test_only_latest_ten_attempts_used_when_twelve_exist():
    today = datetime.date(2025, 1, 15)
    # 2 old attempts that were failed, followed by 10 clean solves
    records = []
    # Oldest attempts (should be ignored): failed
    records.append({
        "attempt_id": 1,
        "problem_id": 1,
        "title": "Old 1",
        "difficulty": "Medium",
        "tags": ["binary search"],
        "attempted_on": datetime.date(2025, 1, 1),
        "time_minutes": 90,
        "outcome": "failed",
    })
    records.append({
        "attempt_id": 2,
        "problem_id": 2,
        "title": "Old 2",
        "difficulty": "Medium",
        "tags": ["binary search"],
        "attempted_on": datetime.date(2025, 1, 2),
        "time_minutes": 90,
        "outcome": "failed",
    })
    # 10 recent attempts: clean fast solves
    for i in range(3, 13):
        records.append({
            "attempt_id": i,
            "problem_id": i,
            "title": f"Recent {i}",
            "difficulty": "Medium",
            "tags": ["binary search"],
            "attempted_on": datetime.date(2025, 1, 10),
            "time_minutes": 15,
            "outcome": "solved_clean",
        })

    df = pd.DataFrame(records)
    result = build_tag_table(df, today)
    assert len(result) == 1
    row = result.iloc[0]
    assert row["total_attempts"] == 12
    assert row["attempts_used"] == 10
    # Outcome penalty over the 10 used attempts is purely 0.0 because the 2 failed ones were trimmed
    assert row["outcome_penalty"] == 0.0


def test_sorting_order_scored_descending_then_insufficient_alphabetical():
    today = datetime.date(2025, 1, 10)
    # Create 3 tags with scores and 2 tags with insufficient data
    df = pd.DataFrame([
        # Tag "weak_tag": 3 failures -> high score
        {"attempt_id": 1, "problem_id": 1, "title": "P1", "difficulty": "Hard", "tags": ["weak_tag"], "attempted_on": datetime.date(2024, 10, 1), "time_minutes": 90, "outcome": "failed"},
        {"attempt_id": 2, "problem_id": 2, "title": "P2", "difficulty": "Hard", "tags": ["weak_tag"], "attempted_on": datetime.date(2024, 10, 2), "time_minutes": 90, "outcome": "failed"},
        {"attempt_id": 3, "problem_id": 3, "title": "P3", "difficulty": "Hard", "tags": ["weak_tag"], "attempted_on": datetime.date(2024, 10, 3), "time_minutes": 90, "outcome": "failed"},
        # Tag "strong_tag": 3 clean fast solves -> low score
        {"attempt_id": 4, "problem_id": 4, "title": "P4", "difficulty": "Easy", "tags": ["strong_tag"], "attempted_on": datetime.date(2025, 1, 10), "time_minutes": 5, "outcome": "solved_clean"},
        {"attempt_id": 5, "problem_id": 5, "title": "P5", "difficulty": "Easy", "tags": ["strong_tag"], "attempted_on": datetime.date(2025, 1, 10), "time_minutes": 5, "outcome": "solved_clean"},
        {"attempt_id": 6, "problem_id": 6, "title": "P6", "difficulty": "Easy", "tags": ["strong_tag"], "attempted_on": datetime.date(2025, 1, 10), "time_minutes": 5, "outcome": "solved_clean"},
        # Tag "beta_few": 1 attempt -> insufficient
        {"attempt_id": 7, "problem_id": 7, "title": "P7", "difficulty": "Easy", "tags": ["beta_few"], "attempted_on": datetime.date(2025, 1, 10), "time_minutes": 10, "outcome": "solved_clean"},
        # Tag "alpha_few": 1 attempt -> insufficient
        {"attempt_id": 8, "problem_id": 8, "title": "P8", "difficulty": "Easy", "tags": ["alpha_few"], "attempted_on": datetime.date(2025, 1, 10), "time_minutes": 10, "outcome": "solved_clean"},
    ])
    result = build_tag_table(df, today)
    tags_order = list(result["tag"])
    # weak_tag comes first (highest score), then strong_tag, then alpha_few, then beta_few
    assert tags_order == ["weak_tag", "strong_tag", "alpha_few", "beta_few"]


def test_attempt_effort_unit():
    # 15 min on Easy (expected 15) -> ratio 1.0 -> 0.5
    assert attempt_effort(15, None, "Easy") == 0.5
    # 45 min on Easy (expected 15) -> ratio 3.0 capped at 2.0 -> 1.0
    assert attempt_effort(45, None, "Easy") == 1.0
    # None time, 3 wrong tries (cap 6) -> 3 / 6 = 0.5
    assert attempt_effort(None, 3, "Medium") == 0.5
    # None time, 10 wrong tries -> capped at 6 / 6 = 1.0
    assert attempt_effort(None, 10, "Medium") == 1.0
    # Both None -> None
    assert attempt_effort(None, None, "Medium") is None


def test_analysis_works_with_nan_time_minutes_all_some_none():
    today = datetime.date(2025, 1, 10)

    # 1. All attempts have NaN time_minutes (e.g. all synced attempts with wrong_tries)
    df_all_nan = pd.DataFrame([
        {"attempt_id": 1, "problem_id": 1, "title": "P1", "difficulty": "Medium", "tags": ["dp"], "attempted_on": today, "time_minutes": float("nan"), "wrong_tries": 3, "outcome": "solved_with_struggle"},
        {"attempt_id": 2, "problem_id": 2, "title": "P2", "difficulty": "Medium", "tags": ["dp"], "attempted_on": today, "time_minutes": None, "wrong_tries": 0, "outcome": "solved_clean"},
        {"attempt_id": 3, "problem_id": 3, "title": "P3", "difficulty": "Medium", "tags": ["dp"], "attempted_on": today, "time_minutes": float("nan"), "wrong_tries": 6, "outcome": "failed"},
    ])
    res_all_nan = build_tag_table(df_all_nan, today)
    assert len(res_all_nan) == 1
    assert not math.isnan(res_all_nan.iloc[0]["score"])
    # slowness should be mean of (3/6, 0/6, 6/6) = (0.5 + 0.0 + 1.0) / 3 = 0.5
    assert round(res_all_nan.iloc[0]["slowness"], 2) == 0.5

    # 2. Some attempts have NaN time_minutes (mixed manual and synced)
    df_some_nan = pd.DataFrame([
        {"attempt_id": 1, "problem_id": 1, "title": "P1", "difficulty": "Medium", "tags": ["tree"], "attempted_on": today, "time_minutes": 30, "wrong_tries": None, "outcome": "solved_clean"},
        {"attempt_id": 2, "problem_id": 2, "title": "P2", "difficulty": "Medium", "tags": ["tree"], "attempted_on": today, "time_minutes": float("nan"), "wrong_tries": 0, "outcome": "solved_clean"},
        {"attempt_id": 3, "problem_id": 3, "title": "P3", "difficulty": "Medium", "tags": ["tree"], "attempted_on": today, "time_minutes": 15, "wrong_tries": None, "outcome": "solved_clean"},
    ])
    res_some_nan = build_tag_table(df_some_nan, today)
    assert len(res_some_nan) == 1
    assert not math.isnan(res_some_nan.iloc[0]["score"])

    # 3. None have NaN time_minutes (all manual)
    df_none_nan = pd.DataFrame([
        {"attempt_id": 1, "problem_id": 1, "title": "P1", "difficulty": "Medium", "tags": ["graph"], "attempted_on": today, "time_minutes": 30, "wrong_tries": None, "outcome": "solved_clean"},
        {"attempt_id": 2, "problem_id": 2, "title": "P2", "difficulty": "Medium", "tags": ["graph"], "attempted_on": today, "time_minutes": 30, "wrong_tries": None, "outcome": "solved_clean"},
        {"attempt_id": 3, "problem_id": 3, "title": "P3", "difficulty": "Medium", "tags": ["graph"], "attempted_on": today, "time_minutes": 30, "wrong_tries": None, "outcome": "solved_clean"},
    ])
    res_none_nan = build_tag_table(df_none_nan, today)
    assert len(res_none_nan) == 1
    assert not math.isnan(res_none_nan.iloc[0]["score"])

