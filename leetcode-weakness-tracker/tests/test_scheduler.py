"""Unit tests for scheduler.py."""

import datetime
from pathlib import Path
import sys
import pandas as pd

# Ensure module can be imported when running pytest directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scheduler import (
    build_revision_table,
    compute_schedule,
    revision_status,
)


def test_new_problem_clean_solve_due_in_3_days():
    attempts = [(datetime.date(2025, 1, 1), 1, "solved_clean")]
    schedule = compute_schedule(attempts)
    assert schedule is not None
    assert schedule["stage"] == 1
    # stage 1 interval is 3 days: 2025-01-01 + 3 days = 2025-01-04
    assert schedule["due_date"] == datetime.date(2025, 1, 4)
    assert schedule["last_attempt"] == datetime.date(2025, 1, 1)


def test_new_problem_failed_solve_due_in_1_day():
    attempts = [(datetime.date(2025, 1, 1), 1, "failed")]
    schedule = compute_schedule(attempts)
    assert schedule is not None
    assert schedule["stage"] == 0
    # stage 0 interval is 1 day: 2025-01-01 + 1 day = 2025-01-02
    assert schedule["due_date"] == datetime.date(2025, 1, 2)


def test_stage_five_caps_at_five():
    # 5 clean solves reach stage 5, then 6th clean solve stays at stage 5
    attempts = [
        (datetime.date(2025, 1, 1), 1, "solved_clean"),  # stage 1
        (datetime.date(2025, 1, 4), 2, "solved_clean"),  # stage 2
        (datetime.date(2025, 1, 11), 3, "solved_clean"), # stage 3
        (datetime.date(2025, 1, 25), 4, "solved_clean"), # stage 4
        (datetime.date(2025, 2, 24), 5, "solved_clean"), # stage 5
        (datetime.date(2025, 4, 25), 6, "solved_clean"), # stage 5
    ]
    schedule = compute_schedule(attempts)
    assert schedule is not None
    assert schedule["stage"] == 5
    # stage 5 interval is 60 days: 2025-04-25 + 60 days = 2025-06-24
    assert schedule["due_date"] == datetime.date(2025, 6, 24)


def test_stage_zero_needed_hint_stays_at_zero():
    attempts = [(datetime.date(2025, 1, 1), 1, "needed_hint")]
    schedule = compute_schedule(attempts)
    assert schedule is not None
    assert schedule["stage"] == 0
    assert schedule["due_date"] == datetime.date(2025, 1, 2)


def test_solved_with_struggle_leaves_stage_unchanged():
    attempts = [
        (datetime.date(2025, 1, 1), 1, "solved_clean"),         # stage 1
        (datetime.date(2025, 1, 5), 2, "solved_with_struggle"), # stays stage 1
    ]
    schedule = compute_schedule(attempts)
    assert schedule is not None
    assert schedule["stage"] == 1
    # 2025-01-05 + 3 days = 2025-01-08
    assert schedule["due_date"] == datetime.date(2025, 1, 8)


def test_needed_hint_decreases_stage_by_one():
    attempts = [
        (datetime.date(2025, 1, 1), 1, "solved_clean"), # stage 1
        (datetime.date(2025, 1, 5), 2, "solved_clean"), # stage 2
        (datetime.date(2025, 1, 15), 3, "needed_hint"), # drops to stage 1
    ]
    schedule = compute_schedule(attempts)
    assert schedule is not None
    assert schedule["stage"] == 1
    # 2025-01-15 + 3 days = 2025-01-18
    assert schedule["due_date"] == datetime.date(2025, 1, 18)


def test_failed_resets_stage_to_zero():
    attempts = [
        (datetime.date(2025, 1, 1), 1, "solved_clean"), # stage 1
        (datetime.date(2025, 1, 5), 2, "solved_clean"), # stage 2
        (datetime.date(2025, 1, 15), 3, "failed"),      # resets to stage 0
    ]
    schedule = compute_schedule(attempts)
    assert schedule is not None
    assert schedule["stage"] == 0
    # 2025-01-15 + 1 day = 2025-01-16
    assert schedule["due_date"] == datetime.date(2025, 1, 16)


