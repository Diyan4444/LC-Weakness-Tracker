"""Tests for the browser-export fallback and for HTML 403/503 classification."""

import json
from pathlib import Path
import sys

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db
import leetcode_client
import sync_service
from browser_import import EXPORT_FORMAT, ExportFileError, export_script, parse_export


def _question(num, title, diff, tags):
    return {"questionFrontendId": str(num), "title": title, "titleSlug": title.lower().replace(" ", "-"),
            "difficulty": diff, "topicTags": [{"name": t, "slug": t} for t in tags]}


def _export(subs, problems):
    return json.dumps({"format": EXPORT_FORMAT, "exported_at": "x", "submissions": subs,
                       "problems": problems}).encode()


GOOD = _export(
    [
        {"id": 3, "slug": "two-sum", "status": "Accepted", "ts": 1700000300},
        {"id": 2, "slug": "two-sum", "status": "Wrong Answer", "ts": 1700000200},
        {"id": 1, "slug": "coin-change", "status": "Time Limit Exceeded", "ts": 1700000100},
        {"id": "bad", "slug": "x", "status": "Accepted", "ts": 1},
        {"id": 9, "slug": "x", "status": "Pending", "ts": 5},
    ],
    {
        "two-sum": _question(1, "Two Sum", "Easy", ["Array", "Hash Table"]),
        "coin-change": _question(322, "Coin Change", "Medium", ["Dynamic Programming"]),
        "broken": {"title": "no id"},
    },
)


def test_script_is_shipped_and_only_targets_leetcode():
    script = export_script()
    assert "lc-weakness-tracker/v1" in script
    assert "http://" not in script
    assert "https://" not in script.replace("https://leetcode.com", "")


def test_parse_valid_export():
    parsed = parse_export(GOOD)
    assert {r["id"] for r in parsed["rows"]} == {1, 2, 3}
    assert parsed["skipped"] == 1
    assert set(parsed["details"]) == {"two-sum", "coin-change"}
    assert parsed["details"]["coin-change"]["tags"] == ["dynamic programming"]


@pytest.mark.parametrize("raw", [b"not json", b"[]", json.dumps({"format": "other"}).encode(),
                                 json.dumps({"format": EXPORT_FORMAT}).encode()])
def test_parse_rejects_wrong_files(raw):
    with pytest.raises(ExportFileError):
        parse_export(raw)


def test_import_builds_attempts_and_insights(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    report = sync_service.import_browser_export(parse_export(GOOD))
    assert report["new_submissions"] == 3
    assert report["attempts_inserted"] == 2
    assert report["skipped_no_metadata"] == []
    assert db.get_sync_state("last_full_sync_at") is not None
    # Importing the same file again changes nothing
    again = sync_service.import_browser_export(parse_export(GOOD))
    assert again["new_submissions"] == 0 and again["attempts_inserted"] == 0


class _Resp:
    def __init__(self, status, text, headers=None):
        self.status_code = status
        self.text = text
        self.headers = headers or {}

    def json(self):
        return json.loads(self.text)


@pytest.fixture
def creds(monkeypatch):
    monkeypatch.setenv("LEETCODE_SESSION", "sess")
    monkeypatch.setenv("LEETCODE_CSRF_TOKEN", "csrf")
    monkeypatch.setattr("time.sleep", lambda s: None)


def _call_with(monkeypatch, resp):
    monkeypatch.setattr(requests.Session, "request", lambda *a, **k: resp)
    return leetcode_client.verify_session()


def test_csrf_failure_is_auth_error_not_blocked(monkeypatch, creds):
    resp = _Resp(403, "<!DOCTYPE html><html><h1>Forbidden (403)</h1><p>CSRF verification failed.</p></html>")
    with pytest.raises(leetcode_client.AuthError, match="CSRF"):
        _call_with(monkeypatch, resp)


def test_cloudflare_challenge_header_is_blocked(monkeypatch, creds):
    resp = _Resp(403, "<html><body>please wait</body></html>", {"cf-mitigated": "challenge"})
    with pytest.raises(leetcode_client.BlockedError, match="Import from your browser"):
        _call_with(monkeypatch, resp)


def test_plain_html_403_is_auth_error(monkeypatch, creds):
    with pytest.raises(leetcode_client.AuthError):
        _call_with(monkeypatch, _Resp(403, "<html><body>Forbidden</body></html>"))


def test_html_503_is_blocked(monkeypatch, creds):
    with pytest.raises(leetcode_client.BlockedError):
        _call_with(monkeypatch, _Resp(503, "<html><body>Service unavailable</body></html>"))


def test_partial_export_is_imported_and_flagged(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    raw = json.loads(GOOD)
    raw.update(complete=False, notes=["stopped: HTTP 403 for two-sum"])
    parsed = parse_export(json.dumps(raw).encode())
    assert parsed["complete"] is False
    report = sync_service.import_browser_export(parsed)
    assert report["new_submissions"] == 3
    assert "partial" in report["stopped_early"] and "HTTP 403" in report["stopped_early"]
    assert db.get_sync_state("last_full_sync_at") is None


def test_import_reports_increasing_progress_to_100(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    seen = []
    sync_service.import_browser_export(parse_export(GOOD), progress_cb=lambda ph, d, t, m: seen.append(100 * d // t))
    assert seen == sorted(seen)
    assert seen[0] <= 5 and seen[-1] >= 95
