"""Unit tests for sync_service.py orchestration logic (using mocked clients and temp DB)."""

from pathlib import Path
import sys
import pytest

# Ensure module can be imported when running pytest directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db
import sync_service


@pytest.fixture(autouse=True)
def setup_temp_db(tmp_path: Path, monkeypatch):
    """Point DB_PATH to a fresh temporary database for each test."""
    temp_db = tmp_path / "test_tracker.db"
    monkeypatch.setattr(db, "DB_PATH", temp_db)
    db.init_db()
    # Mock credentials so tests bypass .env checks
    monkeypatch.setattr("leetcode_client.get_credentials", lambda: ("test_session", "test_csrf"))
    monkeypatch.setattr("leetcode_client.verify_session", lambda: "mock_user")


def test_empty_account_zero_submissions(monkeypatch):
    # Item 11: Empty account -> zero attempts, no crash
    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {
            "rows": [],
            "method": "rest",
            "hit_page_limit": False,
        },
    )

    report = sync_service.run_sync(full=True)
    assert report["new_submissions"] == 0
    assert report["total_submissions"] == 0
    assert report["attempts_inserted"] == 0
    assert report["attempts_updated"] == 0
    assert db.count_rows()["attempts"] == 0


def test_full_sync_and_idempotent_rerun(monkeypatch):
    # Item 22: Re-running sync with no new activity -> inserted 0, updated 0
    submissions_data = [
        {"id": 1, "slug": "two-sum", "status": "Accepted", "ts": 1700000000},
        {"id": 2, "slug": "two-sum", "status": "Accepted", "ts": 1700003600},
    ]

    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {
            "rows": submissions_data,
            "method": "rest",
            "hit_page_limit": False,
        },
    )

    def mock_fetch_details(slug):
        if slug == "two-sum":
            return {
                "number": 1,
                "title": "Two Sum",
                "difficulty": "Easy",
                "tags": ["array", "hash table"],
            }
        return None

    monkeypatch.setattr("leetcode_client.fetch_problem_details", mock_fetch_details)

    # First run (full sync)
    report1 = sync_service.run_sync(full=True)
    assert report1["mode"] == "full"
    assert report1["attempts_inserted"] == 1
    assert report1["attempts_updated"] == 0
    assert report1["new_submissions"] == 2
    assert report1["problems_created"] == 1

    # Second run immediately with same submissions (should be incremental and unchanged)
    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {
            "rows": [],
            "method": "rest",
            "hit_page_limit": False,
        },
    )
    report2 = sync_service.run_sync(full=False)
    assert report2["mode"] == "incremental"
    assert report2["attempts_inserted"] == 0
    assert report2["attempts_updated"] == 0
    assert report2["attempts_unchanged"] == 1


def test_incremental_sync_single_new_submission(monkeypatch):
    # Item 23: Incremental sync with exactly one new submission
    # First sync: Two Sum has one failed submission
    subs_1 = [{"id": 1, "slug": "two-sum", "status": "Wrong Answer", "ts": 1700000000}]
    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {"rows": subs_1, "method": "rest", "hit_page_limit": False},
    )
    monkeypatch.setattr(
        "leetcode_client.fetch_problem_details",
        lambda slug: {"number": 1, "title": "Two Sum", "difficulty": "Easy", "tags": ["array"]},
    )
    r1 = sync_service.run_sync(full=True)
    assert r1["attempts_inserted"] == 1

    # Second sync: One new accepted submission extending the same session
    subs_2 = [{"id": 2, "slug": "two-sum", "status": "Accepted", "ts": 1700001000}]
    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {"rows": subs_2, "method": "rest", "hit_page_limit": False},
    )
    r2 = sync_service.run_sync(full=False)
    assert r2["attempts_inserted"] == 0
    assert r2["attempts_updated"] == 1


def test_interrupted_sync_repaired_on_next_run(monkeypatch):
    # Item 24: Interrupted sync (submissions stored but attempts not built) -> repaired automatically
    db.insert_submissions([
        {"id": 10, "slug": "climbing-stairs", "status": "Accepted", "ts": 1700000000}
    ])
    # Database has submission, but no attempts created yet
    assert db.count_rows()["attempts"] == 0

    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {"rows": [], "method": "rest", "hit_page_limit": False},
    )
    monkeypatch.setattr(
        "leetcode_client.fetch_problem_details",
        lambda slug: {"number": 70, "title": "Climbing Stairs", "difficulty": "Easy", "tags": ["dp"]},
    )

    report = sync_service.run_sync(full=True)
    assert report["attempts_inserted"] == 1
    assert db.count_rows()["attempts"] == 1


def test_problem_metadata_unavailable_skipped_gracefully(monkeypatch):
    # Item 25: Problem metadata unavailable -> reported in skipped_no_metadata, other slugs sync
    submissions_data = [
        {"id": 1, "slug": "valid-slug", "status": "Accepted", "ts": 1700000000},
        {"id": 2, "slug": "broken-slug", "status": "Accepted", "ts": 1700000000},
    ]
    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {"rows": submissions_data, "method": "rest", "hit_page_limit": False},
    )

    def mock_details(slug):
        if slug == "valid-slug":
            return {"number": 1, "title": "Valid Problem", "difficulty": "Easy", "tags": ["array"]}
        return None  # broken slug has no metadata

    monkeypatch.setattr("leetcode_client.fetch_problem_details", mock_details)

    report = sync_service.run_sync(full=True)
    assert "broken-slug" in report["skipped_no_metadata"]
    assert report["attempts_inserted"] == 1