def test_out_of_order_attempts_give_same_result_as_in_order():
    in_order = [
        (datetime.date(2025, 1, 1), 1, "solved_clean"),
        (datetime.date(2025, 1, 5), 2, "solved_clean"),
        (datetime.date(2025, 1, 15), 3, "failed"),
    ]
    out_of_order = [
        (datetime.date(2025, 1, 15), 3, "failed"),
        (datetime.date(2025, 1, 1), 1, "solved_clean"),
        (datetime.date(2025, 1, 5), 2, "solved_clean"),
    ]
    assert compute_schedule(in_order) == compute_schedule(out_of_order)


def test_two_attempts_on_same_date_ordered_by_attempt_id():
    # attempt_id 1 is clean (stage 1), attempt_id 2 on same day is failed (stage 0)
    attempts = [
        (datetime.date(2025, 1, 1), 2, "failed"),
        (datetime.date(2025, 1, 1), 1, "solved_clean"),
    ]
    schedule = compute_schedule(attempts)
    assert schedule is not None
    assert schedule["stage"] == 0


def test_compute_schedule_empty_returns_none():
    assert compute_schedule([]) is None


def test_revision_status_overdue_due_today_upcoming():
    today = datetime.date(2025, 1, 10)
    assert revision_status(datetime.date(2025, 1, 9), today) == "Overdue"
    assert revision_status(datetime.date(2025, 1, 10), today) == "Due today"
    assert revision_status(datetime.date(2025, 1, 11), today) == "Upcoming"


def test_build_revision_table_empty():
    empty_df = pd.DataFrame(columns=[
        "attempt_id", "problem_id", "number", "title", "difficulty",
        "url", "tags", "attempted_on", "time_minutes", "outcome", "notes"
    ])
    table = build_revision_table(empty_df, datetime.date(2025, 1, 10))
    assert table.empty
    expected_cols = [
        "problem_id", "number", "title", "difficulty", "url",
        "tags", "stage", "due_date", "status", "days_overdue"
    ]
    assert list(table.columns) == expected_cols


def test_build_revision_table_populated():
    df = pd.DataFrame([
        {
            "attempt_id": 1,
            "problem_id": 101,
            "number": 1,
            "title": "Two Sum",
            "difficulty": "Easy",
            "url": None,
            "tags": ["array", "hash table"],
            "attempted_on": datetime.date(2025, 1, 1),
            "time_minutes": 20,
            "outcome": "solved_clean",
            "notes": None,
        },
        {
            "attempt_id": 2,
            "problem_id": 102,
            "number": 2,
            "title": "Add Two Numbers",
            "difficulty": "Medium",
            "url": None,
            "tags": ["linked list"],
            "attempted_on": datetime.date(2025, 1, 9),
            "time_minutes": 35,
            "outcome": "failed",
            "notes": None,
        },
    ])
    today = datetime.date(2025, 1, 10)
    table = build_revision_table(df, today)
    assert len(table) == 2
    # Two Sum: clean solve on Jan 1 -> stage 1 -> due Jan 4 -> overdue by 6 days
    two_sum = table[table["problem_id"] == 101].iloc[0]
    assert two_sum["stage"] == 1
    assert two_sum["status"] == "Overdue"
    assert two_sum["days_overdue"] == 6

    # Add Two Numbers: failed on Jan 9 -> stage 0 -> due Jan 10 -> Due today
    add_two = table[table["problem_id"] == 102].iloc[0]
    assert add_two["stage"] == 0
    assert add_two["status"] == "Due today"
    assert add_two["days_overdue"] == 0


def test_old_attempts_years_ago_work_with_scheduler():
    # Item 36: Old attempt dates (e.g. 5 years ago) compute schedule and overdue days correctly
    old_date = datetime.date(2020, 1, 1)
    attempts = [(old_date, 1, "solved_clean")]
    schedule = compute_schedule(attempts)
    assert schedule is not None
    assert schedule["stage"] == 1
    assert schedule["due_date"] == datetime.date(2020, 1, 4)

    today = datetime.date(2025, 1, 1)
    status = revision_status(schedule["due_date"], today)
    assert status == "Overdue"

    df = pd.DataFrame([{
        "attempt_id": 1,
        "problem_id": 1,
        "number": 1,
        "title": "Ancient Problem",
        "difficulty": "Easy",
        "url": None,
        "tags": ["array"],
        "attempted_on": old_date,
        "time_minutes": 20,
        "outcome": "solved_clean",
        "notes": None,
    }])
    table = build_revision_table(df, today)
    assert len(table) == 1
    assert table.iloc[0]["days_overdue"] > 1800

