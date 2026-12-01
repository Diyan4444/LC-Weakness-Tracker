"""Unit tests for verdict_analysis.py."""

from pathlib import Path
import math
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verdict_analysis import (
    MIN_PROBLEMS_PER_TAG,
    build_problem_table,
    build_verdict_table,
    main_issue,
    summarize_problem,
)

_next_id = [1000]


def sub(slug, status, ts):
    _next_id[0] += 1
    return {"id": _next_id[0], "slug": slug, "status": status, "ts": ts}


def test_first_try_accept():
    s = summarize_problem([sub("a", "Accepted", 1)])
    assert s["solved"] and s["first_try"] and s["fails"] == 0


def test_submissions_after_first_accept_are_ignored():
    subs = [sub("a", "Wrong Answer", 1), sub("a", "Accepted", 2),
            sub("a", "Wrong Answer", 3), sub("a", "Time Limit Exceeded", 4)]
    s = summarize_problem(subs)
    assert s["fails"] == 1 and s["wrong_answer"] == 1 and s["too_slow"] == 0


def test_compile_errors_ignored():
    subs = [sub("a", "Compile Error", 1), sub("a", "Compile Error", 2), sub("a", "Accepted", 3)]
    s = summarize_problem(subs)
    assert s["first_try"] is True and s["fails"] == 0


def test_only_compile_errors_returns_none():
    assert summarize_problem([sub("a", "Compile Error", 1)]) is None


def test_unsolved_problem():
    subs = [sub("a", "Wrong Answer", 1), sub("a", "Time Limit Exceeded", 2), sub("a", "Runtime Error", 3)]
    s = summarize_problem(subs)
    assert not s["solved"] and s["fails"] == 3
    assert (s["wrong_answer"], s["too_slow"], s["runtime_error"]) == (1, 1, 1)


def test_order_by_timestamp_not_input_order():
    subs = [sub("a", "Accepted", 5), sub("a", "Wrong Answer", 1)]
    s = summarize_problem(subs)
    assert s["fails"] == 1 and not s["first_try"]


def test_main_issue():
    assert main_issue(0, 0, 0) == "No failed submissions"
    assert "Wrong Answer" in main_issue(5, 1, 0)
    assert "TLE" in main_issue(1, 4, 0)
    assert "Runtime Error" in main_issue(0, 0, 2)


def _catalog(tag_by_slug):
    return {slug: {"title": slug.title(), "difficulty": "Medium", "tags": tags}
            for slug, tags in tag_by_slug.items()}


def test_weak_topic_ranks_above_strong_topic():
    subs, cat = [], {}
    # 5 array problems: all first try
    for i in range(5):
        slug = f"arr{i}"
        cat[slug] = ["array"]
        subs.append(sub(slug, "Accepted", 10 * i))
    # 5 dp problems: lots of wrong answers, one never solved
    for i in range(5):
        slug = f"dp{i}"
        cat[slug] = ["dynamic programming"]
        subs += [sub(slug, "Wrong Answer", 100 + 10 * i), sub(slug, "Wrong Answer", 101 + 10 * i),
                 sub(slug, "Time Limit Exceeded", 102 + 10 * i)]
        if i != 4:
            subs.append(sub(slug, "Accepted", 103 + 10 * i))
    table = build_verdict_table(subs, _catalog(cat))
    assert list(table["tag"][:2]) == ["dynamic programming", "array"]
    dp = table.iloc[0]
    assert dp["problems"] == 5 and dp["unsolved"] == 1 and dp["first_try_rate"] == 0
    assert dp["avg_fails_before_ac"] == 3.0
    assert "Wrong Answer" in dp["main_issue"]
    assert dp["label"] == "Weak"
    assert table.iloc[1]["label"] == "Strong"


def test_multi_tag_problem_counts_for_each_tag():
    cat = _catalog({"p": ["math", "binary search"]})
    df = build_problem_table([sub("p", "Accepted", 1)], cat)
    assert df.iloc[0]["tags"] == ["math", "binary search"]
    table = build_verdict_table([sub("p", "Accepted", 1)], cat)
    assert set(table["tag"]) == {"math", "binary search"}


def test_small_tags_not_ranked():
    cat = _catalog({"x": ["graph"]})
    table = build_verdict_table([sub("x", "Wrong Answer", 1)], cat)
    row = table.iloc[0]
    assert row["problems"] < MIN_PROBLEMS_PER_TAG
    assert math.isnan(row["score"]) and row["label"] == "Not enough data"


def test_missing_metadata_is_not_ranked_as_untagged():
    table = build_verdict_table([sub("unknown", "Accepted", 1)], {})
    assert table.empty
    problems = build_problem_table([sub("unknown", "Accepted", 1)], {})
    assert not problems.iloc[0]["has_details"]


def test_genuinely_untagged_problem_kept():
    cat = {"p": {"title": "P", "difficulty": "Easy", "tags": []}}
    table = build_verdict_table([sub("p", "Accepted", 1)], cat)
    assert table.iloc[0]["tag"] == "untagged"


def test_output_limit_exceeded_is_other_fail():
    s = summarize_problem([sub("a", "Output Limit Exceeded", 1), sub("a", "Accepted", 2)])
    assert s["fails"] == 1 and s["other_fail"] == 1 and s["too_slow"] == 0


def test_main_issue_tie_is_mixed():
    assert main_issue(2, 2, 0) == "Mixed — Wrong Answer and TLE/MLE"


def test_sample_submissions_produce_ranked_topics():
    from sample_data import get_sample_submissions
    subs, cat = get_sample_submissions()
    table = build_verdict_table(subs, cat)
    ranked = table[table["score"].notna()]
    assert len(ranked) >= 3
    assert ranked.iloc[0]["tag"] == "dynamic programming"
    assert ranked.iloc[0]["label"] == "Weak"


def test_empty_input():
    assert build_verdict_table([], {}).empty