def test_reuse_existing_manually_logged_problem(monkeypatch):
    # Item 26: Manually logged problem is reused and user's tags/difficulty kept
    db.add_attempt({
        "number": 1,
        "title": "Two Sum",
        "difficulty": "Medium",  # user chose custom difficulty
        "tags": ["my-custom-tag"],
        "attempted_on": "2025-01-01",
        "time_minutes": 15,
        "outcome": "solved_clean",
    }, source="manual")

    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {
            "rows": [{"id": 99, "slug": "two-sum", "status": "Accepted", "ts": 1700000000}],
            "method": "rest",
            "hit_page_limit": False,
        },
    )
    monkeypatch.setattr(
        "leetcode_client.fetch_problem_details",
        lambda slug: {"number": 1, "title": "Two Sum", "difficulty": "Easy", "tags": ["array"]},
    )

    report = sync_service.run_sync(full=True)
    assert report["problems_created"] == 0  # Reused!
    assert report["attempts_inserted"] == 1

    df = db.get_attempts_df()
    assert len(df) == 2
    # Verify difficulty and tags of the original problem remain unchanged
    prob_row = df[df["number"] == 1].iloc[0]
    assert prob_row["difficulty"] == "Medium"
    assert prob_row["tags"] == ["my-custom-tag"]


def test_conflict_between_number_and_title_skips_with_warning(monkeypatch):
    # Item 27: Number matches problem A while title matches problem B -> slug skipped with warning
    db.add_attempt({
        "number": 1,
        "title": "Problem Alpha",
        "difficulty": "Easy",
        "tags": ["array"],
        "attempted_on": "2025-01-01",
        "time_minutes": 15,
        "outcome": "solved_clean",
    })
    db.add_attempt({
        "number": 2,
        "title": "Problem Beta",
        "difficulty": "Easy",
        "tags": ["array"],
        "attempted_on": "2025-01-01",
        "time_minutes": 15,
        "outcome": "solved_clean",
    })

    # Incoming slug has number 1 (matches Alpha) but title 'Problem Beta' (matches Beta)
    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {
            "rows": [{"id": 99, "slug": "conflicting-slug", "status": "Accepted", "ts": 1700000000}],
            "method": "rest",
            "hit_page_limit": False,
        },
    )
    monkeypatch.setattr(
        "leetcode_client.fetch_problem_details",
        lambda slug: {"number": 1, "title": "Problem Beta", "difficulty": "Easy", "tags": ["array"]},
    )

    report = sync_service.run_sync(full=True)
    assert "conflicting-slug" in report["warnings"][0]
    assert report["attempts_inserted"] == 0


def test_database_write_failure_rolls_back_atomically(monkeypatch):
    # Item 30: DB write failure rolls back; database is unchanged
    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {
            "rows": [{"id": 1, "slug": "p1", "status": "Accepted", "ts": 1700000000}],
            "method": "rest",
            "hit_page_limit": False,
        },
    )
    monkeypatch.setattr(
        "leetcode_client.fetch_problem_details",
        lambda slug: {"number": 1, "title": "P1", "difficulty": "Easy", "tags": ["array"]},
    )

    # Force apply_sync_plan to fail
    def broken_apply(*args, **kwargs):
        raise RuntimeError("Disk write failed simulated")

    monkeypatch.setattr(db, "apply_sync_plan", broken_apply)

    with pytest.raises(RuntimeError):
        sync_service.run_sync(full=True)

    # Attempts should not have been created
    assert db.count_rows()["attempts"] == 0


def test_rebuild_from_scratch_keeps_manual_and_csv(monkeypatch):
    # Rebuild from scratch deletes synced attempts and submissions, keeping manual and csv
    db.add_attempt({
        "number": 10,
        "title": "Manual Problem",
        "difficulty": "Easy",
        "tags": ["array"],
        "attempted_on": "2025-01-01",
        "time_minutes": 20,
        "outcome": "solved_clean",
    }, source="manual")

    db.add_attempt({
        "number": 20,
        "title": "CSV Problem",
        "difficulty": "Easy",
        "tags": ["string"],
        "attempted_on": "2025-01-01",
        "time_minutes": 20,
        "outcome": "solved_clean",
    }, source="csv")

    monkeypatch.setattr(
        "leetcode_client.fetch_submissions",
        lambda known_ids=None, progress_cb=None: {
            "rows": [{"id": 100, "slug": "synced-slug", "status": "Accepted", "ts": 1700000000}],
            "method": "rest",
            "hit_page_limit": False,
        },
    )
    monkeypatch.setattr(
        "leetcode_client.fetch_problem_details",
        lambda slug: {"number": 30, "title": "Synced Problem", "difficulty": "Easy", "tags": ["dp"]},
    )

    sync_service.run_sync(full=True)
    assert db.count_rows()["attempts"] == 3

    # Now rebuild from scratch
    report = sync_service.rebuild_from_scratch()
    assert report["mode"] == "full"

    df = db.get_attempts_df()
    sources = set(df["source"])
    assert sources == {"manual", "csv", "leetcode_sync"}
    assert len(df) == 3
