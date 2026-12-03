"""The public privacy and data-deletion pages Facebook Login asks for (gateway/routers/legal_router.py)."""

from fastapi.testclient import TestClient

from gateway.main import app
from shared.config import settings


def test_privacy_and_deletion_pages_are_public_html(monkeypatch):
    monkeypatch.setattr(settings, "support_email", "")
    with TestClient(app) as c:
        p = c.get("/privacy")
        d = c.get("/data-deletion")
    assert p.status_code == 200 and "text/html" in p.headers["content-type"]
    assert "Privacy policy" in p.text and "Supabase" in p.text and "never sell" in p.text
    assert d.status_code == 200 and "Delete account" in d.text and "DELETE" in d.text
    assert "mailto:" not in p.text  # no contact line until SUPPORT_EMAIL is set


def test_the_contact_email_is_shown_when_set(monkeypatch):
    monkeypatch.setattr(settings, "support_email", "help@example.com")
    with TestClient(app) as c:
        assert "mailto:help@example.com" in c.get("/data-deletion").text


def test_a_too_large_upload_still_carries_cors_headers():
    """The browser must see the 413 and its message, not a bare network error (1 Dec 2026)."""
    big = b'{"x":"' + b"A" * 25_100_000 + b'"}'
    with TestClient(app) as c:
        res = c.post("/api/v1/tryon", content=big, headers={"Origin": "http://localhost:5000",
                                                              "Content-Type": "application/json"})
    assert res.status_code == 413
    assert res.headers.get("access-control-allow-origin") in ("*", "http://localhost:5000")
    assert res.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
