from __future__ import annotations

from naimeshtally_devadmin.security.sessions import SessionManager
from tests.helpers import add_user, make_config, make_db


def test_create_get_revoke(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    user = add_user(db)
    manager = SessionManager(db, ttl_seconds=3600)
    session = manager.create(user_id=user["id"], username=user["username"], role=user["role"])
    assert manager.get(session.token) is not None
    assert manager.csrf_matches(session.token, session.csrf_token)
    assert not manager.csrf_matches(session.token, "wrong")
    manager.revoke(session.token)
    assert manager.get(session.token) is None


def test_expired_session_is_rejected_and_removed(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    user = add_user(db)
    manager = SessionManager(db, ttl_seconds=0)
    session = manager.create(user_id=user["id"], username=user["username"], role=user["role"])
    assert manager.get(session.token) is None
