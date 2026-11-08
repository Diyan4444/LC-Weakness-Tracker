"""Input cleaning and validation for problems and attempts.

Used by the Streamlit UI and the CSV import to ensure consistent,
clean data is stored in the database.
"""

from __future__ import annotations

import datetime
from typing import Any

# Allowed tags suggested in the UI
COMMON_TAGS: list[str] = [
    "array",
    "string",
    "hash table",
    "two pointers",
    "sliding window",
    "stack",
    "monotonic stack",
    "queue",
    "linked list",
    "binary search",
    "sorting",
    "prefix sum",
    "matrix",
    "recursion",
    "backtracking",
    "greedy",
    "dynamic programming",
    "tree",
    "binary tree",
    "binary search tree",
    "graph",
    "bfs",
    "dfs",
    "topological sort",
    "union find",
    "heap",
    "trie",
    "intervals",
    "bit manipulation",
    "math",
    "design",
]

# Validation limits
MAX_TAGS: int = 8
MAX_TAG_LENGTH: int = 30
MAX_NOTES_LENGTH: int = 500
MIN_MINUTES: int = 1
MAX_MINUTES: int = 600

# Mapping of accepted outcome values and UI labels to internal database values
OUTCOME_LABEL_TO_KEY: dict[str, str] = {
    "solved_clean": "solved_clean",
    "solved cleanly": "solved_clean",
    "solved_with_struggle": "solved_with_struggle",
    "solved, but struggled": "solved_with_struggle",
    "needed_hint": "needed_hint",
    "needed a hint or solution": "needed_hint",
    "failed": "failed",
    "could not solve": "failed",
}

OUTCOME_KEY_TO_LABEL: dict[str, str] = {
    "solved_clean": "Solved cleanly",
    "solved_with_struggle": "Solved, but struggled",
    "needed_hint": "Needed a hint or solution",
    "failed": "Could not solve",
}

VALID_DIFFICULTIES: set[str] = {"Easy", "Medium", "Hard"}


def clean_tags(value: Any) -> list[str]:
    """Clean and normalize a list or delimited string of tags.

    Converts tags to lowercase, strips outer whitespace, collapses repeated
    inner whitespace, removes duplicates preserving order, and drops empty tags.
    """
    if value is None:
        return []

    raw_items: list[str] = []
    if isinstance(value, (list, tuple, set)):
        for item in value:
            if item is not None:
                raw_items.append(str(item))
    elif isinstance(value, str):
        # Support both pipe and semicolon as tag separators
        normalized = value.replace(";", "|")
        raw_items = normalized.split("|")
    else:
        raw_items = [str(value)]

    cleaned: list[str] = []
    seen: set[str] = set()

    for item in raw_items:
        # Collapse multiple inner spaces into one and lowercase
        tag = " ".join(item.strip().split()).lower()
        if tag and tag not in seen:
            seen.add(tag)
            cleaned.append(tag)

    return cleaned


