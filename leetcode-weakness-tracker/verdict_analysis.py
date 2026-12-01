"""Verdict-based topic analysis built directly from raw LeetCode submissions.

Unlike analysis.py (which scores practice *attempts*), this module looks at every
judged submission and asks, per topic tag:

  * How often do I get a problem Accepted on the very first submission?
  * How many failed submissions do I make before my first Accepted?
  * How many problems did I try but never get Accepted?
  * When I fail, is it mostly logic (Wrong Answer), speed (TLE/MLE) or crashes (Runtime Error)?

Rules:
  * Compile errors, internal errors and pending/judging submissions are ignored —
    they are usually typos or judge issues, not a gap in understanding.
  * Only submissions *up to and including the first Accepted* of a problem count.
    Resubmitting an accepted solution to improve runtime is not penalised.
  * Rates are smoothed toward your overall average so a topic with 2 problems
    cannot jump to the top of the list by luck.
"""

from __future__ import annotations

import collections
from typing import Any, Iterable

import pandas as pd

from sync_logic import IGNORED_STATUSES

# Verdict buckets (lower-cased statusDisplay values from LeetCode)
ACCEPTED = "accepted"
LOGIC_STATUSES: set[str] = {"wrong answer"}
SPEED_STATUSES: set[str] = {"time limit exceeded", "memory limit exceeded"}
CRASH_STATUSES: set[str] = {"runtime error"}
# Anything else that is judged but not Accepted (e.g. "Output Limit Exceeded") still counts
# as a failed submission, but is not attributed to logic, speed or crashes.

# Scoring weights (sum to 1.0)
WEIGHT_FIRST_TRY_MISS: float = 0.40
WEIGHT_FAILS: float = 0.35
WEIGHT_UNSOLVED: float = 0.25

FAILS_CAP: float = 4.0          # avg failed submissions at which the fails component maxes out
MIN_PROBLEMS_PER_TAG: int = 3   # below this a tag is shown but not ranked
PRIOR_STRENGTH: float = 3.0     # how many "virtual problems" of the global average to blend in

WEAK_THRESHOLD: float = 50.0
OKAY_THRESHOLD: float = 25.0

COLUMNS: list[str] = [
    "tag",
    "problems",
    "solved",
    "unsolved",
    "first_try_rate",
    "avg_fails_before_ac",
    "wrong_answer",
    "too_slow",
    "runtime_error",
    "other_fail",
    "main_issue",
    "score",
    "label",
]


def _status(sub: dict[str, Any]) -> str:
    return str(sub.get("status", "")).strip().lower()


def summarize_problem(submissions: Iterable[dict[str, Any]]) -> dict[str, Any] | None:
    """Summarise one problem's submissions into verdict counts.

    Returns None if the problem has no judged submissions.
    """
    judged = [s for s in submissions if _status(s) not in IGNORED_STATUSES and _status(s)]
    if not judged:
        return None

    # Dedupe by id and sort chronologically
    by_id = {int(s["id"]): s for s in judged}
    ordered = sorted(by_id.values(), key=lambda s: (int(s["ts"]), int(s["id"])))

    counted: list[dict[str, Any]] = []
    solved = False
    for sub in ordered:
        counted.append(sub)
        if _status(sub) == ACCEPTED:
            solved = True
            break

    failures = [s for s in counted if _status(s) != ACCEPTED]
    statuses = [_status(s) for s in failures]
    return {
        "solved": solved,
        "first_try": solved and len(failures) == 0,
        "fails": len(failures),
        "wrong_answer": sum(st in LOGIC_STATUSES for st in statuses),
        "too_slow": sum(st in SPEED_STATUSES for st in statuses),
        "runtime_error": sum(st in CRASH_STATUSES for st in statuses),
        "other_fail": sum(
            st not in LOGIC_STATUSES and st not in SPEED_STATUSES and st not in CRASH_STATUSES
            for st in statuses
        ),
    }


