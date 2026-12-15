from __future__ import annotations

from naimeshtally_devadmin.storage.audit import AuditLogger, sanitize_details
from tests.helpers import add_user, make_config, make_db


def test_chain_verifies_and_detects_tampering(tmp_path) -> None:
    config = make_config(tmp_path)
    db = make_db(config)
    logger = AuditLogger(db)
    for i in range(3):
        logger.record(
            actor="admin",
            action="test.action",
            target=f"target-{i}",
            outcome="success",
            details={"index": i},
        )
    ok, bad_id, message = logger.verify()
    assert ok, message
    assert bad_id is None
    # Tamper with the stored details of an entry.
    with db.connect() as conn:
        row = conn.execute("SELECT id FROM audit_events ORDER BY id DESC LIMIT 1").fetchone()
        conn.execute(
            "UPDATE audit_events SET details_json = ? WHERE id = ?",
            ('{"index":999}', int(row["id"])),
        )
    ok, bad_id, message = logger.verify()
    assert not ok
    assert bad_id is not None


def test_details_are_redacted() -> None:
    cleaned = sanitize_details(
        {
            "password": "hunter2",
            "nested": {"api_key": "abc123", "safe": "value"},
            "message": "authorization=Bearer xyz",
        }
    )
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["safe"] == "value"
    assert "Bearer xyz" not in cleaned["message"]
