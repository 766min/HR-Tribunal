from src.backend.adapters.outbound.store import Store


def test_restarted_worker_looks_up_an_abandoned_send_after_its_lease(tmp_path):
    database = str(tmp_path / "cards.sqlite")
    store = Store(database)
    assert store.reserve("id", "file-version", {"role": "backend"}, False)
    store.write("id", "pending_approval", {"role": "backend"})
    store.decide("id", "1", "reviewer", True, "checked")
    assert store.claim_publication(100, 60)["key"] == "id-1"  # 이 워커는 발행 요청을 보내던 중에 멈춰요.
    restarted = Store(database)
    assert restarted.claim_publication(120, 60) is None
    row = restarted.claim_publication(161, 60)
    assert row["key"] == "id-1" and row["ambiguous"] == 1