def build_problem_table(
    submissions: list[dict[str, Any]], catalog: dict[str, dict[str, Any]]
) -> pd.DataFrame:
    """One row per problem with verdict summary, title, difficulty and tags.

    Problems whose details (tags) are not cached yet are kept with has_details=False
    and tags=[] so they never land in a fake "untagged" topic.
    """
    grouped: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for sub in submissions:
        grouped[sub["slug"]].append(sub)

    rows: list[dict[str, Any]] = []
    for slug, subs in grouped.items():
        summary = summarize_problem(subs)
        if summary is None:
            continue
        meta = catalog.get(slug)
        rows.append({
            "slug": slug,
            "title": meta.get("title", slug) if meta else slug,
            "difficulty": meta.get("difficulty", "") if meta else "",
            "tags": (meta.get("tags") or ["untagged"]) if meta else [],
            "has_details": meta is not None,
            **summary,
        })

    cols = ["slug", "title", "difficulty", "tags", "has_details", "solved", "first_try", "fails",
            "wrong_answer", "too_slow", "runtime_error", "other_fail"]
    return pd.DataFrame(rows, columns=cols)


def _smooth(successes: float, n: float, prior_rate: float) -> float:
    return (successes + PRIOR_STRENGTH * prior_rate) / (n + PRIOR_STRENGTH)


def main_issue(wrong_answer: int, too_slow: int, runtime_error: int) -> str:
    """Name the dominant failure type for a tag ("Mixed" when the top two are tied)."""
    counts = {
        "Logic / edge cases (Wrong Answer)": wrong_answer,
        "Too slow — needs a better approach (TLE/MLE)": too_slow,
        "Crashes — index/null bugs (Runtime Error)": runtime_error,
    }
    if sum(counts.values()) == 0:
        return "No failed submissions"
    ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    if ranked[0][1] == ranked[1][1]:
        return "Mixed — " + " and ".join(
            name.split(" (")[1].rstrip(")") for name, c in ranked if c == ranked[0][1]
        )
    return ranked[0][0]


def build_verdict_table(
    submissions: list[dict[str, Any]], catalog: dict[str, dict[str, Any]]
) -> pd.DataFrame:
    """Rank topic tags from weakest to strongest using submission verdicts.

    Tags with fewer than MIN_PROBLEMS_PER_TAG problems are listed last with
    score NaN and label 'Not enough data'.
    """
    problems = build_problem_table(submissions, catalog)
    problems = problems[problems["has_details"]] if not problems.empty else problems
    if problems.empty:
        return pd.DataFrame(columns=COLUMNS)

    n_all = len(problems)
    global_first_try = problems["first_try"].sum() / n_all
    global_unsolved = (~problems["solved"]).sum() / n_all

    exploded = problems.explode("tags").rename(columns={"tags": "tag"})
    exploded = exploded[exploded["tag"].notna() & (exploded["tag"] != "")]

    scored: list[dict[str, Any]] = []
    unscored: list[dict[str, Any]] = []
    for tag, g in exploded.groupby("tag"):
        n = len(g)
        solved = int(g["solved"].sum())
        first_try = int(g["first_try"].sum())
        unsolved = n - solved
        fails = g["fails"].astype(float)
        avg_fails = float(fails.mean())
        wa, slow, rte = int(g["wrong_answer"].sum()), int(g["too_slow"].sum()), int(g["runtime_error"].sum())
        other = int(g["other_fail"].sum())

        record = {
            "tag": tag,
            "problems": n,
            "solved": solved,
            "unsolved": unsolved,
            "first_try_rate": round(first_try / n, 3),
            "avg_fails_before_ac": round(avg_fails, 2),
            "wrong_answer": wa,
            "too_slow": slow,
            "runtime_error": rte,
            "other_fail": other,
            "main_issue": main_issue(wa, slow, rte),
        }

        if n < MIN_PROBLEMS_PER_TAG:
            record.update(score=float("nan"), label="Not enough data")
            unscored.append(record)
            continue

        ft_s = _smooth(first_try, n, global_first_try)
        un_s = _smooth(unsolved, n, global_unsolved)
        fails_component = min(avg_fails, FAILS_CAP) / FAILS_CAP
        score = round(100 * (
            WEIGHT_FIRST_TRY_MISS * (1 - ft_s)
            + WEIGHT_FAILS * fails_component
            + WEIGHT_UNSOLVED * un_s
        ), 1)
        if score >= WEAK_THRESHOLD:
            label = "Weak"
        elif score >= OKAY_THRESHOLD:
            label = "Okay"
        else:
            label = "Strong"
        record.update(score=score, label=label)
        scored.append(record)

    scored.sort(key=lambda r: (-r["score"], r["tag"]))
    unscored.sort(key=lambda r: r["tag"])
    return pd.DataFrame(scored + unscored, columns=COLUMNS)
