"""Coordination service connecting LeetCode client, sync logic, and SQLite database."""

from __future__ import annotations

import datetime
from typing import Any, Callable

import db
import leetcode_client
from sync_logic import build_plans


def run_sync(
    full: bool = False,
    progress_cb: Callable[[str, int, int | None, str], None] | None = None,
) -> dict[str, Any]:
    """Execute submission synchronization from LeetCode.

    Steps in order:
      1. Validate credentials.
      2. Verify active session and record username.
      3. Determine mode (incremental if full=False and last_full_sync_at exists, else full).
      4. Fetch submissions and insert into lc_submissions.
      5. Fetch and cache metadata for any uncached problem slugs.
      6. Build sessions and apply sync plan in an atomic transaction.
      7. Record completion timestamp and summary.
      8. Return comprehensive sync report.
    """
    # 1. Credentials check
    leetcode_client.get_credentials()

    # 2. Verify session
    if progress_cb:
        progress_cb("Checking login", 0, 1, "Verifying LeetCode session...")
    username = leetcode_client.verify_session()
    db.set_sync_state("leetcode_username", username)

    # 3. Determine synchronization mode
    has_prior_full = db.get_sync_state("last_full_sync_at") is not None
    mode = "incremental" if (not full and has_prior_full) else "full"

    # 4. Fetch submissions
    known_ids = db.get_known_submission_ids() if mode == "incremental" else None
    fetch_res = leetcode_client.fetch_submissions(known_ids=known_ids, progress_cb=progress_cb)
    rows = fetch_res["rows"]

    new_submissions_count = db.insert_submissions(rows)

    warnings: list[str] = []
    if fetch_res.get("hit_page_limit"):
        warnings.append(
            "Reached maximum page limit (1000 pages). Some older submissions may not have been downloaded."
        )

    # 5. Problem details cache update
    catalog = db.get_catalog()
    all_stored = db.get_all_submissions()
    all_slugs = {s["slug"] for s in all_stored}
    missing_slugs = [slug for slug in sorted(all_slugs) if slug not in catalog]

    skipped_no_metadata: list[str] = []
    stopped_early: str | None = None

    total_missing = len(missing_slugs)
    for idx, slug in enumerate(missing_slugs, start=1):
        if progress_cb:
            progress_cb(
                "Fetching problem details",
                idx,
                total_missing,
                f"Fetching metadata for {slug} ({idx}/{total_missing})...",
            )
        try:
            details = leetcode_client.fetch_problem_details(slug)
            if details is not None:
                db.save_catalog_row(slug, details)
                catalog[slug] = details
            else:
                skipped_no_metadata.append(slug)
        except (
            leetcode_client.AuthError,
            leetcode_client.BlockedError,
            leetcode_client.RateLimitError,
            leetcode_client.NetworkError,
        ) as err:
            stopped_early = str(err)
            break

    # 6. Build attempt plans and apply atomically
    if progress_cb:
        progress_cb("Building attempts", 0, 1, "Generating practice sessions and updating schedule...")

    # Always re-read all stored submissions to ensure full repair of any interrupted sync
    all_submissions_for_plan = db.get_all_submissions()
    plans = build_plans(all_submissions_for_plan)
    processed_slugs = {
        slug for slug in all_slugs if slug in catalog and slug not in skipped_no_metadata
    }

    plan_res = db.apply_sync_plan(plans, processed_slugs, catalog)
    warnings.extend(plan_res.get("warnings", []))

    # Mark last_full_sync_at if this was a completed full sync
    now_iso = datetime.datetime.now().isoformat()
    if mode == "full" and stopped_early is None:
        db.set_sync_state("last_full_sync_at", now_iso)

    # 7. Record sync state
    summary_text = (
        f"Mode: {mode}, New submissions: {new_submissions_count}, "
        f"Attempts added: {plan_res['inserted']}, Updated: {plan_res['updated']}"
    )
    db.set_sync_state("last_sync_at", now_iso)
    db.set_sync_state("last_sync_summary", summary_text)

    # 8. Return detailed report
    return {
        "mode": mode,
        "username": username,
        "method": fetch_res["method"],
        "new_submissions": new_submissions_count,
        "total_submissions": len(all_submissions_for_plan),
        "problems_in_data": len(all_slugs),
        "attempts_inserted": plan_res["inserted"],
        "attempts_updated": plan_res["updated"],
        "attempts_unchanged": plan_res["unchanged"],
        "attempts_removed": plan_res["removed"],
        "problems_created": plan_res["problems_created"],
        "skipped_no_metadata": skipped_no_metadata,
        "warnings": warnings,
        "stopped_early": stopped_early,
    }


