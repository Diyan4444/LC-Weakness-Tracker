"""SQLite database storage, migrations, and query helpers for problems and attempts."""

from __future__ import annotations

import collections
import datetime
from pathlib import Path
import shutil
import sqlite3
from typing import Any, Callable
import pandas as pd

# Default database directory and file location
DB_DIR = Path(__file__).resolve().parent / "data"
DB_PATH = DB_DIR / "tracker.db"

COLUMNS_ATTEMPTS_DF = [
    "attempt_id",
    "problem_id",
    "number",
    "title",
    "difficulty",
    "url",
    "tags",
    "attempted_on",
    "time_minutes",
    "outcome",
    "notes",
    "source",
    "wrong_tries",
]


def get_connection(custom_path: str | Path | None = None) -> sqlite3.Connection:
    """Create and return an SQLite connection with Row factory, timeout, and foreign keys.

    Automatically creates the data/ folder if missing.
    """
    target_path = Path(custom_path) if custom_path else DB_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)

    # timeout=30 allows waiting if another process has a brief lock
    conn = sqlite3.connect(target_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _create_v2_schema(cursor: sqlite3.Cursor) -> None:
    """Execute DDL statements to create all version 2 tables if not existing."""
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS problems (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            number INTEGER UNIQUE,
            title TEXT NOT NULL UNIQUE COLLATE NOCASE,
            difficulty TEXT NOT NULL CHECK (difficulty IN ('Easy','Medium','Hard')),
            url TEXT,
            tags TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            problem_id INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
            attempted_on TEXT NOT NULL,
            time_minutes INTEGER CHECK (time_minutes IS NULL OR time_minutes BETWEEN 1 AND 600),
            outcome TEXT NOT NULL CHECK (outcome IN ('solved_clean','solved_with_struggle','needed_hint','failed')),
            notes TEXT,
            source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('manual','csv','leetcode_sync')),
            wrong_tries INTEGER CHECK (wrong_tries IS NULL OR wrong_tries >= 0),
            external_key TEXT UNIQUE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS lc_submissions (
            id INTEGER PRIMARY KEY,
            title_slug TEXT NOT NULL,
            status TEXT NOT NULL,
            ts INTEGER NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS lc_problems (
            title_slug TEXT PRIMARY KEY,
            number INTEGER NOT NULL,
            title TEXT NOT NULL,
            difficulty TEXT NOT NULL CHECK (difficulty IN ('Easy','Medium','Hard')),
            tags TEXT NOT NULL,
            fetched_on TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sync_state (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)


def init_db(custom_path: str | Path | None = None) -> None:
    """Initialize database and migrate older schemas to version 2 if necessary.

    Follows a strict migration sequence:
      1. If database file does not exist or has no tables, create version 2 schema directly.
      2. If user_version >= 2, ensure all tables exist.
      3. Otherwise (old version-0 database), back up the database file to data/backups/,
         migrate the attempts table, create new tables, and set user_version = 2.
    """
    target_path = Path(custom_path) if custom_path else DB_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)

    file_existed = target_path.exists() and target_path.stat().st_size > 0

    conn = get_connection(custom_path)
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA user_version")
        row = cursor.fetchone()
        user_version = row[0] if row else 0

        cursor.execute("SELECT count(*) FROM sqlite_master WHERE type='table'")
        table_count = cursor.fetchone()[0]

        # Case 1: Fresh database or empty file
        if not file_existed or table_count == 0:
            with conn:
                _create_v2_schema(cursor)
                cursor.execute("PRAGMA user_version = 2")
            return

        # Case 2: Already version 2 or newer
        if user_version >= 2:
            with conn:
                _create_v2_schema(cursor)
            return

        # Case 3: Old database (user_version < 2). Check if already has 'source' column
        cursor.execute("PRAGMA table_info(attempts)")
        columns = [col["name"] for col in cursor.fetchall()]
        if "source" in columns:
            # Already migrated or partially tagged; finalize version flag
            with conn:
                _create_v2_schema(cursor)
                cursor.execute("PRAGMA user_version = 2")
            return

    finally:
        conn.close()

    # Step 3a: Create backup before applying migration
    backup_dir = target_path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp_str = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_file = backup_dir / f"tracker-{timestamp_str}.db"
    shutil.copy2(target_path, backup_file)

    # Step 3b-e: Open unmanaged connection for transactional schema migration
    mig_conn = sqlite3.connect(target_path, timeout=30, isolation_level=None)
    mig_conn.row_factory = sqlite3.Row
    try:
        mig_conn.execute("PRAGMA foreign_keys = OFF")
        mig_conn.execute("BEGIN")

        # Step 3c: Create attempts_new with updated schema
        mig_conn.execute("""
            CREATE TABLE attempts_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                problem_id INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
                attempted_on TEXT NOT NULL,
                time_minutes INTEGER CHECK (time_minutes IS NULL OR time_minutes BETWEEN 1 AND 600),
                outcome TEXT NOT NULL CHECK (outcome IN ('solved_clean','solved_with_struggle','needed_hint','failed')),
                notes TEXT,
                source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('manual','csv','leetcode_sync')),
                wrong_tries INTEGER CHECK (wrong_tries IS NULL OR wrong_tries >= 0),
                external_key TEXT UNIQUE
            )
        """)

        mig_conn.execute("""
            INSERT INTO attempts_new (id, problem_id, attempted_on, time_minutes, outcome, notes, source)
            SELECT id, problem_id, attempted_on, time_minutes, outcome, notes, 'manual'
            FROM attempts
        """)

        # Step 3d: Swap tables and create auxiliary tables
        mig_conn.execute("DROP TABLE attempts")
        mig_conn.execute("ALTER TABLE attempts_new RENAME TO attempts")

        cursor = mig_conn.cursor()
        _create_v2_schema(cursor)

        cursor.execute("PRAGMA foreign_key_check")
        fk_errors = cursor.fetchall()
        if fk_errors:
            raise RuntimeError(f"Foreign key violations found: {len(fk_errors)} rows.")

        # Step 3e: Finalize version and commit
        mig_conn.execute("PRAGMA user_version = 2")
        mig_conn.execute("COMMIT")
        mig_conn.execute("PRAGMA foreign_keys = ON")

    except Exception as exc:
        try:
            mig_conn.execute("ROLLBACK")
        except Exception:
            pass
        try:
            mig_conn.execute("PRAGMA foreign_keys = ON")
        except Exception:
            pass
        raise RuntimeError(
            f"Database upgrade failed: {exc}. A backup copy is in {backup_dir.as_posix()}/."
        ) from exc
    finally:
        mig_conn.close()


def _resolve_problem(
    conn: sqlite3.Connection, number: int | None, title: str
) -> sqlite3.Row | None:
    """Resolve an existing problem by number first, then by title (case-insensitive).

    Raises ValueError if number matches problem A but title matches a different problem B.
    Updates the existing problem's number if matched by title and number is provided.
    """
    cursor = conn.cursor()

    prob_by_num: sqlite3.Row | None = None
    if number is not None:
        cursor.execute("SELECT * FROM problems WHERE number = ?", (number,))
        prob_by_num = cursor.fetchone()

    cursor.execute(
        "SELECT * FROM problems WHERE title = ? COLLATE NOCASE",
        (title.strip(),),
    )
    prob_by_title: sqlite3.Row | None = cursor.fetchone()

    # Rule 3: Conflict between number and title
    if (
        prob_by_num is not None
        and prob_by_title is not None
        and prob_by_num["id"] != prob_by_title["id"]
    ):
        raise ValueError("The number and the title belong to two different problems.")

    # Rule 1: Number matches existing problem
    if prob_by_num is not None:
        return prob_by_num

    # Rule 2: Title matches existing problem
    if prob_by_title is not None:
        if prob_by_title["number"] is None and number is not None:
            conn.execute(
                "UPDATE problems SET number = ? WHERE id = ?",
                (number, prob_by_title["id"]),
            )
            cursor.execute("SELECT * FROM problems WHERE id = ?", (prob_by_title["id"],))
            return cursor.fetchone()
        return prob_by_title

    return None


def find_problem(
    number: int | None, title: str, custom_path: str | Path | None = None
) -> sqlite3.Row | None:
    """Look up an existing problem by number first, then by title (case-insensitive)."""
    conn = get_connection(custom_path)
    try:
        return _resolve_problem(conn, number, title)
    finally:
        conn.close()


def add_attempt(
    clean: dict[str, Any],
    source: str = "manual",
    custom_path: str | Path | None = None,
) -> dict[str, Any]:
    """Add a validated attempt, creating or updating the associated problem.

    Matching rules:
      1. If number is given and matches an existing problem -> use that problem.
      2. Else if title matches an existing problem (case-insensitive) -> use that problem.
         If that problem has no number and a number was given and is unused, assign it.
      3. If number matches problem A but title matches a DIFFERENT problem B -> raise ValueError.
      4. Otherwise create a new problem.

    Returns dict: {"problem_id": int, "attempt_id": int, "created_problem": bool}
    """
    number = clean.get("number")
    title = clean["title"]
    difficulty = clean["difficulty"]
    url = clean.get("url")
    tags_list = clean["tags"]
    tags_str = "|".join(tags_list)

    attempt_date = clean["attempted_on"]
    if isinstance(attempt_date, (datetime.date, datetime.datetime)):
        attempted_on_str = attempt_date.isoformat()
    else:
        attempted_on_str = str(attempt_date)

    time_minutes = clean.get("time_minutes")
    outcome = clean["outcome"]
    notes = clean.get("notes")
    wrong_tries = clean.get("wrong_tries")
    external_key = clean.get("external_key")

    conn = get_connection(custom_path)
    try:
        with conn:
            cursor = conn.cursor()
            existing_prob = _resolve_problem(conn, number, title)

            created_problem = False
            if existing_prob is not None:
                problem_id = existing_prob["id"]
            else:
                created_at_str = attempted_on_str
                cursor.execute(
                    """
                    INSERT INTO problems (number, title, difficulty, url, tags, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (number, title, difficulty, url, tags_str, created_at_str),
                )
                problem_id = cursor.lastrowid
                created_problem = True

            cursor.execute(
                """
                INSERT INTO attempts (problem_id, attempted_on, time_minutes, outcome, notes, source, wrong_tries, external_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (problem_id, attempted_on_str, time_minutes, outcome, notes, source, wrong_tries, external_key),
            )
            attempt_id = cursor.lastrowid

            return {
                "problem_id": problem_id,
                "attempt_id": attempt_id,
                "created_problem": created_problem,
            }
    finally:
        conn.close()


def get_attempts_df(custom_path: str | Path | None = None) -> pd.DataFrame:
    """Retrieve all attempts joined with problem details as a pandas DataFrame.

    Returns an empty DataFrame with expected columns if there are no records.
    """
    conn = get_connection(custom_path)
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                a.id AS attempt_id,
                p.id AS problem_id,
                p.number,
                p.title,
                p.difficulty,
                p.url,
                p.tags,
                a.attempted_on,
                a.time_minutes,
                a.outcome,
                a.notes,
                a.source,
                a.wrong_tries
            FROM attempts a
            JOIN problems p ON a.problem_id = p.id
            ORDER BY a.attempted_on DESC, a.id DESC
        """)
        rows = cursor.fetchall()
    finally:
        conn.close()

    if not rows:
        return pd.DataFrame(columns=COLUMNS_ATTEMPTS_DF)

    records: list[dict[str, Any]] = []
    for r in rows:
        raw_tags = r["tags"]
        tags_list = raw_tags.split("|") if raw_tags else []

        raw_date = r["attempted_on"]
        parsed_date = datetime.date.fromisoformat(raw_date)

        time_val = float(r["time_minutes"]) if r["time_minutes"] is not None else float("nan")
        wrong_val = float(r["wrong_tries"]) if r["wrong_tries"] is not None else float("nan")

        records.append({
            "attempt_id": r["attempt_id"],
            "problem_id": r["problem_id"],
            "number": r["number"],
            "title": r["title"],
            "difficulty": r["difficulty"],
            "url": r["url"],
            "tags": tags_list,
            "attempted_on": parsed_date,
            "time_minutes": time_val,
            "outcome": r["outcome"],
            "notes": r["notes"],
            "source": r["source"] or "manual",
            "wrong_tries": wrong_val,
        })

    return pd.DataFrame(records, columns=COLUMNS_ATTEMPTS_DF)


def delete_attempt(attempt_id: int, custom_path: str | Path | None = None) -> None:
    """Delete an attempt. If the problem has no remaining attempts, delete it too."""
    conn = get_connection(custom_path)
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT problem_id FROM attempts WHERE id = ?",
                (attempt_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return

            problem_id = row["problem_id"]
            cursor.execute("DELETE FROM attempts WHERE id = ?", (attempt_id,))

            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM attempts WHERE problem_id = ?",
                (problem_id,),
            )
            remaining = cursor.fetchone()["cnt"]

            if remaining == 0:
                cursor.execute("DELETE FROM problems WHERE id = ?", (problem_id,))
    finally:
        conn.close()


def count_rows(custom_path: str | Path | None = None) -> dict[str, int]:
    """Count total problems and attempts stored in the database."""
    conn = get_connection(custom_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS cnt FROM problems")
        problems_cnt = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) AS cnt FROM attempts")
        attempts_cnt = cursor.fetchone()["cnt"]

        return {"problems": problems_cnt, "attempts": attempts_cnt}
    finally:
        conn.close()


def get_sync_state(key: str, custom_path: str | Path | None = None) -> str | None:
    """Retrieve a state string by key from sync_state."""
    conn = get_connection(custom_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM sync_state WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row["value"] if row else None
    finally:
        conn.close()


def set_sync_state(key: str, value: str, custom_path: str | Path | None = None) -> None:
    """Set or update a state string in sync_state."""
    conn = get_connection(custom_path)
    try:
        with conn:
            conn.execute(
                "INSERT INTO sync_state (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
    finally:
        conn.close()


def get_known_submission_ids(custom_path: str | Path | None = None) -> set[int]:
    """Return all known LeetCode submission IDs currently stored in lc_submissions."""
    conn = get_connection(custom_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM lc_submissions")
        return {row["id"] for row in cursor.fetchall()}
    finally:
        conn.close()


def insert_submissions(
    rows: list[dict[str, Any]], custom_path: str | Path | None = None
) -> int:
    """Insert submissions into lc_submissions using INSERT OR IGNORE in one transaction.

    Returns the number of newly inserted rows.
    """
    if not rows:
        return 0

    conn = get_connection(custom_path)
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) AS cnt FROM lc_submissions")
            before_count = cursor.fetchone()["cnt"]

            data = [(r["id"], r["slug"], r["status"], r["ts"]) for r in rows]
            cursor.executemany(
                "INSERT OR IGNORE INTO lc_submissions (id, title_slug, status, ts) VALUES (?, ?, ?, ?)",
                data,
            )

            cursor.execute("SELECT COUNT(*) AS cnt FROM lc_submissions")
            after_count = cursor.fetchone()["cnt"]
            return after_count - before_count
    finally:
        conn.close()


def get_all_submissions(custom_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Retrieve all stored submissions ordered chronologically."""
    conn = get_connection(custom_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, title_slug AS slug, status, ts FROM lc_submissions ORDER BY ts ASC, id ASC"
        )
        return [
            {"id": r["id"], "slug": r["slug"], "status": r["status"], "ts": r["ts"]}
            for r in cursor.fetchall()
        ]
    finally:
        conn.close()


def get_catalog(custom_path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Return all cached problem details mapped by title slug."""
    conn = get_connection(custom_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT title_slug, number, title, difficulty, tags FROM lc_problems")
        catalog: dict[str, dict[str, Any]] = {}
        for r in cursor.fetchall():
            tags_list = r["tags"].split("|") if r["tags"] else []
            catalog[r["title_slug"]] = {
                "number": r["number"],
                "title": r["title"],
                "difficulty": r["difficulty"],
                "tags": tags_list,
            }
        return catalog
    finally:
        conn.close()


def save_catalog_rows(
    rows: dict[str, dict[str, Any]], custom_path: str | Path | None = None
) -> int:
    """Insert or replace many problem entries in lc_problems in one transaction."""
    if not rows:
        return 0
    today_str = datetime.date.today().isoformat()
    data = [
        (slug, d["number"], d["title"], d["difficulty"], "|".join(d["tags"]), today_str)
        for slug, d in rows.items()
    ]
    conn = get_connection(custom_path)
    try:
        with conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO lc_problems (title_slug, number, title, difficulty, tags, fetched_on)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                data,
            )
        return len(data)
    finally:
        conn.close()


def save_catalog_row(
    slug: str, details: dict[str, Any], custom_path: str | Path | None = None
) -> None:
    """Insert or replace a problem entry in lc_problems."""
    tags_str = "|".join(details["tags"])
    today_str = datetime.date.today().isoformat()

    conn = get_connection(custom_path)
    try:
        with conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO lc_problems (title_slug, number, title, difficulty, tags, fetched_on)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    slug,
                    details["number"],
                    details["title"],
                    details["difficulty"],
                    tags_str,
                    today_str,
                ),
            )
    finally:
        conn.close()


def apply_sync_plan(
    plans: list[dict[str, Any]],
    processed_slugs: set[str],
    catalog: dict[str, dict[str, Any]],
    custom_path: str | Path | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Apply generated attempt plans in one atomic transaction.

    Processes only slugs that exist in processed_slugs and have a catalog entry.
    progress_cb(done, total) is called after each problem, if given.
    """
    plans_by_slug: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for p in plans:
        plans_by_slug[p["slug"]].append(p)

    inserted = 0
    updated = 0
    unchanged = 0
    removed = 0
    problems_created = 0
    warnings: list[str] = []
    skipped_slugs: list[str] = []

    conn = get_connection(custom_path)
    try:
        with conn:
            cursor = conn.cursor()

            total_slugs = len(processed_slugs)
            for done_slugs, slug in enumerate(processed_slugs, start=1):
                if progress_cb is not None and (done_slugs % 10 == 0 or done_slugs == total_slugs):
                    progress_cb(done_slugs, total_slugs)
                if slug not in catalog:
                    continue

                cat_entry = catalog[slug]
                try:
                    prob = _resolve_problem(conn, cat_entry["number"], cat_entry["title"])
                except ValueError:
                    warnings.append(
                        f"Skipped {slug}: its number and title match two different problems in your data."
                    )
                    skipped_slugs.append(slug)
                    continue

                if prob is not None:
                    prob_id = prob["id"]
                    if not prob["url"]:
                        conn.execute(
                            "UPDATE problems SET url = ? WHERE id = ?",
                            (f"https://leetcode.com/problems/{slug}/", prob_id),
                        )
                else:
                    tags_str = "|".join(cat_entry["tags"])
                    today_str = datetime.date.today().isoformat()
                    cursor.execute(
                        """
                        INSERT INTO problems (number, title, difficulty, url, tags, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            cat_entry["number"],
                            cat_entry["title"],
                            cat_entry["difficulty"],
                            f"https://leetcode.com/problems/{slug}/",
                            tags_str,
                            today_str,
                        ),
                    )
                    prob_id = cursor.lastrowid
                    problems_created += 1

                slug_plans = plans_by_slug.get(slug, [])
                computed_keys: set[str] = set()

                for p in slug_plans:
                    ext_key = p["key"]
                    computed_keys.add(ext_key)

                    attempted_on = p["attempted_on"]
                    if isinstance(attempted_on, (datetime.date, datetime.datetime)):
                        att_on_str = attempted_on.isoformat()
                    else:
                        att_on_str = str(attempted_on)

                    outcome = p["outcome"]
                    wrong_tries = p.get("wrong_tries")
                    notes = p.get("notes")

                    cursor.execute(
                        "SELECT id, attempted_on, outcome, wrong_tries, notes FROM attempts WHERE external_key = ?",
                        (ext_key,),
                    )
                    existing_att = cursor.fetchone()

                    if existing_att is None:
                        cursor.execute(
                            """
                            INSERT INTO attempts (problem_id, attempted_on, time_minutes, outcome, notes, source, wrong_tries, external_key)
                            VALUES (?, ?, NULL, ?, ?, 'leetcode_sync', ?, ?)
                            """,
                            (prob_id, att_on_str, outcome, notes, wrong_tries, ext_key),
                        )
                        inserted += 1
                    else:
                        differs = (
                            existing_att["attempted_on"] != att_on_str
                            or existing_att["outcome"] != outcome
                            or existing_att["wrong_tries"] != wrong_tries
                            or existing_att["notes"] != notes
                        )
                        if differs:
                            cursor.execute(
                                """
                                UPDATE attempts
                                SET problem_id = ?, attempted_on = ?, outcome = ?, wrong_tries = ?, notes = ?
                                WHERE id = ?
                                """,
                                (prob_id, att_on_str, outcome, wrong_tries, notes, existing_att["id"]),
                            )
                            updated += 1
                        else:
                            unchanged += 1

                # Clean up any obsolete synced attempts for this slug that are no longer computed
                prefix = f"lc:{slug}:"
                cursor.execute(
                    "SELECT id, external_key FROM attempts WHERE source = 'leetcode_sync' AND external_key LIKE ?",
                    (f"{prefix}%",),
                )
                for att_row in cursor.fetchall():
                    k = att_row["external_key"]
                    parts = k.split(":")
                    if len(parts) >= 3 and parts[1] == slug:
                        if k not in computed_keys:
                            cursor.execute("DELETE FROM attempts WHERE id = ?", (att_row["id"],))
                            removed += 1

            return {
                "inserted": inserted,
                "updated": updated,
                "unchanged": unchanged,
                "removed": removed,
                "problems_created": problems_created,
                "warnings": warnings,
                "skipped_slugs": skipped_slugs,
            }
    finally:
        conn.close()


def delete_synced_data(custom_path: str | Path | None = None) -> dict[str, int]:
    """Delete all synced attempts, all cached submissions, and sync timestamps.

    Retains manual/csv attempts, problems with remaining attempts, username, and catalog.
    """
    conn = get_connection(custom_path)
    try:
        with conn:
            cursor = conn.cursor()

            cursor.execute("SELECT COUNT(*) AS cnt FROM attempts WHERE source = 'leetcode_sync'")
            deleted_attempts = cursor.fetchone()["cnt"]
            cursor.execute("DELETE FROM attempts WHERE source = 'leetcode_sync'")

            cursor.execute("SELECT COUNT(*) AS cnt FROM lc_submissions")
            deleted_submissions = cursor.fetchone()["cnt"]
            cursor.execute("DELETE FROM lc_submissions")

            cursor.execute(
                "DELETE FROM sync_state WHERE key IN ('last_sync_at', 'last_full_sync_at', 'last_sync_summary')"
            )

            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM problems WHERE id NOT IN (SELECT DISTINCT problem_id FROM attempts)"
            )
            deleted_problems = cursor.fetchone()["cnt"]
            cursor.execute(
                "DELETE FROM problems WHERE id NOT IN (SELECT DISTINCT problem_id FROM attempts)"
            )

            return {
                "deleted_attempts": deleted_attempts,
                "deleted_submissions": deleted_submissions,
                "deleted_problems": deleted_problems,
            }
    finally:
        conn.close()


def get_sync_stats(custom_path: str | Path | None = None) -> dict[str, Any]:
    """Return summary statistics regarding synced data."""
    conn = get_connection(custom_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS cnt FROM lc_submissions")
        submissions_cnt = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) AS cnt FROM attempts WHERE source = 'leetcode_sync'")
        synced_attempts_cnt = cursor.fetchone()["cnt"]

        cursor.execute("SELECT COUNT(*) AS cnt FROM lc_problems")
        catalog_cnt = cursor.fetchone()["cnt"]

        return {
            "submissions": submissions_cnt,
            "synced_attempts": synced_attempts_cnt,
            "catalog_problems": catalog_cnt,
            "last_sync_at": get_sync_state("last_sync_at", custom_path),
            "last_full_sync_at": get_sync_state("last_full_sync_at", custom_path),
            "username": get_sync_state("leetcode_username", custom_path),
        }
    finally:
        conn.close()
