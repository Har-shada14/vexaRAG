"""auth — registration, login, password reset, JWT session issuance.

Standalone FastAPI service. Runs independently of Vexa's own codebase (vexa/) and
of every other custom-backend service — no shared imports, no shared process.
"""
import logging
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .db import Base, engine, get_db
from .models import PasswordResetToken, RefreshToken, User
from .schemas import (
    LoginIn, LogoutIn, MeOut, MessageOut, PasswordResetConfirmIn, PasswordResetRequestIn,
    PasswordResetRequestOut, RefreshIn, RegisterIn, RegisterOut, TokenOut,
)
from .security import (
    RESET_TOKEN_TTL, REFRESH_TOKEN_TTL, as_aware_utc, create_access_token, decode_access_token,
    hash_opaque_token, hash_password, new_opaque_token, password_policy_errors, verify_password,
    verify_password_constant_time_if_missing,
)

logger = logging.getLogger("auth")

app = FastAPI(title="auth")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins (dev only)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)

# Identical for both "wrong password" and "unknown email" — never reveal which one it was
# (user-enumeration guard).
INVALID_CREDENTIALS = "Invalid email or password."


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "auth"}


def _normalize_email(email: str) -> str:
    # Case-insensitive login identifier — "A@x.com" and "a@x.com" must be the same account, or a
    # user could accidentally register twice and never notice which one a given login used.
    return email.strip().lower()


@app.post("/register", response_model=RegisterOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = _normalize_email(body.email)

    policy_errors = password_policy_errors(body.password)
    if policy_errors:
        raise HTTPException(status_code=422, detail="Password " + "; ".join(policy_errors) + ".")

    existing = db.query(User).filter(User.email == email).first()
    if existing is not None:
        # 409, not 422/400 — this is specifically "the resource already exists," and the message
        # is intentionally explicit (unlike /login) since the caller here already knows the email
        # they're trying to register; there's nothing left to enumerate.
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    row = User(email=email, password_hash=hash_password(body.password))
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _issue_tokens(db: Session, user: User) -> TokenOut:
    # Get default department for user (for now, just use first standard department)
    # In production, this would be based on user's actual department assignment
    default_department_id = None
    try:
        # Try to get first standard department from knowledge-graph's RBAC system
        # For demo purposes, generate a placeholder ID
        default_department_id = "hr-department"  # Placeholder for demo
        default_role = "member"
    except Exception:
        # Fall back if departments aren't available
        default_department_id = None
        default_role = None

    access_token, expires_at = create_access_token(
        user_id=user.id,
        email=user.email,
        department_id=default_department_id,
        role=default_role
    )
    refresh_raw = new_opaque_token()
    db.add(RefreshToken(
        user_id=user.id, token_hash=hash_opaque_token(refresh_raw),
        expires_at=datetime.now(timezone.utc) + REFRESH_TOKEN_TTL,
    ))
    db.commit()
    return TokenOut(access_token=access_token, refresh_token=refresh_raw, expires_at=expires_at)


@app.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    email = _normalize_email(body.email)
    user = db.query(User).filter(User.email == email).first()

    if user is None:
        verify_password_constant_time_if_missing()  # keep response latency ~constant either way
        raise HTTPException(status_code=401, detail=INVALID_CREDENTIALS)

    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail=INVALID_CREDENTIALS)

    return _issue_tokens(db, user)


@app.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: Session = Depends(get_db)):
    token_hash = hash_opaque_token(body.refresh_token)
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()

    now = datetime.now(timezone.utc)
    if row is None or row.revoked_at is not None or as_aware_utc(row.expires_at) < now:
        raise HTTPException(status_code=401, detail="Refresh token is invalid, expired, or already used.")

    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Refresh token is invalid, expired, or already used.")

    # Rotate: revoke the token just used, issue a fresh access+refresh pair. A stolen-and-reused
    # old refresh token is then a revoked/dead lookup, not a silent success.
    row.revoked_at = now
    db.add(row)
    db.commit()
    return _issue_tokens(db, user)


@app.post("/logout", response_model=MessageOut)
def logout(body: LogoutIn, db: Session = Depends(get_db)):
    token_hash = hash_opaque_token(body.refresh_token)
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if row is not None and row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        db.add(row)
        db.commit()
    # Same response whether or not the token existed/was already revoked — logout is idempotent
    # from the caller's point of view, nothing to distinguish.
    return MessageOut(message="Logged out.")


@app.get("/me", response_model=MeOut)
def me(authorization: str = Header(default=""), db: Session = Depends(get_db)):
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header.")
    token = authorization[len("bearer "):].strip()
    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    user = db.get(User, payload["sub"])
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    return user


def _log_reset_link(email: str, raw_token: str) -> None:
    # TEMPORARY: email-sender has no generic "send an arbitrary email" endpoint yet (it's
    # hard-wired to the meeting-notes-to-attendees workflow — see custom-backend/email-sender).
    # Until it's wired up for this, log the link clearly so it can be tested by hand. Replace
    # this with a real call to email-sender once that generic endpoint exists — flagged in
    # README.md too, not just here.
    logger.warning(
        "PASSWORD RESET (dev-only stand-in for a real email — email-sender isn't wired up for "
        "this yet) for %s: token=%s (valid 30 minutes, single-use)", email, raw_token,
    )


@app.post("/password-reset/request", response_model=PasswordResetRequestOut)
def password_reset_request(body: PasswordResetRequestIn, db: Session = Depends(get_db)):
    email = _normalize_email(body.email)
    user = db.query(User).filter(User.email == email).first()

    if user is not None:
        raw_token = new_opaque_token()
        db.add(PasswordResetToken(
            user_id=user.id, token_hash=hash_opaque_token(raw_token),
            expires_at=datetime.now(timezone.utc) + RESET_TOKEN_TTL,
        ))
        db.commit()
        _log_reset_link(email, raw_token)
    # Same response whether or not the account exists — otherwise this endpoint would itself be
    # an enumeration oracle even though /login already isn't one.
    return PasswordResetRequestOut()


@app.post("/password-reset/confirm", response_model=MessageOut)
def password_reset_confirm(body: PasswordResetConfirmIn, db: Session = Depends(get_db)):
    policy_errors = password_policy_errors(body.new_password)
    if policy_errors:
        raise HTTPException(status_code=422, detail="Password " + "; ".join(policy_errors) + ".")

    token_hash = hash_opaque_token(body.token)
    row = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()

    now = datetime.now(timezone.utc)
    if row is None or row.used_at is not None or as_aware_utc(row.expires_at) < now:
        raise HTTPException(status_code=400, detail="Reset token is invalid, expired, or already used.")

    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Reset token is invalid, expired, or already used.")

    user.password_hash = hash_password(body.new_password)
    row.used_at = now
    db.add(user)
    db.add(row)
    db.commit()
    return MessageOut(message="Password updated.")
