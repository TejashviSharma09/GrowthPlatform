"""Local synthetic identity adapter. Replace with reviewed IdP before live use."""

import base64
import hashlib
import hmac
import secrets
import struct
import time

_SALT = secrets.token_bytes(16)


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3, maxmem=64 * 1024 * 1024)


def hash_password(password: str) -> str:
    if not 12 <= len(password) <= 128:
        raise ValueError("Password must be 12–128 characters")
    salt = secrets.token_bytes(16)
    return f"scrypt-v1:{salt.hex()}:{_derive(password, salt).hex()}"


def verify_password(password: str, encoded: str | None) -> bool:
    if not 1 <= len(password) <= 128:
        return False
    if encoded is None:
        _derive(password, _SALT)  # Comparable work for unknown accounts.
        return False
    try:
        version, salt, expected = encoded.split(":")
        if version != "scrypt-v1" or len(salt) != 32 or len(expected) != 128:
            return False
        return hmac.compare_digest(_derive(password, bytes.fromhex(salt)), bytes.fromhex(expected))
    except ValueError:
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp_code(secret: str, step: int) -> str:
    key = base64.b32decode(secret)
    mac = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = mac[-1] & 15
    number = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def matching_totp_step(secret: str, code: str, last_step: int, now: float | None = None):
    step = int((time.time() if now is None else now) // 30)
    for candidate in (step, step - 1, step + 1):
        if (
            candidate >= 0
            and candidate > last_step
            and hmac.compare_digest(totp_code(secret, candidate), code)
        ):
            return candidate
    return None
