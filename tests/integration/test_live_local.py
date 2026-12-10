import asyncio
import json
from urllib.request import Request, urlopen

import pytest
from fastapi.testclient import TestClient

from src.bootstrap import create_app
from live_server import serve


async def test_sse_reconnect(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "sse.sqlite"))
    app = create_app()
    async with serve(app) as url:
        def send():
            request = Request(url + "/v1/candidate/screen",
                              data=json.dumps({"source": "case", "pages": ["Built a documented API service."]}).encode(),
                              headers={"Content-Type": "application/json"})
            with urlopen(request, timeout=5) as response:
                return json.load(response)["thread_id"]

        thread_id = await asyncio.to_thread(send)
        for _ in range(100):
            if (await app.state.service.get(thread_id))["status"] == "pending_approval":
                break
            await asyncio.sleep(0.05)
        await app.state.service.decide(thread_id, "1", "tester", False, "Not a fit")

        def receive():
            request = Request(url + f"/v1/candidate/{thread_id}/events", headers={"Last-Event-ID": "1"})
            with urlopen(request, timeout=5) as response:
                # 최종 상태에 도달하면 진행 기록 전송이 자동으로 끝나요.
                return response.headers.get_content_type(), response.read().decode().split("\n\n")

        ctype, frames = await asyncio.to_thread(receive)
        assert ctype == "text/event-stream" and frames[0] == "retry: 3000"
        assert frames[1].startswith("id: 2\n")
        assert frames[-2] == 'event: end\ndata: {"status": "rejected"}'


def test_static_assets_served(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "assets.sqlite"))
    with TestClient(create_app()) as client:
        for filename in ("app.css", "htmx.min.js", "progress.js"):
            response = client.get(f"/static/{filename}")
            assert response.status_code == 200 and len(response.content) > 100


def test_alternate_ui_uses_same_store(tmp_path, monkeypatch):
    pytest.importorskip("nicegui")
    monkeypatch.setenv("HR_NICEGUI", "1")
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "nicegui.sqlite"))
    with TestClient(create_app()) as client:
        assert client.post("/demo", follow_redirects=False).status_code == 303
        response = client.get("/alternate/")
        assert response.status_code == 200 and "Review operations" in response.text
