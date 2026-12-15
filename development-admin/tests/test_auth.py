from __future__ import annotations

from naimeshtally_devadmin.security.auth import UserService, validate_username
from tests.helpers import add_user, make_config, make_db


def test_create_and_authenticate(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    user = add_user(db)
    service = UserService(db)
    result = service.authenticate("admin", "correct horse battery staple", ip="127.0.0.1")
    assert result.ok
    assert result.user["username"] == "admin"
    assert result.user["role"] == "admin"


def test_bad_password_is_generic(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    add_user(db)
    result = UserService(db).authenticate("admin", "wrong password value", ip="127.0.0.1")
    assert not result.ok
    assert result.error == "invalid username or password"


def test_unknown_user_is_generic(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    result = UserService(db).authenticate("nobody", "whatever value", ip="127.0.0.1")
    assert not result.ok
    assert result.error == "invalid username or password"


def test_lockout(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    add_user(db)
    service = UserService(db)
    for _ in range(2):
        result = service.authenticate(
            "admin", "wrong password value", ip="127.0.0.1", lockout_attempts=2
        )
        assert not result.ok
    locked = service.authenticate(
        "admin", "correct horse battery staple", ip="127.0.0.1", lockout_attempts=2
    )
    assert not locked.ok
    assert locked.locked_until is not None


def test_disable_and_role_change(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    user = add_user(db)
    service = UserService(db)
    service.set_role(user["id"], "developer")
    assert db.get_user_by_id(user["id"])["role"] == "developer"
    service.set_disabled(user["id"], True)
    result = service.authenticate("admin", "correct horse battery staple", ip="127.0.0.1")
    assert not result.ok
    assert result.error == "account disabled"


def test_username_policy() -> None:
    for value in ["ab", "has space", "bad/name", "ok-name", "A_1"]:
        try:
            validate_username(value)
            assert value in {"ok-name", "A_1"}
        except ValueError:
            assert value not in {"ok-name", "A_1"}
