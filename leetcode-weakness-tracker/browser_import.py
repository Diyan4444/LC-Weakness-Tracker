"""Parse the JSON file produced by tools/export_leetcode_history.js.

This is the fallback for when LeetCode's Cloudflare check blocks the app's own requests:
the user's logged-in browser downloads their history, and the app only reads the file.
The file is treated as untrusted input and validated field by field.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from leetcode_client import parse_question

EXPORT_FORMAT: str = "lc-weakness-tracker/v1"
MAX_FILE_BYTES: int = 50 * 1024 * 1024
MAX_SUBMISSIONS: int = 200_000
SCRIPT_PATH: Path = Path(__file__).resolve().parent / "tools" / "export_leetcode_history.js"


class ExportFileError(ValueError):
    """Raised when the uploaded file is not a usable export."""


def export_script() -> str:
    """Return the browser export script so the app can show it with a copy button."""
    return SCRIPT_PATH.read_text(encoding="utf-8")


def parse_export(raw: bytes) -> dict[str, Any]:
    """Validate an export file.

    Returns {"rows": [...], "details": {slug: {...}}, "skipped": int, "complete": bool, "notes": [...]}.
    Rows have the same shape as leetcode_client.fetch_submissions rows.
    """
    if len(raw) > MAX_FILE_BYTES:
        raise ExportFileError("The file is larger than 50 MB. Is this the right file?")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as err:
        raise ExportFileError("This is not a valid JSON file.") from err

    if not isinstance(data, dict) or data.get("format") != EXPORT_FORMAT:
        raise ExportFileError(
            "This file was not made by the export script. Run the script from this page "
            "on leetcode.com and upload the leetcode_export.json it downloads."
        )

    raw_subs = data.get("submissions")
    raw_problems = data.get("problems")
    if not isinstance(raw_subs, list) or not isinstance(raw_problems, dict):
        raise ExportFileError("The file is missing its submissions or problems section.")
    if len(raw_subs) > MAX_SUBMISSIONS:
        raise ExportFileError("The file has an unrealistic number of submissions.")

    rows: list[dict[str, Any]] = []
    skipped = 0
    for item in raw_subs:
        try:
            sub_id = int(item["id"])
            ts = int(item["ts"])
            slug = str(item["slug"]).strip()
            status = str(item["status"]).strip()
        except (KeyError, TypeError, ValueError):
            skipped += 1
            continue
        if sub_id <= 0 or ts <= 0 or not slug or not status or len(slug) > 200 or len(status) > 50:
            skipped += 1
            continue
        if status.lower() == "pending":
            continue
        rows.append({"id": sub_id, "slug": slug, "status": status, "ts": ts})

    details: dict[str, dict[str, Any]] = {}
    for slug, question in raw_problems.items():
        parsed = parse_question(question)
        if parsed is not None and isinstance(slug, str):
            details[slug] = parsed

    # Older exports have no "complete" flag; treat them as complete.
    complete = data.get("complete", True) is not False
    notes = [str(n)[:300] for n in data.get("notes", []) if isinstance(n, str)][:10]

    return {"rows": rows, "details": details, "skipped": skipped, "complete": complete, "notes": notes}
