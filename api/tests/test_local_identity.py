import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.modules.identity.auth import Actor, require_csrf, require_origin
from app.modules.identity.crypto import (
    digest,
    hash_password,
    matching_totp_step,
    new_token,
    totp_code,
    verify_password,
)


def test_password_hash_random_salt_and_verification():
    password = "synthetic-password-123"
    encoded = hash_password(password)
    assert encoded != hash_password(password)
    assert verify_password(password, encoded)
    assert not verify_password("wrong-password", encoded)
    assert not verify_password(password, None)


def test_totp_reference_vector_and_replay():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert totp_code(secret, 1) == "287082"
    assert matching_totp_step(secret, "287082", -1, 59) == 1
    assert matching_totp_step(secret, "287082", 1, 59) is None


def request(origin, csrf=""):
    return Request(
        {
            "type": "http",
            "headers": [
                (b"origin", origin.encode()),
                (b"x-csrf-token", csrf.encode()),
            ],
        }
    )


def test_origin_and_csrf_fail_closed():
    from uuid import uuid4

    from app.core.settings import get_settings

    token = new_token()
    actor = Actor(uuid4(), digest(new_token()), digest(token))
    require_csrf(request(get_settings().public_origin, token), actor)
    with pytest.raises(HTTPException):
        require_origin(request("https://untrusted.example"))
    with pytest.raises(HTTPException):
        require_csrf(request(get_settings().public_origin), actor)
