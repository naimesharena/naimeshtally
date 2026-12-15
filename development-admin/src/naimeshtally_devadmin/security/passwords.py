"""Password hashing and verification (standard library only)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass


@dataclass(frozen=True)
class PasswordParams:
    n: int = 2**14
    r: int = 8
    p: int = 1
    dklen: int = 32


DEFAULT_PARAMS = PasswordParams()
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 1024


def validate_password(password: str) -> None:
    if not isinstance(password, str):
        raise ValueError("password must be a string")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"password must be at least {MIN_PASSWORD_LENGTH} characters"
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"password must be at most {MAX_PASSWORD_LENGTH} characters")
    if "\x00" in password:
        raise ValueError("password must not contain NUL bytes")


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def hash_password(
    password: str,
    *,
    salt: bytes | None = None,
    params: PasswordParams = DEFAULT_PARAMS,
) -> str:
    """Return a self-describing scrypt hash string."""

    validate_password(password)
    if salt is None:
        salt = secrets.token_bytes(16)
    if len(salt) < 16:
        raise ValueError("salt must be at least 16 bytes")
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=params.n,
        r=params.r,
        p=params.p,
        dklen=params.dklen,
        maxmem=64 * 1024 * 1024,
    )
    return "$".join(
        [
            "scrypt",
            str(params.n),
            str(params.r),
            str(params.p),
            str(params.dklen),
            _b64encode(salt),
            _b64encode(digest),
        ]
    )


def verify_password(password: str, encoded: str) -> bool:
    """Constant-time verification; malformed hashes simply fail."""

    try:
        algorithm, n, r, p, dklen, salt_b64, digest_b64 = encoded.split("$")
        if algorithm != "scrypt":
            return False
        params = PasswordParams(
            n=int(n), r=int(r), p=int(p), dklen=int(dklen)
        )
        salt = _b64decode(salt_b64)
        expected = _b64decode(digest_b64)
        candidate = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=params.n,
            r=params.r,
            p=params.p,
            dklen=params.dklen,
            maxmem=64 * 1024 * 1024,
        )
        return hmac.compare_digest(candidate, expected)
    except (ValueError, TypeError, OverflowError):
        return False
