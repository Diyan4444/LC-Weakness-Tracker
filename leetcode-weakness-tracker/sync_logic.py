"""Pure domain logic for grouping LeetCode submissions into practice sessions and attempts."""

from __future__ import annotations

import collections
import datetime
from typing import Any

# Maximum gap between submissions of the same problem before starting a new session
SESSION_GAP_HOURS: int = 12

# Maximum wrong tries to still classify an accepted session as "solved_with_struggle"
STRUGGLE_MAX_WRONG_TRIES: int = 3

# Statuses that do not count as practice attempts
IGNORED_STATUSES: set[str] = {
    "compile error",
    "internal error",
    "pending",
    "judging",
}

# Tag normalization mappings to standardize LeetCode tag names with app conventions
TAG_ALIASES: dict[str, str] = {
    "breadth-first search": "bfs",
    "depth-first search": "dfs",
}


def normalize_tags(topic_tags: list[dict[str, Any]] | None) -> list[str]:
    """Normalize and clean LeetCode topic tags.

    Applies lowercase, whitespace collapsing, tag aliases, duplicate removal,
    character limit truncation, and caps at 8 tags. Returns ['untagged'] if empty.
    """
    if not topic_tags:
        return ["untagged"]

    cleaned: list[str] = []
    seen: set[str] = set()

    for item in topic_tags:
        if not isinstance(item, dict):
            continue
        raw_name = item.get("name")
        if not raw_name or not isinstance(raw_name, str):
            continue

        tag = " ".join(raw_name.strip().split()).lower()
        if not tag:
            continue

        tag = TAG_ALIASES.get(tag, tag)
        tag = tag[:30]

        if tag and tag not in seen:
            seen.add(tag)
            cleaned.append(tag)
            if len(cleaned) == 8:
                break

    if not cleaned:
        return ["untagged"]

    return cleaned


def outcome_from_session(has_accepted: bool, wrong_tries: int) -> str:
    """Determine estimated outcome from session performance metrics."""
    if has_accepted:
        if wrong_tries == 0:
            return "solved_clean"
        elif 1 <= wrong_tries <= STRUGGLE_MAX_WRONG_TRIES:
            return "solved_with_struggle"
        else:
            return "needed_hint"
    else:
        return "failed"


def build_sessions(submissions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group submissions of one problem into practice sessions and create attempt plans.

    Submissions with duplicate IDs or ignored statuses are discarded.
    Submissions separated by more than SESSION_GAP_HOURS form separate sessions.
    """
    if not submissions:
        return []

    # 1. Deduplicate by submission ID
    seen_ids: set[int] = set()
    deduped: list[dict[str, Any]] = []
    for sub in submissions:
        sub_id = int(sub["id"])
        if sub_id not in seen_ids:
            seen_ids.add(sub_id)
            deduped.append(sub)

    # 2. Filter out ignored statuses
    counted: list[dict[str, Any]] = []
    for sub in deduped:
        status_text = str(sub.get("status", "")).strip().lower()
        if status_text not in IGNORED_STATUSES:
            counted.append(sub)

    if not counted:
        return []

    # 3. Sort strictly by timestamp, then ID ascending
    counted.sort(key=lambda s: (int(s["ts"]), int(s["id"])))

    # 4. Group into sessions based on time gap
    gap_seconds = SESSION_GAP_HOURS * 3600
    session_groups: list[list[dict[str, Any]]] = []
    current_group: list[dict[str, Any]] = [counted[0]]

    for sub in counted[1:]:
        prev_ts = int(current_group[-1]["ts"])
        curr_ts = int(sub["ts"])
        if curr_ts - prev_ts > gap_seconds:
            session_groups.append(current_group)
            current_group = [sub]
        else:
            current_group.append(sub)
    session_groups.append(current_group)

    # 5. Process each session
    plans: list[dict[str, Any]] = []
    slug = counted[0]["slug"]

    for group in session_groups:
        first_sub_id = group[0]["id"]
        external_key = f"lc:{slug}:{first_sub_id}"

        last_ts = int(group[-1]["ts"])
        attempted_on = datetime.datetime.fromtimestamp(last_ts).date()

        # Check for accepted submissions and count wrong tries before the first accepted
        first_accepted_idx = -1
        for idx, sub in enumerate(group):
            if str(sub.get("status", "")).strip().lower() == "accepted":
                first_accepted_idx = idx
                break

        has_accepted = first_accepted_idx != -1
        if has_accepted:
            wrong_tries = first_accepted_idx
        else:
            wrong_tries = len(group)

        outcome = outcome_from_session(has_accepted, wrong_tries)

        if has_accepted:
            if wrong_tries == 0:
                tries_str = "no wrong tries"
            elif wrong_tries == 1:
                tries_str = "1 wrong try"
            else:
                tries_str = f"{wrong_tries} wrong tries"
            notes = f"Synced from LeetCode (estimated outcome): {tries_str} before the first accepted submission."
        else:
            notes = f"Synced from LeetCode (estimated outcome): {wrong_tries} wrong tries, no accepted submission in this session."

        plans.append({
            "slug": slug,
            "key": external_key,
            "attempted_on": attempted_on,
            "outcome": outcome,
            "wrong_tries": wrong_tries,
            "has_accepted": has_accepted,
            "notes": notes,
        })

    return plans


def build_plans(all_submissions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group all submissions by slug and return flat list of attempt plan dicts."""
    grouped: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for sub in all_submissions:
        grouped[sub["slug"]].append(sub)

    plans: list[dict[str, Any]] = []
    for slug, subs in grouped.items():
        plans.extend(build_sessions(subs))

    return plans
