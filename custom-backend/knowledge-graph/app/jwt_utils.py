"""JWT token parsing and validation for RBAC."""
import os
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from jose import JWTError, jwt
from fastapi import HTTPException, status


SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 30


class TokenData:
    """Parsed token data."""
    def __init__(
        self,
        user_id: str,
        email: str,
        department_id: str,
        role: str
    ):
        self.user_id = user_id
        self.email = email
        self.department_id = department_id
        self.role = role


def create_access_token(
    user_id: str,
    email: str,
    department_id: str,
    role: str,
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create JWT access token.

    Args:
        user_id: User ID from auth service
        email: User email
        department_id: Selected/primary department
        role: User's role in that department
        expires_delta: Token expiry time

    Returns:
        JWT token string
    """
    if expires_delta is None:
        expires_delta = timedelta(minutes=TOKEN_EXPIRE_MINUTES)

    expire = datetime.now(timezone.utc) + expires_delta

    to_encode = {
        "user_id": user_id,
        "email": email,
        "department_id": department_id,
        "role": role,
        "exp": expire,
        "iat": datetime.now(timezone.utc)
    }

    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_token(token: str) -> TokenData:
    """
    Verify and parse JWT token.

    Args:
        token: JWT token string

    Returns:
        TokenData with parsed information

    Raises:
        HTTPException: If token is invalid or expired
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        # Remove "Bearer " prefix if present
        if token.startswith("Bearer "):
            token = token[7:]

        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

        user_id: str = payload.get("user_id")
        email: str = payload.get("email")
        department_id: str = payload.get("department_id")
        role: str = payload.get("role")

        if user_id is None or email is None or department_id is None or role is None:
            raise credentials_exception

        return TokenData(
            user_id=user_id,
            email=email,
            department_id=department_id,
            role=role
        )

    except JWTError:
        raise credentials_exception


def extract_token_from_header(authorization: Optional[str]) -> str:
    """
    Extract token from Authorization header.

    Expected format: "Bearer <token>"
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return authorization[7:]  # Remove "Bearer " prefix
