"""Pydantic request/response models for auth."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr


class RegisterIn(BaseModel):
    email: EmailStr
    password: str


class RegisterOut(BaseModel):
    id: str
    email: str
    created_at: datetime

    model_config = {"from_attributes": True}


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_at: datetime


class RefreshIn(BaseModel):
    refresh_token: str


class LogoutIn(BaseModel):
    refresh_token: str


class MeOut(BaseModel):
    id: str
    email: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PasswordResetRequestIn(BaseModel):
    email: EmailStr


class PasswordResetRequestOut(BaseModel):
    # Deliberately generic/identical whether or not the email exists — same anti-enumeration
    # reasoning as /login's error message.
    message: str = "If an account exists for that email, a password reset link has been sent."


class PasswordResetConfirmIn(BaseModel):
    token: str
    new_password: str


class MessageOut(BaseModel):
    message: str


class ErrorDetail(BaseModel):
    detail: str
