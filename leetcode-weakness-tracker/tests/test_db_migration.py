"""Unit tests for database migration from schema version 0 to version 2."""

from pathlib import Path
import sqlite3
import sys
import pytest

# Ensure module can be imported when running pytest directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db


def create_v0_database(db_path: Path) -> None:
    """Create an old version 0 database with problems and attempts tables."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("""
            CREATE TABLE problems (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                number INTEGER UNIQUE,
                title TEXT NOT NULL UNIQUE COLLATE NOCASE,
                difficulty TEXT NOT NULL CHECK (difficulty IN ('Easy','Medium','Hard')),
                url TEXT,
                tags TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                problem_id INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
                attempted_on TEXT NOT NULL,
                time_minutes INTEGER NOT NULL CHECK (time_minutes BETWEEN 1 AND 600),
                outcome TEXT NOT NULL CHECK (outcome IN ('solved_clean','solved_with_struggle','needed_hint','failed')),
                notes TEXT
            )
        """)
        # Insert sample problem and attempts
        conn.execute(
            "INSERT INTO problems (id, number, title, difficulty, url, tags, created_at) "
            "VALUES (10, 1, 'Two Sum', 'Easy', 'https://leetcode.com/problems/two-sum/', 'array|hash table', '2025-01-01')"
        )
        conn.execute(
            "INSERT INTO attempts (id, problem_id, attempted_on, time_minutes, outcome, notes) "
            "VALUES (100, 10, '2025-01-01', 25, 'solved_clean', 'First try')"
        )
        conn.execute(
            "INSERT INTO attempts (id, problem_id, attempted_on, time_minutes, outcome, notes) "
            "VALUES (101, 10, '2025-01-04', 15, 'solved_clean', 'Revision 1')"
        )
        conn.execute("PRAGMA user_version = 0")
        conn.commit()
    finally:
        conn.close()


def test_migration_from_v0_to_v2_preserves_data(tmp_path: Path):
    test_db_path = tmp_path / "tracker.db"
    create_v0_database(test_db_path)

    # Run migration
    db.init_db(test_db_path)

    # Verify backup was created
    backup_dir = tmp_path / "backups"
    assert backup_dir.exists()
    backup_files = list(backup_dir.glob("tracker-*.db"))
    assert len(backup_files) == 1

    # Verify schema version
    conn = sqlite3.connect(test_db_path)
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA user_version")
        assert cursor.fetchone()[0] == 2

        # Verify foreign keys are clean
        cursor.execute("PRAGMA foreign_key_check")
        assert cursor.fetchall() == []

        # Verify new tables exist
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {r[0] for r in cursor.fetchall()}
        assert {"problems", "attempts", "lc_submissions", "lc_problems", "sync_state"}.issubset(tables)

        # Verify attempts rows and source column
        cursor.execute("SELECT id, problem_id, attempted_on, time_minutes, outcome, source, wrong_tries, external_key FROM attempts ORDER BY id ASC")
        rows = cursor.fetchall()
        assert len(rows) == 2
        assert rows[0][0] == 100
        assert rows[0][1] == 10
        assert rows[0][5] == "manual"
        assert rows[0][6] is None
        assert rows[0][7] is None

        assert rows[1][0] == 101
        assert rows[1][5] == "manual"
    finally:
        conn.close()

    # Verify idempotency: running init_db again does nothing and creates no extra backup
    db.init_db(test_db_path)
    assert len(list(backup_dir.glob("tracker-*.db"))) == 1


def test_migration_failure_rolls_back_and_raises(tmp_path: Path, monkeypatch):
    test_db_path = tmp_path / "tracker_fail.db"
    create_v0_database(test_db_path)

    # Break _create_v2_schema to simulate unexpected failure during migration
    def broken_v2_schema(cursor):
        raise ValueError("Simulated unexpected schema error")

    monkeypatch.setattr(db, "_create_v2_schema", broken_v2_schema)

    with pytest.raises(RuntimeError) as exc_info:
        db.init_db(test_db_path)

    assert "Database upgrade failed" in str(exc_info.value)
    assert "data/backups" in str(exc_info.value) or "backups" in str(exc_info.value)

    # Verify database remains in v0 state
    conn = sqlite3.connect(test_db_path)
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA user_version")
        assert cursor.fetchone()[0] == 0
        cursor.execute("SELECT count(*) FROM attempts")
        assert cursor.fetchone()[0] == 2
    finally:
        conn.close()
