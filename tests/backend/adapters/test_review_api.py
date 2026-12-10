import time

from fastapi.testclient import TestClient

from src.bootstrap import create_app


def wait_for(client, thread, status, auth=None):
    for _ in range(100):
        row = client.get(f"/v1/candidate/{thread}/dossier", auth=auth).json()
        if row["status"] == status:
            return row
        time.sleep(0.05)
    raise AssertionError(f"{thread} stayed {row['status']}")


def test_each_reviewer_signs_with_own_name(tmp_path, monkeypatch, local_config):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "reviewed.sqlite"))
    monkeypatch.setenv("HR_REVIEWERS", "kim:test-only,lee:other")
    app = create_app()
    with TestClient(app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        body = {"source": "fixture", "pages": ["Alexander Morgan\nDesigned a reliable event API."]}
        assert client.post("/v1/candidate/screen", json=body).status_code == 401
        assert client.post("/v1/candidate/screen", json=body, auth=("kim", "other")).status_code == 401
        app.state.service.require_reviewed_redaction = True
        kim, lee = ("kim", "test-only"), ("lee", "other")
        assert client.post("/v1/candidate/screen", json=body, auth=kim).status_code == 422
        assert client.post("/v1/candidate/screen", json={**body, "reviewed_redaction": "true"}, auth=kim).status_code == 422
        response = client.post("/v1/candidate/screen", json={**body, "reviewed_redaction": True}, auth=kim)
        assert response.status_code == 202
        thread = response.json()["thread_id"]
        dossier = wait_for(client, thread, "pending_approval", kim)
        assert dossier["facts"] == [{"page": 1, "quote": "Designed a reliable event API."}]
        decision = {"version": "1", "approve": False, "reason": "Needs a metric"}
        assert client.post(f"/v1/candidate/{thread}/decision", json=decision, auth=kim).json()["approval"]["actor"] == "kim"
        assert client.post(f"/v1/candidate/{thread}/decision", json=decision, auth=lee).status_code == 409
        assert client.post(f"/v1/candidate/{thread}/reopen", json={"version": "1"}, auth=lee).json()["version"] == "2"
        approved = client.post(f"/v1/candidate/{thread}/decision", json={**decision, "version": "2", "approve": True}, auth=lee)
        assert approved.json()["approval"]["actor"] == "lee"
        wait_for(client, thread, "published", lee)
        assert client.delete(f"/v1/candidate/{thread}", auth=lee).json() == {"status": "deleted"}
        assert "facts" not in client.get(f"/v1/candidate/{thread}/dossier", auth=lee).json()
