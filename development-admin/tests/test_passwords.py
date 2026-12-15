from __future__ import annotations

from naimeshtally_devadmin.security.passwords import (
    PasswordParams,
    hash_password,
    validate_password,
    verify_password,
)


def test_hash_and_verify() -> None:
    encoded = hash_password("correct horse battery staple")
    assert encoded.startswith("scrypt$")
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("wrong password value", encoded)


def test_salt_is_unique() -> None:
    first = hash_password("correct horse battery staple")
    second = hash_password("correct horse battery staple")
    assert first != second


def test_custom_params() -> None:
    params = PasswordParams(n=2**12, r=8, p=1)
    encoded = hash_password("correct horse battery staple", params=params)
    assert verify_password("correct horse battery staple", encoded)


def test_malformed_hash_fails_safely() -> None:
    assert not verify_password("anything", "not-a-hash")
    assert not verify_password("anything", "scrypt$1$1$1$1$bad$bad")


def test_password_policy() -> None:
    for value in ("short", "x" * 2000, "bad\x00value"):
        try:
            validate_password(value)
        except ValueError:
            continue
        raise AssertionError(f"password policy accepted {value!r}")