def clean_attempt_input(
    raw: dict[str, Any],
    today: datetime.date | None = None,
    require_time: bool = True,
) -> tuple[dict[str, Any], list[str]]:
    """Validate and clean user input for a problem attempt.

    Returns a tuple of (cleaned_dict, error_messages). If error_messages
    is non-empty, the caller must not save the attempt. Never raises on bad
    input, returning friendly, specific messages instead.
    """
    if today is None:
        today = datetime.date.today()

    cleaned: dict[str, Any] = {}
    errors: list[str] = []

    # 1. Problem Title
    raw_title = raw.get("title")
    if not isinstance(raw_title, str) or not raw_title.strip():
        errors.append("Problem title is required.")
    else:
        title = " ".join(raw_title.strip().split())
        if len(title) > 150:
            errors.append("Title must be at most 150 characters.")
        else:
            cleaned["title"] = title

    # 2. LeetCode Number (optional)
    raw_number = raw.get("number")
    if raw_number is None or (isinstance(raw_number, str) and not raw_number.strip()):
        cleaned["number"] = None
    else:
        # Must be an integer > 0 (reject decimals, booleans, negatives, non-digits)
        valid_number = False
        parsed_number = None

        if isinstance(raw_number, bool):
            valid_number = False
        elif isinstance(raw_number, int):
            if raw_number > 0:
                valid_number = True
                parsed_number = raw_number
        elif isinstance(raw_number, float):
            # Reject floats (decimals) even if whole, per specification
            valid_number = False
        elif isinstance(raw_number, str):
            s = raw_number.strip()
            if s.isdigit() and int(s) > 0:
                valid_number = True
                parsed_number = int(s)

        if valid_number and parsed_number is not None:
            cleaned["number"] = parsed_number
        else:
            errors.append("Problem number must be a positive whole number.")

    # 3. Difficulty (required)
    raw_diff = raw.get("difficulty")
    if isinstance(raw_diff, str):
        diff = raw_diff.strip().capitalize()
        if diff in VALID_DIFFICULTIES:
            cleaned["difficulty"] = diff
        else:
            errors.append("Difficulty must be Easy, Medium, or Hard.")
    else:
        errors.append("Difficulty must be Easy, Medium, or Hard.")

    # 4. Problem URL (optional)
    raw_url = raw.get("url")
    if raw_url is None or (isinstance(raw_url, str) and not raw_url.strip()):
        cleaned["url"] = None
    elif isinstance(raw_url, str):
        url = raw_url.strip()
        if url.startswith("http://") or url.startswith("https://"):
            cleaned["url"] = url
        else:
            errors.append("URL must start with http:// or https://.")
    else:
        errors.append("URL must start with http:// or https://.")

    # 5. Tags (required, 1 to 8 tags, max 30 chars each)
    tags = clean_tags(raw.get("tags"))
    if not tags:
        errors.append("At least one tag is required.")
    else:
        if len(tags) > MAX_TAGS:
            errors.append(f"At most {MAX_TAGS} tags are allowed.")
        for tag in tags:
            if len(tag) > MAX_TAG_LENGTH:
                errors.append(f"Tag '{tag}' exceeds maximum length of {MAX_TAG_LENGTH} characters.")
                break
        cleaned["tags"] = tags

    # 6. Attempt Date (required, cannot be in future)
    raw_date = raw.get("attempted_on")
    if raw_date is None or (isinstance(raw_date, str) and not raw_date.strip()):
        errors.append("Attempt date is required.")
    else:
        parsed_date: datetime.date | None = None
        if isinstance(raw_date, datetime.datetime):
            parsed_date = raw_date.date()
        elif isinstance(raw_date, datetime.date):
            parsed_date = raw_date
        elif isinstance(raw_date, str):
            try:
                parsed_date = datetime.date.fromisoformat(raw_date.strip())
            except ValueError:
                errors.append("Date must be in YYYY-MM-DD format.")
        else:
            errors.append("Date must be in YYYY-MM-DD format.")

        if parsed_date is not None:
            if parsed_date > today:
                errors.append("Attempt date cannot be in the future.")
            else:
                cleaned["attempted_on"] = parsed_date

    # 7. Time taken in minutes (required when require_time=True, 1 to 600)
    raw_time = raw.get("time_minutes")
    if raw_time is None or (isinstance(raw_time, str) and not raw_time.strip()):
        if require_time:
            errors.append("Time must be between 1 and 600 minutes.")
        else:
            cleaned["time_minutes"] = None
    elif isinstance(raw_time, bool):
        errors.append("Time must be between 1 and 600 minutes.")
    else:
        parsed_time: int | None = None
        if isinstance(raw_time, int):
            parsed_time = raw_time
        elif isinstance(raw_time, str):
            s = raw_time.strip()
            if s.isdigit():
                parsed_time = int(s)

        if parsed_time is not None and MIN_MINUTES <= parsed_time <= MAX_MINUTES:
            cleaned["time_minutes"] = parsed_time
        else:
            errors.append("Time must be between 1 and 600 minutes.")

    # 8. Outcome (required)
    raw_outcome = raw.get("outcome")
    if isinstance(raw_outcome, str):
        normalized_outcome = " ".join(raw_outcome.strip().lower().split())
        mapped_outcome = OUTCOME_LABEL_TO_KEY.get(normalized_outcome)
        if mapped_outcome:
            cleaned["outcome"] = mapped_outcome
        else:
            errors.append(
                "Outcome must be one of: Solved cleanly, Solved, but struggled, "
                "Needed a hint or solution, Could not solve."
            )
    else:
        errors.append(
            "Outcome must be one of: Solved cleanly, Solved, but struggled, "
            "Needed a hint or solution, Could not solve."
        )

    # 9. Notes (optional, max 500 characters)
    raw_notes = raw.get("notes")
    if raw_notes is None or (isinstance(raw_notes, str) and not raw_notes.strip()):
        cleaned["notes"] = None
    elif isinstance(raw_notes, str):
        notes = raw_notes.strip()
        if len(notes) > MAX_NOTES_LENGTH:
            errors.append(f"Notes must be at most {MAX_NOTES_LENGTH} characters.")
        else:
            cleaned["notes"] = notes
    else:
        errors.append("Notes must be a text string.")

    # 10. Wrong tries (optional, integer 0 to 1000)
    raw_wrong = raw.get("wrong_tries")
    if raw_wrong is None or (isinstance(raw_wrong, str) and not raw_wrong.strip()):
        cleaned["wrong_tries"] = None
    elif isinstance(raw_wrong, bool):
        errors.append("Wrong tries must be a whole number between 0 and 1000.")
    else:
        parsed_wrong: int | None = None
        if isinstance(raw_wrong, int):
            parsed_wrong = raw_wrong
        elif isinstance(raw_wrong, str):
            s = raw_wrong.strip()
            if s.isdigit():
                parsed_wrong = int(s)

        if parsed_wrong is not None and 0 <= parsed_wrong <= 1000:
            cleaned["wrong_tries"] = parsed_wrong
        else:
            errors.append("Wrong tries must be a whole number between 0 and 1000.")

    # Optional external_key pass-through if provided
    if raw.get("external_key"):
        cleaned["external_key"] = str(raw["external_key"]).strip()

    return cleaned, errors


def parse_csv_attempt_row(
    row: list[str],
    col_index: dict[str, int],
    today: datetime.date | None = None,
) -> tuple[dict[str, Any] | None, list[str]]:
    """Parse and clean a single CSV row of attempt data using column index mapping.

    Handles optional columns (number, url, notes, wrong_tries). time_minutes may be blank.
    """
    def get_val(col_name: str) -> str | None:
        idx = col_index.get(col_name)
        if idx is not None and idx < len(row):
            val = row[idx].strip()
            return val if val else None
        return None

    raw = {
        "title": get_val("title") or "",
        "difficulty": get_val("difficulty") or "",
        "tags": get_val("tags") or "",
        "attempted_on": get_val("date") or "",
        "time_minutes": get_val("time_minutes"),
        "outcome": get_val("outcome") or "",
        "number": get_val("number"),
        "url": get_val("url"),
        "notes": get_val("notes"),
        "wrong_tries": get_val("wrong_tries"),
    }
    cleaned, errors = clean_attempt_input(raw, today=today, require_time=False)
    if errors:
        return None, errors
    return cleaned, []


    return cleaned, errors
