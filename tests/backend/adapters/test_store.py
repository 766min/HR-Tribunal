import sqlite3

from src.backend.adapters.outbound.store import Store, _v1


def test_old_database_is_migrated_and_unfinished_send_is_looked_up_first(tmp_path):
    database = str(tmp_path / "old.sqlite")
    connection = sqlite3.connect(database)
    _v1(connection.execute, 0)
    connection.execute("INSERT INTO dossiers (id, source_key, version, status, body, isolated, url)"
                       " VALUES ('old', 'k', '1', 'queued', '{\"role\": \"backend\"}', 0, NULL)")
    connection.execute("INSERT INTO progress (dossier_id, seq, body) VALUES ('old', 1, '{}'), ('old', 2, '{}')")
    connection.execute("INSERT INTO outbox (key, dossier_id, status, url) VALUES ('old-1', 'old', 'sending', NULL)")
    connection.commit()
    connection.close()

    store = Store(database, clock=lambda: 5_000)
    Store(database)  # 두 번째로 시작해도 같은 단계를 다시 실행하면 안 돼요.
    row = store.claim_publication(5_000, 60)
    assert row["key"] == "old-1" and row["ambiguous"] == 1
    store.event("old", "next")
    assert [seq for seq, _ in store.events("old", 0)][-1] == 3
    assert store.read("old")["created_at"] == 5_000


def test_expired_worker_cannot_overwrite_current_attempt(tmp_path):
    store = Store(str(tmp_path / "lease.sqlite"))
    try:
        assert store.reserve("card", "source", {}, False)
        assert store.claim_screening(10, 5)["attempts"] == 1
        assert store.claim_screening(15, 5)["attempts"] == 2
        assert not store.write("card", "pending_approval", {"stale": True}, attempt=1)
        assert store.write("card", "screening", {"retry": True}, attempt=2, retry_at=30)
        assert store.claim_screening(29, 5) is None
        assert store.claim_screening(30, 5)["body"] == {"retry": True}
    finally:
        store.close()
