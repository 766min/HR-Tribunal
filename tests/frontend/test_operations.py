from fastapi.testclient import TestClient

from src.bootstrap import create_app


def test_operations_shows_experiments(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "dashboard.sqlite"))
    with TestClient(create_app()) as client:
        view = client.get("/operations")
        assert view.status_code == 200
        assert "peer_debate" in view.text and "포트폴리오" in view.text
