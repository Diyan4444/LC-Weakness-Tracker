"""Spaced repetition scheduling logic for LeetCode problem revisions."""

from __future__ import annotations

import datetime
from typing import Any
import pandas as pd

# Days to wait before the next revision for stages 0 through 5
INTERVALS_DAYS: list[int] = [1, 3, 7, 14, 30, 60]

# Maximum stage representing mastery of a problem
MAX_STAGE: int = 5


def compute_schedule(
    attempts: list[tuple[datetime.date, int, str]]
) -> dict[str, Any] | None:
    """Compute the current stage and next revision due date for a problem.

    Replays all attempts for a problem in chronological order (breaking ties
    by attempt_id). The stage adjusts based on performance:
      - solved_clean: stage increases by 1 (up to MAX_STAGE)
      - solved_with_struggle: stage stays unchanged
      - needed_hint: stage decreases by 1 (down to 0)
      - failed: stage resets to 0

    Returns a dict with 'stage', 'due_date', and 'last_attempt', or None if empty.
    """
    if not attempts:
        return None

    # Sort primarily by date, secondarily by attempt_id for deterministic order
    sorted_attempts = sorted(attempts, key=lambda a: (a[0], a[1]))

    stage = 0
    due_date = None
    last_attempt_date = None

    for attempt_date, _, outcome in sorted_attempts:
        if outcome == "solved_clean":
            stage = min(stage + 1, MAX_STAGE)
        elif outcome == "solved_with_struggle":
            stage = stage
        elif outcome == "needed_hint":
            stage = max(stage - 1, 0)
        elif outcome == "failed":
            stage = 0

        interval_days = INTERVALS_DAYS[stage]
        due_date = attempt_date + datetime.timedelta(days=interval_days)
        last_attempt_date = attempt_date

    return {
        "stage": stage,
        "due_date": due_date,
        "last_attempt": last_attempt_date,
    }


def revision_status(due_date: datetime.date, today: datetime.date) -> str:
    """Determine whether a due date is Overdue, Due today, or Upcoming."""
    if due_date < today:
        return "Overdue"
    if due_date == today:
        return "Due today"
    return "Upcoming"


def build_revision_table(
    attempts_df: pd.DataFrame, today: datetime.date
) -> pd.DataFrame:
    """Build the revision queue showing the schedule status for every problem.

    One row per problem with columns:
      problem_id, number, title, difficulty, url, tags, stage, due_date, status, days_overdue
    Sorted by due_date ascending, then title.
    """
    columns = [
        "problem_id",
        "number",
        "title",
        "difficulty",
        "url",
        "tags",
        "stage",
        "due_date",
        "status",
        "days_overdue",
    ]

    if attempts_df.empty:
        return pd.DataFrame(columns=columns)

    records: list[dict[str, Any]] = []

    # Group attempts by problem_id to calculate current schedule per problem
    grouped = attempts_df.groupby("problem_id")
    for problem_id, group in grouped:
        first_row = group.iloc[0]

        attempts_list = [
            (row["attempted_on"], row["attempt_id"], row["outcome"])
            for _, row in group.iterrows()
        ]

        schedule = compute_schedule(attempts_list)
        if schedule is None:
            continue

        due = schedule["due_date"]
        status = revision_status(due, today)
        days_overdue = max(0, (today - due).days) if due < today else 0

        records.append({
            "problem_id": problem_id,
            "number": first_row.get("number"),
            "title": first_row["title"],
            "difficulty": first_row["difficulty"],
            "url": first_row.get("url"),
            "tags": first_row["tags"],
            "stage": schedule["stage"],
            "due_date": due,
            "status": status,
            "days_overdue": days_overdue,
        })

    if not records:
        return pd.DataFrame(columns=columns)

    result_df = pd.DataFrame(records)
    # Sort by due_date ascending, then title alphabetically
    result_df.sort_values(by=["due_date", "title"], ascending=[True, True], inplace=True)
    result_df.reset_index(drop=True, inplace=True)
    return result_df
