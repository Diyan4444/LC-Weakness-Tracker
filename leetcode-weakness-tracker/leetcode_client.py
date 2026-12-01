"""LeetCode HTTP and GraphQL client for session verification and submission synchronization.

LeetCode can change these unofficial endpoints and query shapes without notice.
All network requests are performed through this module using defensive parsing.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import time
from typing import Any, Callable
from dotenv import load_dotenv
import requests

from sync_logic import normalize_tags

# LeetCode endpoint URLs
GRAPHQL_URL: str = "https://leetcode.com/graphql"
SUBMISSIONS_URL: str = "https://leetcode.com/api/submissions/"

# Pagination and rate-limiting constants
PAGE_SIZE: int = 20
MAX_PAGES: int = 1000  # Safety circuit breaker to avoid infinite loops
REQUEST_DELAY_SECONDS: float = 0.6  # Polite delay between consecutive requests
REQUEST_TIMEOUT_SECONDS: int = 15
MAX_RETRIES: int = 3
USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# GraphQL query strings
# LeetCode can change these without notice
QUERY_USER_STATUS: str = """
query globalData {
  userStatus {
    isSignedIn
    username
  }
}
"""

QUERY_PROBLEMSET_QUESTIONS: str = """
query problemsetQuestionList($categorySlug: String, $limit: Int, $skip: Int, $filters: QuestionListFilterInput) {
  problemsetQuestionList: questionList(
    categorySlug: $categorySlug
    limit: $limit
    skip: $skip
    filters: $filters
  ) {
    total: totalNum
    questions: data {
      titleSlug
    }
  }
}
"""

QUERY_SUBMISSION_LIST: str = """
query submissionList($offset: Int!, $limit: Int!, $lastKey: String, $questionSlug: String!) {
  submissionList(
    offset: $offset
    limit: $limit
    lastKey: $lastKey
    questionSlug: $questionSlug
  ) {
    lastKey
    hasNext
    submissions {
      id
      statusDisplay
      timestamp
    }
  }
}
"""

QUERY_QUESTION_DATA: str = """
query questionData($titleSlug: String!) {
  question(titleSlug: $titleSlug) {
    questionFrontendId
    title
    titleSlug
    difficulty
    topicTags {
      name
      slug
    }
  }
}
"""

# Track whether load_dotenv has run once
_DOTENV_LOADED: bool = False


# Custom exception hierarchy
class LeetCodeError(Exception):
    """Base exception for LeetCode client errors."""


class CredentialsMissingError(LeetCodeError):
    """Raised when one or both required environment variables are absent."""


class AuthError(LeetCodeError):
    """Raised when authentication credentials are invalid or expired."""


class BlockedError(LeetCodeError):
    """Raised when bot detection or Cloudflare blocks the request."""


class RateLimitError(LeetCodeError):
    """Raised when HTTP 429 Too Many Requests persists after retries."""


class ResponseShapeError(LeetCodeError):
    """Raised when LeetCode returns data missing expected fields or types."""


class NetworkError(LeetCodeError):
    """Raised on connection dropouts or request timeouts."""


def _clean_credential_value(val: str | None) -> str:
    """Strip whitespace, newlines, and surrounding quotes from secret values."""
    if not val:
        return ""
    cleaned = val.strip()
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (
        cleaned.startswith("'") and cleaned.endswith("'")
    ):
        cleaned = cleaned[1:-1].strip()
    return cleaned


def reload_credentials() -> None:
    """Reload environment variables from .env file overriding current values."""
    global _DOTENV_LOADED
    load_dotenv(override=True)
    _DOTENV_LOADED = True


def get_credentials() -> tuple[str, str]:
    """Read and validate LEETCODE_SESSION and LEETCODE_CSRF_TOKEN.

    Reads environment variables dynamically at call time without exposing values.
    """
    global _DOTENV_LOADED
    if not _DOTENV_LOADED:
        load_dotenv(override=False)
        _DOTENV_LOADED = True

    session = _clean_credential_value(os.getenv("LEETCODE_SESSION"))
    csrf = _clean_credential_value(os.getenv("LEETCODE_CSRF_TOKEN"))

    missing: list[str] = []
    if not session:
        missing.append("LEETCODE_SESSION")
    if not csrf:
        missing.append("LEETCODE_CSRF_TOKEN")

    if missing:
        raise CredentialsMissingError(
            f"Missing required environment variable(s): {', '.join(missing)}"
        )

    return session, csrf


def credentials_status() -> dict[str, Any]:
    """Check whether .env exists and report status of credentials without revealing secrets."""
    global _DOTENV_LOADED
    if not _DOTENV_LOADED:
        load_dotenv(override=False)
        _DOTENV_LOADED = True

    session = _clean_credential_value(os.getenv("LEETCODE_SESSION"))
    csrf = _clean_credential_value(os.getenv("LEETCODE_CSRF_TOKEN"))

    # Search for .env in current working dir or parent
    env_found = (
        Path(".env").exists()
        or Path(__file__).resolve().parent.joinpath(".env").exists()
        or Path(__file__).resolve().parent.parent.joinpath(".env").exists()
    )

    return {
        "env_file_found": env_found,
        "LEETCODE_SESSION": "set" if session else "missing",
        "LEETCODE_CSRF_TOKEN": "set" if csrf else "missing",
    }


def _safe_filter_secrets(message: str, session: str, csrf: str) -> str:
    """Remove any accidental appearances of secret values in error messages."""
    sanitized = message
    if session and session in sanitized:
        sanitized = sanitized.replace(session, "[REDACTED]")
    if csrf and csrf in sanitized:
        sanitized = sanitized.replace(csrf, "[REDACTED]")
    return sanitized


def _request_with_retry(
    method: str,
    url: str,
    session: str,
    csrf: str,
    json_data: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    phase_name: str = "request",
) -> dict[str, Any]:
    """Execute an HTTP request against authorized leetcode.com endpoints with retries.

    Cookies are only ever sent to hardcoded LeetCode endpoints.
    """
    if url not in (GRAPHQL_URL, SUBMISSIONS_URL):
        raise ValueError(f"Unauthorized URL target: {url}")

    headers = {
        "User-Agent": USER_AGENT,
        "Referer": "https://leetcode.com/",
        "Origin": "https://leetcode.com",
        "Cookie": f"LEETCODE_SESSION={session}; csrftoken={csrf}",
    }
    if method == "POST":
        headers["Content-Type"] = "application/json"
        headers["x-csrftoken"] = csrf

    client = requests.Session()
    client.trust_env = False

    retries = 0
    backoff_delay = 1.0

    while True:
        time.sleep(REQUEST_DELAY_SECONDS)
        try:
            resp = client.request(
                method,
                url,
                headers=headers,
                json=json_data,
                params=params,
                timeout=REQUEST_TIMEOUT_SECONDS,
                allow_redirects=False,
            )

            # 1. Check for redirects (3xx means unauthenticated)
            if 300 <= resp.status_code < 400:
                raise AuthError(
                    "Your LeetCode session looks expired or invalid. "
                    "Log in to leetcode.com again, copy fresh cookie values into .env, "
                    "click Reload credentials and try again."
                )

            # 2. HTML 403/503 pages: tell Cloudflare blocks apart from CSRF/login rejections
            if resp.status_code in (403, 503):
                html_error = _classify_html_rejection(resp)
                if html_error is not None:
                    raise html_error

            # 3. Check for 401 or 403 JSON auth failure
            if resp.status_code in (401, 403):
                raise AuthError(
                    "Your LeetCode session looks expired or invalid. "
                    "Log in to leetcode.com again, copy fresh cookie values into .env, "
                    "click Reload credentials and try again."
                )

            # 4. Check for 404 (not found)
            if resp.status_code == 404:
                raise LeetCodeError(f"LeetCode resource not found ({phase_name}) [404].")

            # 5. Rate limit (429)
            if resp.status_code == 429:
                if retries < MAX_RETRIES:
                    retry_after_hdr = resp.headers.get("Retry-After")
                    sleep_time = backoff_delay
                    if retry_after_hdr and retry_after_hdr.isdigit():
                        sleep_time = min(int(retry_after_hdr), 30)
                    time.sleep(sleep_time)
                    retries += 1
                    backoff_delay *= 2
                    continue
                else:
                    raise RateLimitError(
                        "LeetCode asked us to slow down. Wait a few minutes and try again."
                    )

            # 6. Server errors (5xx)
            if 500 <= resp.status_code < 600:
                if retries < MAX_RETRIES:
                    time.sleep(backoff_delay)
                    retries += 1
                    backoff_delay *= 2
                    continue
                else:
                    raise NetworkError(
                        "Could not reach leetcode.com. Check your internet connection."
                    )

            # 7. Parse response body as JSON
            try:
                data = resp.json()
            except Exception as e:
                raise ResponseShapeError(
                    f"LeetCode returned data in an unexpected format ({phase_name}). The site may have changed."
                ) from e

            # 8. Check GraphQL errors list
            if isinstance(data, dict) and data.get("errors"):
                errors_list = data["errors"]
                if errors_list and isinstance(errors_list, list):
                    first_err = errors_list[0]
                    err_msg = (
                        first_err.get("message", "Unknown GraphQL error")
                        if isinstance(first_err, dict)
                        else str(first_err)
                    )
                    safe_msg = _safe_filter_secrets(err_msg, session, csrf)
                    raise LeetCodeError(safe_msg)

            return data

        except (requests.ConnectionError, requests.Timeout) as net_err:
            if retries < MAX_RETRIES:
                time.sleep(backoff_delay)
                retries += 1
                backoff_delay *= 2
                continue
            else:
                raise NetworkError(
                    "Could not reach leetcode.com. Check your internet connection."
                ) from net_err


BLOCKED_MESSAGE: str = (
    "LeetCode's Cloudflare check blocked this app's request (HTTP {status}). This targets "
    "scripts, not your account, and waiting does not always help. Use 'Import from your "
    "browser' on this page instead: it downloads your history from your own logged-in "
    "browser tab, which is not blocked."
)

CSRF_MESSAGE: str = (
    "LeetCode rejected the request because the CSRF token did not match (HTTP 403). "
    "Copy BOTH cookie values again from the same logged-in leetcode.com tab "
    "(LEETCODE_SESSION and csrftoken), paste them into .env, click Reload credentials "
    "and try again."
)

_CLOUDFLARE_MARKERS: tuple[str, ...] = (
    "just a moment",
    "cf-chl",
    "challenge-platform",
    "attention required",
    "cf-ray",
    "cloudflare",
)


def _classify_html_rejection(resp: Any) -> LeetCodeError | None:
    """Turn an HTML 403/503 page into the right error, or None if it is not HTML.

    LeetCode returns HTML both for Cloudflare challenges and for Django CSRF failures,
    and the two need very different fixes.
    """
    body_text = (resp.text or "").lower()
    headers = {k.lower(): str(v).lower() for k, v in (resp.headers or {}).items()}
    is_html = "<html" in body_text or "<!doctype html" in body_text
    is_cloudflare = headers.get("cf-mitigated") == "challenge" or any(
        marker in body_text for marker in _CLOUDFLARE_MARKERS
    )

    if is_cloudflare:
        return BlockedError(BLOCKED_MESSAGE.format(status=resp.status_code))
    if resp.status_code == 403 and "csrf" in body_text:
        return AuthError(CSRF_MESSAGE)
    if is_html and resp.status_code == 403:
        return AuthError(
            "LeetCode refused the request (HTTP 403). Your cookies are most likely expired "
            "or copied from different sessions. Copy fresh LEETCODE_SESSION and csrftoken "
            "values, click Reload credentials and try again. If that does not help, use "
            "'Import from your browser'."
        )
    if is_html:
        return BlockedError(BLOCKED_MESSAGE.format(status=resp.status_code))
    return None


def verify_session() -> str:
    """Verify credentials and return the logged-in username.

    Raises AuthError if not signed in.
    """
    session, csrf = get_credentials()
    payload = {"query": QUERY_USER_STATUS}

    data = _request_with_retry(
        "POST",
        GRAPHQL_URL,
        session,
        csrf,
        json_data=payload,
        phase_name="verify_session",
    )

    if not isinstance(data, dict) or "data" not in data:
        raise ResponseShapeError(
            "LeetCode returned data in an unexpected format (verify_session). The site may have changed."
        )

    user_status = data.get("data", {}).get("userStatus")
    if not isinstance(user_status, dict):
        raise ResponseShapeError(
            "LeetCode returned data in an unexpected format (verify_session). The site may have changed."
        )

    if not user_status.get("isSignedIn"):
        raise AuthError(
            "Your LeetCode session looks expired or invalid. "
            "Log in to leetcode.com again, copy fresh cookie values into .env, "
            "click Reload credentials and try again."
        )

    username = user_status.get("username")
    if not username:
        raise ResponseShapeError(
            "LeetCode returned data in an unexpected format (verify_session). The site may have changed."
        )

    return str(username)


def _fetch_submissions_fallback(
    session: str,
    csrf: str,
    progress_cb: Callable[[str, int, int | None, str], None] | None = None,
) -> list[dict[str, Any]]:
    """Fallback submission retrieval using GraphQL queries when REST API fails."""
    # Step A: Collect solved and tried question slugs
    slugs: set[str] = set()

    for status_filter in ("AC", "TRIED"):
        skip = 0
        limit = 100
        while True:
            payload = {
                "query": QUERY_PROBLEMSET_QUESTIONS,
                "variables": {
                    "categorySlug": "",
                    "skip": skip,
                    "limit": limit,
                    "filters": {"status": status_filter},
                },
            }
            data = _request_with_retry(
                "POST",
                GRAPHQL_URL,
                session,
                csrf,
                json_data=payload,
                phase_name="fallback_question_list",
            )

            qlist = data.get("data", {}).get("problemsetQuestionList")
            if not isinstance(qlist, dict):
                break

            total = qlist.get("total", 0)
            questions = qlist.get("questions", [])
            for q in questions:
                if isinstance(q, dict) and q.get("titleSlug"):
                    slugs.add(q["titleSlug"])

            skip += limit
            if skip >= total or not questions:
                break

    # Step B: Page submissions for each question slug
    all_rows: list[dict[str, Any]] = []
    slug_list = sorted(slugs)

    for idx, slug in enumerate(slug_list, start=1):
        if progress_cb:
            progress_cb(
                "Downloading submissions",
                idx,
                len(slug_list),
                f"Fetching fallback submissions for problem {idx} of {len(slug_list)}...",
            )

        offset = 0
        last_key = ""
        while True:
            payload = {
                "query": QUERY_SUBMISSION_LIST,
                "variables": {
                    "offset": offset,
                    "limit": PAGE_SIZE,
                    "lastKey": last_key,
                    "questionSlug": slug,
                },
            }
            data = _request_with_retry(
                "POST",
                GRAPHQL_URL,
                session,
                csrf,
                json_data=payload,
                phase_name="fallback_submission_list",
            )

            sub_data = data.get("data", {}).get("submissionList")
            if not isinstance(sub_data, dict):
                break

            sub_items = sub_data.get("submissions", [])
            for item in sub_items:
                if not isinstance(item, dict):
                    continue
                try:
                    s_id = int(item["id"])
                    s_ts = int(item["timestamp"])
                except (KeyError, ValueError, TypeError):
                    continue

                status_display = str(item.get("statusDisplay", "")).strip()
                if status_display.lower() == "pending":
                    continue

                all_rows.append({
                    "id": s_id,
                    "slug": slug,
                    "status": status_display,
                    "ts": s_ts,
                })

            has_next = sub_data.get("hasNext", False)
            last_key = str(sub_data.get("lastKey", ""))
            offset += len(sub_items)

            if not has_next or not sub_items:
                break

    return all_rows


def fetch_submissions(
    known_ids: set[int] | None = None,
    progress_cb: Callable[[str, int, int | None, str], None] | None = None,
) -> dict[str, Any]:
    """Retrieve submissions from LeetCode, using REST endpoint with GraphQL fallback.

    Returns dict with keys: 'rows', 'method', 'hit_page_limit'.
    """
    session, csrf = get_credentials()

    # Attempt Primary Method (REST API)
    rows: list[dict[str, Any]] = []
    try:
        offset = 0
        last_key = ""
        page = 0
        hit_page_limit = False

        while True:
            params = {
                "offset": offset,
                "limit": PAGE_SIZE,
                "lastkey": last_key,
            }

            data = _request_with_retry(
                "GET",
                SUBMISSIONS_URL,
                session,
                csrf,
                params=params,
                phase_name="fetch_submissions_rest",
            )

            if (
                not isinstance(data, dict)
                or "submissions_dump" not in data
                or not isinstance(data["submissions_dump"], list)
            ):
                raise ResponseShapeError(
                    "LeetCode returned data in an unexpected format (submissions_dump). "
                    "The site may have changed."
                )

            items = data["submissions_dump"]
            page_found_known = False

            for item in items:
                if not isinstance(item, dict):
                    continue
                try:
                    s_id = int(item["id"])
                    s_ts = int(item["timestamp"])
                except (KeyError, ValueError, TypeError):
                    continue

                slug = item.get("title_slug")
                if not slug or not isinstance(slug, str):
                    continue

                status_display = str(item.get("status_display", "")).strip()
                if status_display.lower() == "pending":
                    continue

                rows.append({
                    "id": s_id,
                    "slug": slug,
                    "status": status_display,
                    "ts": s_ts,
                })

                if known_ids is not None and s_id in known_ids:
                    page_found_known = True

            if progress_cb:
                progress_cb(
                    "Downloading submissions",
                    len(rows),
                    None,
                    f"Downloaded {len(rows)} submissions...",
                )

            # In incremental mode, stop after first page containing already known ID
            if known_ids is not None and page_found_known:
                break

            has_next = data.get("has_next", False)
            if not has_next or len(items) == 0:
                break

            last_key = str(data.get("last_key", ""))
            offset += len(items)
            page += 1

            if page >= MAX_PAGES:
                hit_page_limit = True
                break

        return {
            "rows": rows,
            "method": "rest",
            "hit_page_limit": hit_page_limit,
        }

    except (ResponseShapeError, LeetCodeError) as err:
        # LeetCode stops serving /api/submissions/ after a few hundred pages (403 / 429).
        # If earlier pages worked, keep them and fetch the rest per problem instead.
        if rows and isinstance(err, (AuthError, BlockedError, RateLimitError)):
            fallback_rows = _fetch_submissions_fallback(session, csrf, progress_cb=progress_cb)
            merged = {r["id"]: r for r in rows}
            merged.update({r["id"]: r for r in fallback_rows})
            return {
                "rows": list(merged.values()),
                "method": "rest_then_graphql",
                "hit_page_limit": False,
            }

        # If the error is an auth, network, rate-limit or blocked error, propagate it
        if isinstance(err, (AuthError, BlockedError, RateLimitError, NetworkError)):
            raise

        # For response shape or 404-style errors, switch to fallback method
        fallback_rows = _fetch_submissions_fallback(session, csrf, progress_cb=progress_cb)
        return {
            "rows": fallback_rows,
            "method": "graphql_fallback",
            "hit_page_limit": False,
        }


def fetch_problem_details(slug: str) -> dict[str, Any] | None:
    """Fetch problem metadata for a given problem title slug.

    Returns dict with number, title, difficulty, tags, or None if metadata unavailable.
    """
    session, csrf = get_credentials()
    payload = {
        "query": QUERY_QUESTION_DATA,
        "variables": {"titleSlug": slug},
    }

    data = _request_with_retry(
        "POST",
        GRAPHQL_URL,
        session,
        csrf,
        json_data=payload,
        phase_name="fetch_problem_details",
    )

    if not isinstance(data, dict) or "data" not in data:
        return None

    return parse_question(data.get("data", {}).get("question"))


def parse_question(question: Any) -> dict[str, Any] | None:
    """Validate a GraphQL `question` object into {number, title, difficulty, tags}.

    Returns None when required fields are missing or malformed.
    """
    if not isinstance(question, dict):
        return None

    try:
        frontend_id = question.get("questionFrontendId")
        if not frontend_id:
            return None
        number = int(frontend_id)
        if number <= 0:
            return None
    except (ValueError, TypeError):
        return None

    title = question.get("title")
    if not title or not isinstance(title, str) or not title.strip():
        return None

    difficulty = question.get("difficulty")
    if difficulty not in ("Easy", "Medium", "Hard"):
        return None

    raw_tags = question.get("topicTags")
    tags = normalize_tags(raw_tags if isinstance(raw_tags, list) else None)

    return {
        "number": number,
        "title": " ".join(title.strip().split()),
        "difficulty": difficulty,
        "tags": tags,
    }
