"""email-sender — consent gate, attendee/notes clients, Gmail/Graph OAuth+send, /send end-to-end.

Same seam as notes-generation's tests: httpx is one shared module across every client file here,
so ALL mocking patches the one httpx.AsyncClient and dispatches by URL substring. No real network,
no real DB (SQLite in-memory + StaticPool).
"""
import json
import os

os.environ["EMAIL_DATABASE_URL"] = "sqlite:///:memory:"
os.environ["EMAIL_RETRY_BACKOFF_SECONDS"] = "0,0,0"  # tests never wait on real backoff

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app import gmail_client, graph_client, main, notify_client, smtp_client
from app.db import Base, engine
from app.main import app
from app.models import RecipientOutcome, SendLog

Base.metadata.create_all(bind=engine)

NATIVE = "abc-defg-hij"
USER_ID = 7


class _Resp:
    def __init__(self, status_code, body=None):
        self.status_code = status_code
        self._body = body if body is not None else {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body


def _mock_httpx(monkeypatch, *, by_url_substring=None, single=None, raise_exc=None):
    calls = []

    class _Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def _respond(self, method, url, **kwargs):
            calls.append({"method": method, "url": url, **kwargs})
            if raise_exc is not None:
                raise raise_exc
            if single is not None:
                return single
            for substr, resp in (by_url_substring or {}).items():
                if substr in url:
                    return resp
            raise AssertionError(f"no mock response configured for {method} {url}")

        async def get(self, url, **kwargs):
            return await self._respond("GET", url, **kwargs)

        async def post(self, url, **kwargs):
            return await self._respond("POST", url, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    return calls


# ── gmail_client / graph_client — OAuth structure ────────────────────────────────────────────────

def test_gmail_not_configured_when_no_credentials(monkeypatch):
    monkeypatch.setattr(gmail_client, "CLIENT_ID", "")
    monkeypatch.setattr(gmail_client, "CLIENT_SECRET", "")
    assert gmail_client.is_configured() is False
    with pytest.raises(gmail_client.GmailNotConfigured):
        gmail_client.oauth_start_url()


def test_gmail_start_url_carries_offline_consent_params(monkeypatch):
    monkeypatch.setattr(gmail_client, "CLIENT_ID", "cid")
    monkeypatch.setattr(gmail_client, "CLIENT_SECRET", "secret")
    url = gmail_client.oauth_start_url()
    assert "access_type=offline" in url and "prompt=consent" in url and "client_id=cid" in url


async def test_gmail_exchange_code_returns_refresh_token(monkeypatch):
    monkeypatch.setattr(gmail_client, "CLIENT_ID", "cid")
    monkeypatch.setattr(gmail_client, "CLIENT_SECRET", "secret")
    _mock_httpx(monkeypatch, single=_Resp(200, {"refresh_token": "rt-123", "access_token": "at-123"}))
    token = await gmail_client.exchange_code_for_refresh_token("code-abc")
    assert token == "rt-123"


async def test_gmail_send_email_uses_refreshed_access_token(monkeypatch):
    monkeypatch.setattr(gmail_client, "CLIENT_ID", "cid")
    monkeypatch.setattr(gmail_client, "CLIENT_SECRET", "secret")
    calls = _mock_httpx(monkeypatch, by_url_substring={
        "oauth2.googleapis.com/token": _Resp(200, {"access_token": "at-123"}),
        "gmail.googleapis.com": _Resp(200, {"id": "msg-1"}),
    })
    await gmail_client.send_email(refresh_token="rt-123", to=["a@example.com"], subject="Notes", body_markdown="hi")
    send_call = next(c for c in calls if "gmail.googleapis.com" in c["url"])
    assert send_call["headers"]["Authorization"] == "Bearer at-123"


async def test_graph_send_email_builds_expected_payload(monkeypatch):
    monkeypatch.setattr(graph_client, "CLIENT_ID", "cid")
    monkeypatch.setattr(graph_client, "CLIENT_SECRET", "secret")
    calls = _mock_httpx(monkeypatch, by_url_substring={
        "login.microsoftonline.com": _Resp(200, {"access_token": "at-999"}),
        "graph.microsoft.com": _Resp(202, {}),
    })
    await graph_client.send_email(refresh_token="rt-999", to=["b@example.com"], subject="Notes", body_markdown="hi")
    send_call = next(c for c in calls if "graph.microsoft.com" in c["url"])
    assert send_call["json"]["message"]["toRecipients"] == [{"emailAddress": {"address": "b@example.com"}}]


# ── /send end-to-end ──────────────────────────────────────────────────────────────────────────

ATTENDEES_TRANSCRIPT_BODY = {"data": {"attendees": [{"email": "alice@example.com", "name": "Alice"}]}}
NOTES_BODY = {
    "meeting_id": NATIVE, "platform": "google_meet",
    "summary": "Discussed the roadmap.", "decisions": ["Ship by Friday"],
    "action_items": [{"item": "Write the doc", "owner": "Alice"}],
    "model_used": "llama3.1", "generated_at": "2026-07-30T00:00:00Z",
}


def _mock_send_deps(monkeypatch, *, consent=200, notes_status=200, gmail_configured=True):
    monkeypatch.setattr(gmail_client, "CLIENT_ID", "cid" if gmail_configured else "")
    monkeypatch.setattr(gmail_client, "CLIENT_SECRET", "secret" if gmail_configured else "")
    return _mock_httpx(monkeypatch, by_url_substring={
        "/consent/": _Resp(consent, {"allowed": True} if consent == 200 else {"detail": {"status": "denied"}}),
        "/transcripts/": _Resp(200, ATTENDEES_TRANSCRIPT_BODY),
        "9104/notes/": _Resp(notes_status, NOTES_BODY),
        # Serves BOTH the callback's authorization_code exchange (needs refresh_token) and the
        # send path's refresh_token->access_token exchange (needs access_token) — same mocked URL.
        "oauth2.googleapis.com/token": _Resp(200, {"refresh_token": "rt-1", "access_token": "at-1"}),
        "gmail.googleapis.com": _Resp(200, {"id": "msg-1"}),
    })


def test_send_skipped_not_configured_when_no_oauth_app_credentials(monkeypatch):
    _mock_send_deps(monkeypatch, gmail_configured=False)
    client = TestClient(app)
    r = client.post(f"/send/{NATIVE}", json={"platform": "google_meet", "user_id": USER_ID})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "skipped_not_configured"


def test_send_skipped_not_configured_when_app_configured_but_no_refresh_token_yet(monkeypatch):
    # gmail_configured=True (CLIENT_ID/SECRET set) but no OAuthCredential row exists in the DB.
    _mock_send_deps(monkeypatch, gmail_configured=True)
    client = TestClient(app)
    r = client.post(f"/send/{NATIVE}-no-token", json={"platform": "google_meet", "user_id": USER_ID})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "skipped_not_configured"
    assert "refresh token" in body["error"]


def test_send_403_when_consent_denied(monkeypatch):
    _mock_send_deps(monkeypatch, consent=403)
    client = TestClient(app)
    r = client.post(f"/send/{NATIVE}-denied", json={"platform": "google_meet", "user_id": USER_ID})
    assert r.status_code == 403


def test_send_skipped_no_attendees(monkeypatch):
    monkeypatch.setattr(gmail_client, "CLIENT_ID", "cid")
    monkeypatch.setattr(gmail_client, "CLIENT_SECRET", "secret")
    _mock_httpx(monkeypatch, by_url_substring={
        "/consent/": _Resp(200, {"allowed": True}),
        "/transcripts/": _Resp(200, {"data": {}}),  # no attendees key at all
    })
    client = TestClient(app)
    r = client.post(f"/send/{NATIVE}-no-attendees", json={"platform": "google_meet", "user_id": USER_ID})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "skipped_no_attendees"


def test_send_actually_sends_once_oauth_token_is_on_file(monkeypatch):
    calls = _mock_send_deps(monkeypatch, gmail_configured=True)
    client = TestClient(app)

    # Simulate a completed OAuth consent: the callback stores the refresh token.
    r0 = client.get("/oauth/gmail/callback?code=fake-code")
    assert r0.status_code == 200, r0.text
    assert r0.json() == {"configured": True, "provider": "gmail"}

    status = client.get("/oauth/status").json()
    assert status["gmail_configured"] is True

    r = client.post(f"/send/{NATIVE}-real-send", json={"platform": "google_meet", "user_id": USER_ID})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "sent"
    assert body["recipients"] == ["alice@example.com"]
    assert body["provider"] == "gmail"

    log = client.get(f"/sends/{NATIVE}-real-send").json()
    assert len(log) == 1 and log[0]["status"] == "sent"


def test_send_logs_failed_when_provider_send_raises(monkeypatch):
    monkeypatch.setattr(gmail_client, "CLIENT_ID", "cid")
    monkeypatch.setattr(gmail_client, "CLIENT_SECRET", "secret")
    _mock_httpx(monkeypatch, by_url_substring={
        "/consent/": _Resp(200, {"allowed": True}),
        "/transcripts/": _Resp(200, ATTENDEES_TRANSCRIPT_BODY),
        "9104/notes/": _Resp(200, NOTES_BODY),
        "oauth2.googleapis.com/token": _Resp(200, {"refresh_token": "rt-1", "access_token": "at-1"}),
        "gmail.googleapis.com": _Resp(500, {"error": "boom"}),
    })
    client = TestClient(app)
    client.get("/oauth/gmail/callback?code=fake-code")
    r = client.post(f"/send/{NATIVE}-failing-send", json={"platform": "google_meet", "user_id": USER_ID})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "failed"
    assert "500" in body["error"]


# ── graph_client.send_to_each — per-recipient isolation ──────────────────────────────────────────

async def test_send_to_each_isolates_syntactically_bad_recipient(monkeypatch):
    monkeypatch.setattr(graph_client, "CLIENT_ID", "cid")
    monkeypatch.setattr(graph_client, "CLIENT_SECRET", "secret")

    async def fake_refresh(refresh_token):
        return "at-1"

    sent_to = []

    async def fake_send_one(access_token, to, subject, html_body):
        sent_to.append(to)

    monkeypatch.setattr(graph_client, "_refresh_access_token", fake_refresh)
    monkeypatch.setattr(graph_client, "_send_one", fake_send_one)

    results = await graph_client.send_to_each(
        refresh_token="rt-1", recipients=["good@example.com", "not-an-email"],
        subject="s", html_body="<p>b</p>",
    )
    assert results["good@example.com"].ok is True
    assert results["not-an-email"].ok is False
    assert isinstance(results["not-an-email"].error, graph_client.GraphBadRecipientError)
    # The bad address never reached a Graph call at all — only the good one did.
    assert sent_to == ["good@example.com"]


async def test_send_to_each_short_circuits_remaining_recipients_on_auth_error(monkeypatch):
    monkeypatch.setattr(graph_client, "CLIENT_ID", "cid")
    monkeypatch.setattr(graph_client, "CLIENT_SECRET", "secret")

    async def fake_refresh(refresh_token):
        return "at-1"

    calls = []

    async def fake_send_one(access_token, to, subject, html_body):
        calls.append(to)
        raise graph_client.GraphAuthError("401 token revoked")

    monkeypatch.setattr(graph_client, "_refresh_access_token", fake_refresh)
    monkeypatch.setattr(graph_client, "_send_one", fake_send_one)

    results = await graph_client.send_to_each(
        refresh_token="rt-1", recipients=["a@example.com", "b@example.com", "c@example.com"],
        subject="s", html_body="<p>b</p>",
    )
    assert all(not r.ok and isinstance(r.error, graph_client.GraphAuthError) for r in results.values())
    # Only the FIRST recipient actually triggered a Graph call — b/c were short-circuited.
    assert calls == ["a@example.com"]


# ── main._send_with_retry_classification — retry/backoff policy ─────────────────────────────────

async def test_retry_classification_retries_transient_then_succeeds(monkeypatch):
    async def _noop_sleep(*_a, **_k):
        return

    monkeypatch.setattr(asyncio, "sleep", _noop_sleep)
    call_count = {"n": 0}

    async def fake_send_to_each(*, recipients, subject, html_body):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return {r: smtp_client.RecipientSendResult(r, ok=False, error=smtp_client.SmtpTransientError("503")) for r in recipients}
        return {r: smtp_client.RecipientSendResult(r, ok=True) for r in recipients}

    monkeypatch.setattr(smtp_client, "send_to_each", fake_send_to_each)
    outcomes = await main._send_with_retry_classification(["a@example.com"], "subj", "<p>b</p>")
    assert outcomes["a@example.com"]["status"] == "sent"
    assert outcomes["a@example.com"]["attempts"] == 2
    assert call_count["n"] == 2


async def test_retry_classification_gives_up_after_max_retries(monkeypatch):
    async def fake_send_to_each(*, recipients, subject, html_body):
        return {r: smtp_client.RecipientSendResult(r, ok=False, error=smtp_client.SmtpTransientError("503")) for r in recipients}

    monkeypatch.setattr(smtp_client, "send_to_each", fake_send_to_each)
    outcomes = await main._send_with_retry_classification(["a@example.com"], "subj", "<p>b</p>")
    assert outcomes["a@example.com"]["status"] == "failed_transient"
    assert outcomes["a@example.com"]["attempts"] == main.MAX_TRANSIENT_RETRIES + 1


async def test_retry_classification_never_retries_bad_recipient_or_auth(monkeypatch):
    async def fake_send_to_each(*, recipients, subject, html_body):
        return {
            "bad@x": smtp_client.RecipientSendResult("bad@x", ok=False, error=smtp_client.SmtpBadRecipientError("bad")),
            "locked@x": smtp_client.RecipientSendResult("locked@x", ok=False, error=smtp_client.SmtpAuthError("auth")),
        }

    call_count = {"n": 0}

    async def counting(*, recipients, subject, html_body):
        call_count["n"] += 1
        return await fake_send_to_each(recipients=recipients, subject=subject, html_body=html_body)

    monkeypatch.setattr(smtp_client, "send_to_each", counting)
    outcomes = await main._send_with_retry_classification(["bad@x", "locked@x"], "subj", "<p>b</p>")
    assert outcomes["bad@x"]["status"] == "failed_bad_recipient"
    assert outcomes["bad@x"]["attempts"] == 1
    assert outcomes["locked@x"]["status"] == "failed_auth"
    assert outcomes["locked@x"]["attempts"] == 1
    assert call_count["n"] == 1  # one round only — neither outcome is retry-eligible


# ── /send (graph/teams) end-to-end — consent logging, subject, partial failure, notify, status ──

TEAMS_TRANSCRIPT_BODY = {
    "start_time": "2026-08-10T15:00:00Z",
    "data": {
        "title": "Roadmap sync",
        "attendees": [{"email": "alice@example.com", "name": "Alice"}, {"email": "bob@example.com", "name": "Bob"}],
    },
}
GRAPH_NOTES_BODY = {
    "meeting_id": NATIVE, "platform": "teams",
    "summary": "Discussed the roadmap.", "decisions": ["Ship by Friday"],
    "action_items": [{"item": "Write the doc", "owner": "Alice"}],
    "model_used": "llama3.1", "generated_at": "2026-07-30T00:00:00Z",
}


def _mock_graph_send_deps(monkeypatch, *, consent=200, transcript=None, notes_status=200, graph_configured=True):
    monkeypatch.setattr(graph_client, "CLIENT_ID", "cid" if graph_configured else "")
    monkeypatch.setattr(graph_client, "CLIENT_SECRET", "secret" if graph_configured else "")
    return _mock_httpx(monkeypatch, by_url_substring={
        "/consent/": _Resp(consent, {"allowed": True} if consent == 200 else {"detail": {"status": "denied"}}),
        "/transcripts/": _Resp(200, transcript if transcript is not None else TEAMS_TRANSCRIPT_BODY),
        "9104/notes/": _Resp(notes_status, GRAPH_NOTES_BODY),
        "login.microsoftonline.com": _Resp(200, {"refresh_token": "rt-graph-1", "access_token": "at-graph-1"}),
    })


def _complete_graph_oauth(client):
    r = client.get("/oauth/graph/callback?code=fake-code")
    assert r.status_code == 200, r.text


def test_graph_send_success_builds_subject_from_title_and_date_and_sends_to_all(monkeypatch):
    _mock_graph_send_deps(monkeypatch)
    sent_calls = []

    async def fake_send_one(access_token, to, subject, html_body):
        sent_calls.append((to, subject))

    monkeypatch.setattr(graph_client, "_send_one", fake_send_one)

    client = TestClient(app)
    _complete_graph_oauth(client)
    meeting_id = f"{NATIVE}-graph-ok"
    r = client.post(f"/send/{meeting_id}", json={"platform": "teams", "user_id": USER_ID})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "sent"
    assert body["provider"] == "graph"
    assert sorted(body["recipients"]) == ["alice@example.com", "bob@example.com"]
    assert "Roadmap sync" in body["subject"] and "Aug 10, 2026" in body["subject"]
    assert {c[0] for c in sent_calls} == {"alice@example.com", "bob@example.com"}
    assert all(c[1] == body["subject"] for c in sent_calls)  # same subject for every recipient

    status = client.get(f"/status/{meeting_id}").json()
    assert status["overall_status"] == "sent"
    assert status["sent_count"] == 2 and status["total_recipients"] == 2
    assert status["can_retry"] is False


def test_graph_send_consent_denied_logs_skip_and_returns_403(monkeypatch):
    _mock_graph_send_deps(monkeypatch, consent=403)
    client = TestClient(app)
    _complete_graph_oauth(client)
    meeting_id = f"{NATIVE}-graph-denied"
    r = client.post(f"/send/{meeting_id}", json={"platform": "teams", "user_id": USER_ID})
    assert r.status_code == 403

    status = client.get(f"/status/{meeting_id}").json()
    assert status["overall_status"] == "skipped_consent_denied"
    assert status["total_recipients"] == 0


def test_graph_send_partial_failure_isolates_bad_recipient_and_notifies_admin(monkeypatch):
    _mock_graph_send_deps(monkeypatch, transcript={
        "start_time": "2026-08-10T15:00:00Z",
        "data": {"title": "Standup", "attendees": [
            {"email": "alice@example.com", "name": "Alice"}, {"email": "not-an-email", "name": "Bad"},
        ]},
    })

    async def fake_send_one(access_token, to, subject, html_body):
        return  # every syntactically-valid recipient "succeeds"

    monkeypatch.setattr(graph_client, "_send_one", fake_send_one)

    notified = {}

    async def fake_notify(*, meeting_id, subject, failed, graph_refresh_token):
        notified["meeting_id"] = meeting_id
        notified["failed"] = failed

    monkeypatch.setattr(notify_client, "notify_failure", fake_notify)

    client = TestClient(app)
    _complete_graph_oauth(client)
    meeting_id = f"{NATIVE}-graph-partial"
    r = client.post(f"/send/{meeting_id}", json={"platform": "teams", "user_id": USER_ID})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "partially_sent"

    status = client.get(f"/status/{meeting_id}").json()
    assert status["overall_status"] == "partially_sent"
    assert status["sent_count"] == 1 and status["total_recipients"] == 2
    bad = next(x for x in status["recipients"] if x["email"] == "not-an-email")
    assert bad["status"] == "failed_bad_recipient"
    good = next(x for x in status["recipients"] if x["email"] == "alice@example.com")
    assert good["status"] == "sent"
    assert status["can_retry"] is True

    assert notified["meeting_id"] == meeting_id
    assert [f["email"] for f in notified["failed"]] == ["not-an-email"]


def test_graph_send_notify_falls_back_to_log_when_notify_itself_fails(monkeypatch, caplog):
    """The documented circular-dependency case: if the failure IS an auth error, the admin
    notification (which also goes out via Graph) can't send either — it must fall back to a log
    line instead of raising."""
    monkeypatch.setattr(graph_client, "CLIENT_ID", "cid")
    monkeypatch.setattr(graph_client, "CLIENT_SECRET", "secret")
    os.environ["ADMIN_NOTIFY_EMAIL"] = "owner@example.com"
    monkeypatch.setattr(notify_client, "ADMIN_NOTIFY_EMAIL", "owner@example.com")

    async def always_auth_error(refresh_token):
        raise graph_client.GraphAuthError("refresh token revoked")

    monkeypatch.setattr(graph_client, "_refresh_access_token", always_auth_error)

    with caplog.at_level("CRITICAL"):
        asyncio.run(notify_client.notify_failure(
            meeting_id="m-1", subject="s", failed=[{"email": "a@x.com", "status": "failed_auth", "error": "boom"}],
            graph_refresh_token="rt-dead",
        ))
    assert any("falling back to this log line" in r.message for r in caplog.records)


def test_retry_endpoint_only_retries_not_yet_sent_recipients(monkeypatch):
    _mock_graph_send_deps(monkeypatch, transcript={
        "start_time": "2026-08-10T15:00:00Z",
        "data": {"title": "Retry test", "attendees": [
            {"email": "alice@example.com"}, {"email": "bob@example.com"},
        ]},
    })

    attempted = []

    async def fake_send_one(access_token, to, subject, html_body):
        attempted.append(to)
        if to == "bob@example.com" and attempted.count("bob@example.com") == 1:
            raise graph_client.GraphTransientError("503 first try")
        return

    monkeypatch.setattr(graph_client, "_send_one", fake_send_one)
    async def _noop_sleep(*_a, **_k):
        return

    monkeypatch.setattr(asyncio, "sleep", _noop_sleep)

    client = TestClient(app)
    _complete_graph_oauth(client)
    meeting_id = f"{NATIVE}-graph-retry"
    r = client.post(f"/send/{meeting_id}", json={"platform": "teams", "user_id": USER_ID})
    body = r.json()
    assert body["status"] == "sent"  # bob succeeded on the automatic in-request retry

    # Force a real failed_transient state to retry against: monkeypatch bob to fail every time now.
    async def always_fail_bob(access_token, to, subject, html_body):
        attempted.append(to)
        if to == "bob@example.com":
            raise graph_client.GraphTransientError("503 still down")
        return

    monkeypatch.setattr(graph_client, "_send_one", always_fail_bob)
    meeting_id2 = f"{NATIVE}-graph-retry-2"
    r2 = client.post(f"/send/{meeting_id2}", json={"platform": "teams", "user_id": USER_ID})
    assert r2.json()["status"] == "partially_sent"

    attempted.clear()

    async def bob_recovers(access_token, to, subject, html_body):
        attempted.append(to)
        return

    monkeypatch.setattr(graph_client, "_send_one", bob_recovers)
    r3 = client.post(f"/send/{meeting_id2}/retry", json={})
    assert r3.status_code == 200, r3.text
    assert r3.json()["status"] == "sent"
    # Only bob was retried — alice, already "sent", was not re-sent to.
    assert attempted == ["bob@example.com"]

    status = client.get(f"/status/{meeting_id2}").json()
    assert status["overall_status"] == "sent"
    assert status["sent_count"] == 2


def test_status_not_sent_when_no_attempt_yet():
    client = TestClient(app)
    status = client.get(f"/status/{NATIVE}-never-attempted").json()
    assert status == {
        "meeting_id": f"{NATIVE}-never-attempted", "overall_status": "not_sent",
        "total_recipients": 0, "sent_count": 0, "subject": None, "last_attempt_at": None,
        "recipients": [], "can_retry": False,
    }
