"""Tests for JWT token parsing."""
import pytest
from app.jwt_utils import create_access_token, verify_token, extract_token_from_header
from jose import JWTError


def test_create_and_verify_token():
    """Test creating and verifying a valid token."""
    # Create token
    token = create_access_token(
        user_id="user_123",
        email="john@company.com",
        department_id="dept_hr_001",
        role="manager"
    )

    assert token is not None
    assert len(token) > 0

    # Verify token
    token_data = verify_token(token)

    assert token_data.user_id == "user_123"
    assert token_data.email == "john@company.com"
    assert token_data.department_id == "dept_hr_001"
    assert token_data.role == "manager"

    print("✓ Token creation and verification works")


def test_extract_token_from_header():
    """Test extracting token from Bearer header."""
    # Valid format
    token = "test_token_123"
    header = f"Bearer {token}"
    extracted = extract_token_from_header(header)

    assert extracted == token
    print("✓ Token extraction from Bearer header works")


def test_extract_token_missing_header():
    """Test extraction with missing header."""
    from fastapi import HTTPException

    try:
        extract_token_from_header(None)
        assert False, "Should raise HTTPException"
    except HTTPException as e:
        assert e.status_code == 401
        print("✓ Missing header returns 401")


def test_extract_token_invalid_format():
    """Test extraction with invalid format."""
    from fastapi import HTTPException

    try:
        extract_token_from_header("InvalidFormat token")
        assert False, "Should raise HTTPException"
    except HTTPException as e:
        assert e.status_code == 401
        print("✓ Invalid format returns 401")


def test_verify_invalid_token():
    """Test verification with invalid token."""
    from fastapi import HTTPException

    try:
        verify_token("invalid.token.here")
        assert False, "Should raise HTTPException"
    except HTTPException as e:
        assert e.status_code == 401
        print("✓ Invalid token returns 401")


if __name__ == "__main__":
    print("Running JWT Tests...\n")

    test_create_and_verify_token()
    test_extract_token_from_header()
    test_extract_token_missing_header()
    test_extract_token_invalid_format()
    test_verify_invalid_token()

    print("\n✅ All JWT tests passed!")
