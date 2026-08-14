import os
from datetime import datetime, timedelta, timezone

os.environ["AUTH_DATABASE_URL"] = "sqlite:///:memory:"
os.environ["AUTH_JWT_SECRET"] = "test-secret-not-for-production"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import PasswordResetToken, RefreshToken  # noqa: E402

Base.metadata.create_all(bind=engine)

client = TestClient(app)

GOOD_PASSWORD = "correct-horse7!"


def _register(email: str, password: str = GOOD_PASSWORD):
    return client.post("/register", json={"email": email, "password": password})


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "auth"}


def test_register_rejects_weak_password():
    r = _register("weak@example.com", password="short1")
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert "10 characters" in detail
    assert "symbol" in detail


def test_register_then_duplicate_is_rejected():
    r1 = _register("dupe@example.com")
    assert r1.status_code == 201
    body = r1.json()
    assert body["email"] == "dupe@example.com"
    assert "id" in body and "password" not in body and "password_hash" not in body

    r2 = _register("dupe@example.com")
    assert r2.status_code == 409
    assert "already exists" in r2.json()["detail"]

    # case-insensitive duplicate too
    r3 = _register("DUPE@example.com")
    assert r3.status_code == 409


def test_login_success_issues_tokens():
    _register("login-ok@example.com")
    r = client.post("/login", json={"email": "login-ok@example.com", "password": GOOD_PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"] and body["refresh_token"]

    me = client.get("/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "login-ok@example.com"


def test_login_wrong_password_and_unknown_email_give_identical_error():
    _register("real-user@example.com")
    r_wrong_pw = client.post("/login", json={"email": "real-user@example.com", "password": "totally-wrong-1!"})
    r_unknown = client.post("/login", json={"email": "nobody-here@example.com", "password": GOOD_PASSWORD})

    assert r_wrong_pw.status_code == 401
    assert r_unknown.status_code == 401
    assert r_wrong_pw.json() == r_unknown.json()
    assert r_wrong_pw.json()["detail"] == "Invalid email or password."


def test_refresh_rotates_and_old_token_cannot_be_reused():
    _register("refresh-me@example.com")
    login = client.post("/login", json={"email": "refresh-me@example.com", "password": GOOD_PASSWORD}).json()

    r1 = client.post("/refresh", json={"refresh_token": login["refresh_token"]})
    assert r1.status_code == 200
    new_tokens = r1.json()
    assert new_tokens["refresh_token"] != login["refresh_token"]

    # the OLD refresh token is now dead
    r_reuse = client.post("/refresh", json={"refresh_token": login["refresh_token"]})
    assert r_reuse.status_code == 401

    # the NEW one still works
    r2 = client.post("/refresh", json={"refresh_token": new_tokens["refresh_token"]})
    assert r2.status_code == 200


def test_logout_revokes_refresh_token():
    _register("logout-me@example.com")
    login = client.post("/login", json={"email": "logout-me@example.com", "password": GOOD_PASSWORD}).json()

    r = client.post("/logout", json={"refresh_token": login["refresh_token"]})
    assert r.status_code == 200

    r2 = client.post("/refresh", json={"refresh_token": login["refresh_token"]})
    assert r2.status_code == 401


def test_password_reset_request_is_silent_for_unknown_email():
    r = client.post("/password-reset/request", json={"email": "ghost@example.com"})
    assert r.status_code == 200
    assert "If an account exists" in r.json()["message"]

    db = SessionLocal()
    try:
        assert db.query(PasswordResetToken).count() == 0
    finally:
        db.close()


def test_password_reset_full_flow_and_token_is_single_use():
    _register("reset-me@example.com")

    r = client.post("/password-reset/request", json={"email": "reset-me@example.com"})
    assert r.status_code == 200

    db = SessionLocal()
    try:
        row = db.query(PasswordResetToken).order_by(PasswordResetToken.created_at.desc()).first()
        assert row is not None
        # the raw token isn't recoverable from the DB (only its hash is stored) — mint one
        # ourselves and swap in its hash, exactly mirroring what _log_reset_link would have
        # logged in production.
        from app.security import hash_opaque_token, new_opaque_token
        raw_token = new_opaque_token()
        row.token_hash = hash_opaque_token(raw_token)
        db.add(row)
        db.commit()
    finally:
        db.close()

    confirm = client.post("/password-reset/confirm", json={"token": raw_token, "new_password": "brand-new-pw9!"})
    assert confirm.status_code == 200

    old_login = client.post("/login", json={"email": "reset-me@example.com", "password": GOOD_PASSWORD})
    assert old_login.status_code == 401

    new_login = client.post("/login", json={"email": "reset-me@example.com", "password": "brand-new-pw9!"})
    assert new_login.status_code == 200

    reuse = client.post("/password-reset/confirm", json={"token": raw_token, "new_password": "yet-another-pw2!"})
    assert reuse.status_code == 400
    assert "already used" in reuse.json()["detail"] or "invalid" in reuse.json()["detail"].lower()


def test_password_reset_confirm_rejects_expired_token():
    _register("expired-reset@example.com")
    client.post("/password-reset/request", json={"email": "expired-reset@example.com"})

    from app.security import hash_opaque_token, new_opaque_token
    raw_token = new_opaque_token()
    db = SessionLocal()
    try:
        row = db.query(PasswordResetToken).order_by(PasswordResetToken.created_at.desc()).first()
        row.token_hash = hash_opaque_token(raw_token)
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)  # force expiry
        db.add(row)
        db.commit()
    finally:
        db.close()

    r = client.post("/password-reset/confirm", json={"token": raw_token, "new_password": "does-not-matter1!"})
    assert r.status_code == 400


def test_password_reset_confirm_rejects_unknown_token():
    r = client.post("/password-reset/confirm", json={"token": "not-a-real-token", "new_password": "does-not-matter1!"})
    assert r.status_code == 400