def rebuild_from_scratch(
    progress_cb: Callable[[str, int, int | None, str], None] | None = None,
) -> dict[str, Any]:
    """Delete all synced attempts and cached submissions, then perform a complete re-sync.

    Preserves manual and CSV attempts as well as the problems catalog.
    """
    db.delete_synced_data()
    return run_sync(full=True, progress_cb=progress_cb)


def import_browser_export(
    export: dict[str, Any],
    progress_cb: Callable[[str, int, int | None, str], None] | None = None,
) -> dict[str, Any]:
    """Import a parsed browser export (see browser_import.parse_export) without any network calls.

    Stores submissions and problem details, then rebuilds synced attempts exactly like run_sync.
    Problems already cached from an earlier sync are reused when the file lacks their details.
    progress_cb(phase, done, total, message) uses a fixed scale of 0..100 for done/total.
    """
    def report(pct: int, phase: str, message: str) -> None:
        if progress_cb:
            progress_cb(phase, pct, 100, message)

    rows = export["rows"]
    report(5, "Saving submissions", f"Saving {len(rows)} submissions...")
    new_submissions_count = db.insert_submissions(rows)

    report(20, "Saving problem details", f"Saving details for {len(export['details'])} problems...")
    db.save_catalog_rows(export["details"])

    report(30, "Reading data", "Reading all stored submissions...")
    catalog = db.get_catalog()
    all_submissions = db.get_all_submissions()
    all_slugs = {s["slug"] for s in all_submissions}
    missing = sorted(slug for slug in all_slugs if slug not in catalog)

    report(40, "Grouping attempts", "Grouping submissions into practice attempts...")
    plans = build_plans(all_submissions)
    processed_slugs = {slug for slug in all_slugs if slug in catalog}

    def on_plan_progress(done: int, total: int) -> None:
        # Building attempts is the slow part: map it onto 45%..95%
        pct = 45 + int(50 * done / total) if total else 95
        report(pct, "Building attempts", f"Updating attempts: {done}/{total} problems")

    report(45, "Building attempts", f"Updating attempts for {len(processed_slugs)} problems...")
    plan_res = db.apply_sync_plan(plans, processed_slugs, catalog, progress_cb=on_plan_progress)
    report(97, "Finishing", "Saving sync status...")

    now_iso = datetime.datetime.now().isoformat()
    db.set_sync_state("last_sync_at", now_iso)
    # A complete export holds the full history, so later "Sync now" runs can be incremental.
    if export.get("complete", True):
        db.set_sync_state("last_full_sync_at", now_iso)
    db.set_sync_state(
        "last_sync_summary",
        f"Mode: browser import, New submissions: {new_submissions_count}, "
        f"Attempts added: {plan_res['inserted']}, Updated: {plan_res['updated']}",
    )

    warnings = list(plan_res.get("warnings", []))
    stopped_early = None
    if export.get("complete") is False:
        reason = "; ".join(export.get("notes") or []) or "unknown reason"
        stopped_early = (
            "This export is partial: the browser script stopped before collecting everything "
            f"({reason}). What it collected was imported. Run the script again later and import "
            "the new file; submissions you already have are skipped."
        )
    if export.get("skipped"):
        warnings.append(f"{export['skipped']} malformed submission row(s) in the file were skipped.")

    return {
        "mode": "browser import",
        "username": db.get_sync_state("leetcode_username") or "",
        "method": "browser_export",
        "new_submissions": new_submissions_count,
        "total_submissions": len(all_submissions),
        "problems_in_data": len(all_slugs),
        "attempts_inserted": plan_res["inserted"],
        "attempts_updated": plan_res["updated"],
        "attempts_unchanged": plan_res["unchanged"],
        "attempts_removed": plan_res["removed"],
        "problems_created": plan_res["problems_created"],
        "skipped_no_metadata": missing,
        "warnings": warnings,
        "stopped_early": stopped_early,
    }
