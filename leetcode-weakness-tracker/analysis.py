"""Weakness analysis and topic scoring for LeetCode problem attempts."""

from __future__ import annotations

import datetime
from typing import Any
import pandas as pd

# Benchmark solving time in minutes by difficulty
EXPECTED_MINUTES: dict[str, int] = {
    "Easy": 15,
    "Medium": 30,
    "Hard": 45,
}

# Penalty weights for attempt outcomes
OUTCOME_PENALTY: dict[str, float] = {
    "solved_clean": 0.0,
    "solved_with_struggle": 0.4,
    "needed_hint": 0.7,
    "failed": 1.0,
}

# Formula component weights
WEIGHT_OUTCOME: float = 0.5
WEIGHT_SLOWNESS: float = 0.3
WEIGHT_STALENESS: float = 0.2

# Scoring parameters
RECENT_WINDOW: int = 10  # Only the most recent 10 attempts of a tag are scored
MIN_ATTEMPTS_PER_TAG: int = 3  # Minimum attempts required before calculating a score
STALENESS_CAP_DAYS: int = 60  # Days after which staleness penalty reaches maximum (1.0)
EFFORT_TRIES_CAP: int = 6  # Cap for wrong tries when evaluating synced attempt effort


def attempt_effort(
    time_minutes: float | None,
    wrong_tries: float | None,
    difficulty: str,
) -> float | None:
    """Compute effort factor (0.0 to 1.0) for an attempt.

    Uses solving time for manual attempts, and wrong tries for synced attempts.
    Returns None if neither metric is available.
    """
    if time_minutes is not None and not pd.isna(time_minutes):
        expected = EXPECTED_MINUTES.get(difficulty, 30)
        return min(time_minutes / expected, 2.0) / 2.0
    elif wrong_tries is not None and not pd.isna(wrong_tries):
        return min(wrong_tries, EFFORT_TRIES_CAP) / EFFORT_TRIES_CAP
    else:
        return None


def build_tag_table(
    attempts_df: pd.DataFrame, today: datetime.date
) -> pd.DataFrame:
    """Build a weakness summary table ranking tags from weakest to strongest.

    Columns returned:
      tag, total_attempts, attempts_used, outcome_penalty, slowness, staleness, score, label
    """
    columns = [
        "tag",
        "total_attempts",
        "attempts_used",
        "outcome_penalty",
        "slowness",
        "staleness",
        "score",
        "label",
    ]

    if attempts_df.empty:
        return pd.DataFrame(columns=columns)

    # Explode tags so each attempt counts once for each associated tag
    df = attempts_df.copy()
    df = df.explode("tags")
    df = df[df["tags"].notna() & (df["tags"] != "")]
    df.rename(columns={"tags": "tag"}, inplace=True)

    if df.empty:
        return pd.DataFrame(columns=columns)

    scored_records: list[dict[str, Any]] = []
    insufficient_records: list[dict[str, Any]] = []

    # Process each unique tag
    for tag, group in df.groupby("tag"):
        # Sort by date descending, then attempt_id descending
        sorted_group = group.sort_values(
            by=["attempted_on", "attempt_id"], ascending=[False, False]
        )

        total_attempts = len(sorted_group)
        used = sorted_group.head(RECENT_WINDOW)
        attempts_used = len(used)

        # 1. Outcome penalty: mean of penalties over used attempts
        penalties = [
            OUTCOME_PENALTY.get(outcome, 1.0) for outcome in used["outcome"]
        ]
        outcome_penalty = sum(penalties) / len(penalties)

        # 2. Slowness / Effort: mean of valid effort factors (time or wrong tries)
        effort_list = []
        for _, row in used.iterrows():
            difficulty = row.get("difficulty", "Medium")
            eff = attempt_effort(
                row.get("time_minutes"), row.get("wrong_tries"), difficulty
            )
            if eff is not None:
                effort_list.append(eff)
        slowness = sum(effort_list) / len(effort_list) if effort_list else 0.0

        # 3. Staleness: how long since the tag was last practiced
        latest_attempt_date = sorted_group["attempted_on"].iloc[0]
        days_since_latest = (today - latest_attempt_date).days
        if days_since_latest < 0:
            staleness = 0.0
        else:
            staleness = min(days_since_latest, STALENESS_CAP_DAYS) / STALENESS_CAP_DAYS

        # 4. Score and label
        if total_attempts < MIN_ATTEMPTS_PER_TAG:
            score = float("nan")
            label = "Not enough data"
            insufficient_records.append({
                "tag": tag,
                "total_attempts": total_attempts,
                "attempts_used": attempts_used,
                "outcome_penalty": round(outcome_penalty, 4),
                "slowness": round(slowness, 4),
                "staleness": round(staleness, 4),
                "score": score,
                "label": label,
            })
        else:
            raw_score = 100 * (
                WEIGHT_OUTCOME * outcome_penalty
                + WEIGHT_SLOWNESS * slowness
                + WEIGHT_STALENESS * staleness
            )
            score = round(raw_score, 1)

            if score >= 60.0:
                label = "Weak"
            elif score >= 35.0:
                label = "Okay"
            else:
                label = "Strong"

            scored_records.append({
                "tag": tag,
                "total_attempts": total_attempts,
                "attempts_used": attempts_used,
                "outcome_penalty": round(outcome_penalty, 4),
                "slowness": round(slowness, 4),
                "staleness": round(staleness, 4),
                "score": score,
                "label": label,
            })

    # Sort scored tags highest score first, ties broken alphabetically
    scored_records.sort(key=lambda r: (-r["score"], r["tag"]))
    # Sort insufficient data tags alphabetically
    insufficient_records.sort(key=lambda r: r["tag"])

    all_records = scored_records + insufficient_records
    return pd.DataFrame(all_records, columns=columns)
