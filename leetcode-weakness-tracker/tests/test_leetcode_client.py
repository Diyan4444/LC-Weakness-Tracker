import json
"""Unit tests for leetcode_client.py using mocked responses (no real network calls)."""

from pathlib import Path
import sys
from typing import Any
import pytest
import requests

# Ensure module can be imported when running pytest directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import leetcode_client
from leetcode_client import (
    AuthError,
    BlockedError,
    CredentialsMissingError,
    GRAPHQL_URL,
    LeetCodeError,
    NetworkError,
    RateLimitError,
    ResponseShapeError,
    SUBMISSIONS_URL,
    credentials_status,
    fetch_problem_details,
    fetch_submissions,
    get_credentials,
    verify_session,
)


class FakeResponse:
    """Mock requests.Response for testing."""

    def __init__(
        self,
        status_code: int = 200,
        json_data: Any = None,
        text: str = "",
        headers: dict | None = None,
    ):
        self.status_code = status_code
        self._json_data = json_data
        self.text = text if text else ("" if json_data is None else "mock_json")
        self.headers = headers or {}

    def json(self):
        if self._json_data is not None:
            return self._json_data
        raise ValueError("Invalid JSON")


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    """Disable time.sleep so retry tests run immediately."""
    monkeypatch.setattr("time.sleep", lambda s: None)


def test_credentials_missing_or_empty(monkeypatch):
    # Item 1: Missing or empty credentials raises CredentialsMissingError naming only missing vars
    monkeypatch.setenv("LEETCODE_SESSION", "")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "")
    with pytest.raises(CredentialsMissingError) as exc_info:
        get_credentials()
    msg = str(exc_info.value)
    assert "LEETCODE_SESSION" in msg
    assert "LEETCODE_CSRF_TOKEN" in msg


def test_credentials_cleaning_quotes_and_whitespace(monkeypatch):
    # Item 2: Values wrapped in quotes or whitespace are cleaned
    monkeypatch.setenv("LEETCODE_SESSION", '  "session_token_123"\n')
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", " 'csrf_token_456' ")
    sess, csrf = get_credentials()
    assert sess == "session_token_123"
    assert csrf == "csrf_token_456"


def test_credentials_status(monkeypatch):
    monkeypatch.setenv("LEETCODE_SESSION", "my_session")
    monkeypatch.delenv("LEETCODE_CSRF_TOKEN", raising=False)
    status = credentials_status()
    assert status["LEETCODE_SESSION"] == "set"
    assert status["LEETCODE_CSRF_TOKEN"] == "missing"


def test_secrets_never_appear_in_exception_messages(monkeypatch):
    # Item 3: Secrets never appear in error messages
    secret_session = "SUPER_SECRET_SESSION_999"
    secret_csrf = "SUPER_SECRET_CSRF_888"
    monkeypatch.setenv("LEETCODE_SESSION", secret_session)
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", secret_csrf)

    # 1. GraphQL error containing the secret
    def mock_graphql_error(*args, **kwargs):
        return FakeResponse(
            200,
            json_data={
                "errors": [{"message": f"Bad token: {secret_session} and {secret_csrf}"}]
            },
        )

    monkeypatch.setattr(requests.Session, "request", mock_graphql_error)

    with pytest.raises(LeetCodeError) as exc:
        verify_session()
    err_str = str(exc.value)
    assert secret_session not in err_str
    assert secret_csrf not in err_str
    assert "[REDACTED]" in err_str


def test_cookies_only_sent_to_hardcoded_urls(monkeypatch):
    # Item 4: Cookies only sent to hardcoded LeetCode URLs
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")

    with pytest.raises(ValueError) as exc:
        leetcode_client._request_with_retry(
            "GET", "https://attacker.com/api", "sess", "csrf"
        )
    assert "Unauthorized URL target" in str(exc.value)


