"""Unit tests for sync_logic.py sessionizing, outcome estimation, and tag normalization."""

import datetime
from pathlib import Path
import sys

# Ensure module can be imported when running pytest directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sync_logic import (
    build_plans,
    build_sessions,
    normalize_tags,
    outcome_from_session,
)


def test_outcome_estimation_rules():
    # Item 16:
    # Accepted on first try -> solved_clean
    assert outcome_from_session(has_accepted=True, wrong_tries=0) == "solved_clean"
    # 2 wrong then accepted -> solved_with_struggle
    assert outcome_from_session(has_accepted=True, wrong_tries=2) == "solved_with_struggle"
    # 3 wrong then accepted -> solved_with_struggle
    assert outcome_from_session(has_accepted=True, wrong_tries=3) == "solved_with_struggle"
    # 5 wrong then accepted -> needed_hint
    assert outcome_from_session(has_accepted=True, wrong_tries=5) == "needed_hint"
    # Only wrong submissions -> failed
    assert outcome_from_session(has_accepted=False, wrong_tries=1) == "failed"
    assert outcome_from_session(has_accepted=False, wrong_tries=5) == "failed"


def test_submissions_gap_above_12_hours_creates_separate_sessions():
    # Item 17: Gap above 12 hours -> separate sessions with separate keys
    base_ts = 1700000000
    gap = 13 * 3600  # 13 hours
    subs = [
        {"id": 100, "slug": "two-sum", "status": "Wrong Answer", "ts": base_ts},
        {"id": 101, "slug": "two-sum", "status": "Accepted", "ts": base_ts + 60},
        {"id": 200, "slug": "two-sum", "status": "Accepted", "ts": base_ts + gap},
    ]
    plans = build_sessions(subs)
    assert len(plans) == 2
    assert plans[0]["key"] == "lc:two-sum:100"
    assert plans[0]["outcome"] == "solved_with_struggle"
    assert plans[0]["wrong_tries"] == 1

    assert plans[1]["key"] == "lc:two-sum:200"
    assert plans[1]["outcome"] == "solved_clean"
    assert plans[1]["wrong_tries"] == 0


def test_multiple_accepted_within_gap_form_one_session():
    # Item 18: Several accepted submissions within gap -> ONE session
    # (wrong tries counted only before the first accepted)
    base_ts = 1700000000
    subs = [
        {"id": 1, "slug": "3sum", "status": "Time Limit Exceeded", "ts": base_ts},
        {"id": 2, "slug": "3sum", "status": "Accepted", "ts": base_ts + 300},
        {"id": 3, "slug": "3sum", "status": "Wrong Answer", "ts": base_ts + 600},
        {"id": 4, "slug": "3sum", "status": "Accepted", "ts": base_ts + 900},
    ]
    plans = build_sessions(subs)
    assert len(plans) == 1
    assert plans[0]["key"] == "lc:3sum:1"
    # Only 1 wrong try before the first accepted (submission 2)
    assert plans[0]["wrong_tries"] == 1
    assert plans[0]["outcome"] == "solved_with_struggle"
    assert "1 wrong try" in plans[0]["notes"]


def test_same_second_submissions_ordered_by_id():
    # Item 19: Same-second submissions are ordered by id, input order does not matter
    ts = 1700000000
    # Input in reverse ID order
    subs = [
        {"id": 20, "slug": "problem-a", "status": "Accepted", "ts": ts},
        {"id": 10, "slug": "problem-a", "status": "Wrong Answer", "ts": ts},
    ]
    plans = build_sessions(subs)
    assert len(plans) == 1
    # ID 10 is first, so key is lc:problem-a:10
    assert plans[0]["key"] == "lc:problem-a:10"
    assert plans[0]["wrong_tries"] == 1
    assert plans[0]["outcome"] == "solved_with_struggle"


def test_attempt_date_is_local_date_of_last_submission():
    # Item 20: Attempt date is the local date of the last submission in the session
    ts1 = 1700000000
    ts2 = 1700003600  # 1 hour later
    expected_date = datetime.datetime.fromtimestamp(ts2).date()

    subs = [
        {"id": 1, "slug": "two-sum", "status": "Wrong Answer", "ts": ts1},
        {"id": 2, "slug": "two-sum", "status": "Accepted", "ts": ts2},
    ]
    plans = build_sessions(subs)
    assert len(plans) == 1
    assert plans[0]["attempted_on"] == expected_date


def test_key_stays_same_when_later_submission_extends_session():
    # Item 21: Key stays the same when later submission extends last session
    base_ts = 1700000000
    session_early = [
        {"id": 10, "slug": "lru-cache", "status": "Wrong Answer", "ts": base_ts},
    ]
    plan_early = build_sessions(session_early)[0]

    session_extended = [
        {"id": 10, "slug": "lru-cache", "status": "Wrong Answer", "ts": base_ts},
        {"id": 11, "slug": "lru-cache", "status": "Accepted", "ts": base_ts + 1800},
    ]
    plan_extended = build_sessions(session_extended)[0]

    # Key must match so database performs UPDATE rather than duplicate INSERT
    assert plan_early["key"] == plan_extended["key"] == "lc:lru-cache:10"
    assert plan_early["outcome"] == "failed"
    assert plan_extended["outcome"] == "solved_with_struggle"


def test_normalize_tags():
    # Item 28: aliases applied, duplicates removed, >30 chars truncated, >8 trimmed, none -> untagged
    raw_tags = [
        {"name": "Breadth-First Search"},
        {"name": "depth-first search"},
        {"name": "bfs"},  # duplicate after alias
        {"name": "a" * 40},
        {"name": "  Dynamic   Programming  "},
        {"name": "tag1"},
        {"name": "tag2"},
        {"name": "tag3"},
        {"name": "tag4"},
        {"name": "tag5"},  # exceeds 8
    ]
    result = normalize_tags(raw_tags)
    assert result[0] == "bfs"
    assert result[1] == "dfs"
    # Length capped at 30 chars
    assert len(result[2]) == 30
    assert result[3] == "dynamic programming"
    assert len(result) <= 8

    # Empty tags -> ['untagged']
    assert normalize_tags([]) == ["untagged"]
    assert normalize_tags(None) == ["untagged"]
    assert normalize_tags([{"name": ""}, {"name": "   "}]) == ["untagged"]


def test_ignored_statuses_and_empty_input():
    # Ignored statuses: compile error, internal error, pending, judging
    subs = [
        {"id": 1, "slug": "q1", "status": "Compile Error", "ts": 1700000000},
        {"id": 2, "slug": "q1", "status": "Pending", "ts": 1700000010},
        {"id": 3, "slug": "q1", "status": "internal error", "ts": 1700000020},
        {"id": 4, "slug": "q1", "status": "judging", "ts": 1700000030},
    ]
    assert build_sessions(subs) == []
    assert build_sessions([]) == []
    assert build_plans([]) == []


def test_build_plans_groups_multiple_slugs():
    subs = [
        {"id": 1, "slug": "slug-a", "status": "Accepted", "ts": 1700000000},
        {"id": 2, "slug": "slug-b", "status": "Accepted", "ts": 1700000000},
    ]
    plans = build_plans(subs)
    assert len(plans) == 2
    slugs = {p["slug"] for p in plans}
    assert slugs == {"slug-a", "slug-b"}
