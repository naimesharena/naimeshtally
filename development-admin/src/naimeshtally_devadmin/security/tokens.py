"""Opaque token helpers."""

from __future__ import annotations

import hashlib
import secrets


def generate_token(num_bytes: int = 32) -> str:
    return secrets.token_urlsafe(num_bytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_csrf_token(num_bytes: int = 32) -> str:
    return secrets.token_urlsafe(num_bytes)