def test_verify_session_success_and_auth_error(monkeypatch):
    monkeypatch.setenv("LEETCODE_SESSION", "valid_sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "valid_csrf")

    # Success case
    def mock_success(*args, **kwargs):
        return FakeResponse(
            200,
            json_data={
                "data": {"userStatus": {"isSignedIn": True, "username": "student_dev"}}
            },
        )

    monkeypatch.setattr(requests.Session, "request", mock_success)
    assert verify_session() == "student_dev"

    # Signed in False -> AuthError (Item 5)
    def mock_not_signed_in(*args, **kwargs):
        return FakeResponse(
            200,
            json_data={
                "data": {"userStatus": {"isSignedIn": False, "username": ""}}
            },
        )

    monkeypatch.setattr(requests.Session, "request", mock_not_signed_in)
    with pytest.raises(AuthError):
        verify_session()

    # 302 Redirect -> AuthError
    def mock_redirect(*args, **kwargs):
        return FakeResponse(302)

    monkeypatch.setattr(requests.Session, "request", mock_redirect)
    with pytest.raises(AuthError):
        verify_session()


def test_cloudflare_blocked_error(monkeypatch):
    # Item 7: Cloudflare HTML 403 -> BlockedError (not AuthError)
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")

    def mock_cf(*args, **kwargs):
        return FakeResponse(
            403,
            text="<html><head><title>Just a moment...</title></head><body>Cloudflare DDOS protection</body></html>",
        )

    monkeypatch.setattr(requests.Session, "request", mock_cf)
    with pytest.raises(BlockedError):
        verify_session()


def test_rate_limit_retry_and_failure(monkeypatch):
    # Item 6: HTTP 429 retry then succeed; persistent 429 -> RateLimitError
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")

    calls = [0]

    def mock_retry_then_success(*args, **kwargs):
        calls[0] += 1
        if calls[0] < 3:
            return FakeResponse(429, headers={"Retry-After": "1"})
        return FakeResponse(
            200,
            json_data={
                "data": {"userStatus": {"isSignedIn": True, "username": "retry_user"}}
            },
        )

    monkeypatch.setattr(requests.Session, "request", mock_retry_then_success)
    assert verify_session() == "retry_user"
    assert calls[0] == 3

    # Persistent 429 -> RateLimitError
    def mock_persistent_429(*args, **kwargs):
        return FakeResponse(429)

    monkeypatch.setattr(requests.Session, "request", mock_persistent_429)
    with pytest.raises(RateLimitError):
        verify_session()


def test_network_connection_error_and_timeout(monkeypatch):
    # Item 8: Connection error / timeout after retries -> NetworkError
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")

    def mock_net_fail(*args, **kwargs):
        raise requests.ConnectionError("Network unreachable")

    monkeypatch.setattr(requests.Session, "request", mock_net_fail)
    with pytest.raises(NetworkError):
        verify_session()


def test_response_shape_error_on_invalid_json_or_types(monkeypatch):
    # Item 9: Non-JSON or wrong types -> ResponseShapeError
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")

    def mock_bad_json(*args, **kwargs):
        return FakeResponse(200, text="Not a JSON text")

    monkeypatch.setattr(requests.Session, "request", mock_bad_json)
    with pytest.raises(ResponseShapeError):
        verify_session()


def test_fetch_submissions_rest_pagination_and_incremental_stop(monkeypatch):
    # Items 14, 15: string numbers, skipping pending, incremental stop
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")

    def mock_pages(self, method, url, **kwargs):
        params = kwargs.get("params", {})
        offset = params.get("offset", 0)

        if offset == 0:
            return FakeResponse(
                200,
                json_data={
                    "has_next": True,
                    "last_key": "page1_key",
                    "submissions_dump": [
                        {"id": "100", "title_slug": "two-sum", "status_display": "Accepted", "timestamp": "1700000000"},
                        {"id": 101, "title_slug": "two-sum", "status_display": "Pending", "timestamp": 1700000050},
                        {"id": 102, "title_slug": "3sum", "status_display": "Wrong Answer", "timestamp": 1700000100},
                    ],
                },
            )
        else:
            return FakeResponse(
                200,
                json_data={
                    "has_next": False,
                    "last_key": "",
                    "submissions_dump": [
                        {"id": 103, "title_slug": "3sum", "status_display": "Accepted", "timestamp": 1700000200},
                    ],
                },
            )

    monkeypatch.setattr(requests.Session, "request", mock_pages)

    # Full mode: downloads all non-pending
    result = fetch_submissions(known_ids=None)
    assert result["method"] == "rest"
    assert result["hit_page_limit"] is False
    assert len(result["rows"]) == 3  # ID 101 was Pending and skipped
    assert [r["id"] for r in result["rows"]] == [100, 102, 103]

    # Incremental mode: known_ids has 100 -> stops after first page!
    result_inc = fetch_submissions(known_ids={100})
    assert result_inc["method"] == "rest"
    assert len(result_inc["rows"]) == 2  # stopped after page 0 (IDs 100, 102)


def test_fetch_submissions_switches_to_fallback_on_shape_error(monkeypatch):
    # Item 10: Primary REST method shape failure -> fallback used; auth failure does NOT trigger fallback
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")

    def mock_requests(self, method, url, **kwargs):
        if url == SUBMISSIONS_URL:
            # REST returns bad shape
            return FakeResponse(200, json_data={"unexpected": 123})
        elif url == GRAPHQL_URL:
            json_data = kwargs.get("json", {})
            query = json_data.get("query", "")
            if "problemsetQuestionList" in query:
                return FakeResponse(
                    200,
                    json_data={
                        "data": {
                            "problemsetQuestionList": {
                                "total": 1,
                                "questions": [{"titleSlug": "two-sum"}],
                            }
                        }
                    },
                )
            elif "submissionList" in query:
                return FakeResponse(
                    200,
                    json_data={
                        "data": {
                            "submissionList": {
                                "hasNext": False,
                                "submissions": [
                                    {"id": 55, "statusDisplay": "Accepted", "timestamp": 1700000000}
                                ],
                            }
                        }
                    },
                )
        return FakeResponse(404)

    monkeypatch.setattr(requests.Session, "request", mock_requests)

    res = fetch_submissions()
    assert res["method"] == "graphql_fallback"
    assert len(res["rows"]) == 1
    assert res["rows"][0]["id"] == 55
    assert res["rows"][0]["slug"] == "two-sum"


def test_fetch_submissions_auth_error_does_not_trigger_fallback(monkeypatch):
    # Auth errors should NOT fall back, but raise AuthError immediately
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")

    def mock_auth_fail(self, method, url, **kwargs):
        return FakeResponse(401)

    monkeypatch.setattr(requests.Session, "request", mock_auth_fail)

    with pytest.raises(AuthError):
        fetch_submissions()


def test_fetch_problem_details_success_and_null(monkeypatch):
    # Item 25: Problem metadata unavailable -> returns None
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")

    def mock_details(self, method, url, **kwargs):
        slug = kwargs.get("json", {}).get("variables", {}).get("titleSlug")
        if slug == "valid-slug":
            return FakeResponse(
                200,
                json_data={
                    "data": {
                        "question": {
                            "questionFrontendId": "1",
                            "title": "Two Sum",
                            "difficulty": "Easy",
                            "topicTags": [{"name": "Array"}, {"name": "Hash Table"}],
                        }
                    }
                },
            )
        else:
            return FakeResponse(200, json_data={"data": {"question": None}})

    monkeypatch.setattr(requests.Session, "request", mock_details)

    p_valid = fetch_problem_details("valid-slug")
    assert p_valid is not None
    assert p_valid["number"] == 1
    assert p_valid["title"] == "Two Sum"
    assert p_valid["difficulty"] == "Easy"
    assert p_valid["tags"] == ["array", "hash table"]

    p_null = fetch_problem_details("missing-slug")
    assert p_null is None


def test_rest_page_limit_switches_to_fallback_and_keeps_rows(monkeypatch):
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")
    monkeypatch.setattr("time.sleep", lambda s: None)

    class R:
        def __init__(self, status, body):
            self.status_code, self._body, self.headers = status, body, {}
            self.text = json.dumps(body) if not isinstance(body, str) else body
        def json(self):
            return self._body

    def fake(self, method, url, **kw):
        if url == leetcode_client.SUBMISSIONS_URL:
            if kw["params"]["offset"] == 0:
                return R(200, {"submissions_dump": [{"id": 5, "timestamp": 50, "title_slug": "a",
                                                     "status_display": "Accepted"}],
                               "has_next": True, "last_key": ""})
            return R(403, '{"detail": "forbidden"}')
        return R(200, {"data": {}})

    monkeypatch.setattr(requests.Session, "request", fake)
    monkeypatch.setattr(leetcode_client, "_fetch_submissions_fallback",
                        lambda s, c, progress_cb=None: [{"id": 1, "slug": "b", "status": "Wrong Answer", "ts": 10}])
    res = leetcode_client.fetch_submissions()
    assert res["method"] == "rest_then_graphql"
    assert sorted(r["id"] for r in res["rows"]) == [1, 5]
