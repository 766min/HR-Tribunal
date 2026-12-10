import time

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from src.bootstrap import ERROR_STATUS, create_app
from src.common.errors import DomainError
from src.frontend.routes.web import web


def wait_for(client, thread, status):
    for _ in range(100):
        row = client.get(f"/v1/candidate/{thread}/dossier").json()
        if row["status"] == status:
            return row
        time.sleep(0.05)
    raise AssertionError(f"{thread} stayed {row['status']}")


def screen_client(service, demo_case=None):
    app = FastAPI()

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        status = next(code for kind, code in ERROR_STATUS if isinstance(exc, kind))
        return JSONResponse({"detail": str(exc)}, status)

    app.include_router(web(lambda request: service, lambda request: "tester", lambda request: None, demo_case))
    return TestClient(app)


def test_index_lists_reviews(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "index.sqlite"))
    with TestClient(create_app()) as client:
        empty = client.get("/")
        assert empty.status_code == 200 and "<table" not in empty.text
        body = {"source": "fixture", "pages": ["Built a documented API service."]}
        thread = client.post("/v1/candidate/screen", json=body).json()["thread_id"]
        listed = client.get("/")
        assert listed.status_code == 200 and f'href="/reviews/{thread}"' in listed.text


def test_demo_button_starts_review_and_redirects(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "demo-button.sqlite"))
    with TestClient(create_app()) as client:
        assert "가상 지원서 심사" in client.get("/").text
        response = client.post("/demo", follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"].startswith("/reviews/")
        assert response.headers["location"].rsplit("/", 1)[1] in client.get("/").text


def test_demo_route_is_closed_without_demo_case():
    assert screen_client(None).post("/demo").status_code == 404


def test_review_page_shows_scores(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "detail.sqlite"))
    with TestClient(create_app()) as client:
        body = {"source": "fixture", "pages": ["Validated API using test fixtures."]}
        thread = client.post("/v1/candidate/screen", json=body).json()["thread_id"]
        wait_for(client, thread, "pending_approval")
        page = client.get(f"/reviews/{thread}")
        assert page.status_code == 200 and "기술 리드" in page.text and "HR 담당자" in page.text
        assert "Validated API using test fixtures." in page.text
        assert client.get("/reviews/does-not-exist").status_code == 404


class FakeService:
    async def get(self, thread_id):
        return {"id": thread_id, "status": "pending_approval", "version": "1",
                "technical": [{"criterion": "api", "score": 3, "evidence": "<script>alert(1)</script>"}]}


def test_review_page_escapes_candidate_text():
    page = screen_client(FakeService()).get("/reviews/case-1").text
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page


class RowService:
    def __init__(self, row):
        self.row = row

    async def get(self, thread_id):
        return self.row


def test_status_panel_polls_only_while_screening():
    working = screen_client(RowService({"id": "c1", "status": "screening"})).get("/reviews/c1/status?watch=screening")
    assert 'hx-trigger="every 2s"' in working.text and "HX-Refresh" not in working.headers
    done = screen_client(RowService({"id": "c1", "status": "pending_approval"})).get("/reviews/c1/status?watch=screening")
    assert "hx-trigger" not in done.text and done.headers["HX-Refresh"] == "true"
    plain = screen_client(RowService({"id": "c1", "status": "pending_approval"})).get("/reviews/c1/status")
    assert "HX-Refresh" not in plain.headers
    published = screen_client(RowService({"id": "c1", "status": "published"})).get("/reviews/c1/status?watch=queued")
    assert published.headers["HX-Refresh"] == "true"


def test_review_page_subscribes_to_event_stream():
    page = screen_client(RowService({"id": "c1", "status": "pending_approval"})).get("/reviews/c1").text
    assert 'data-events="/v1/candidate/c1/events"' in page and "/static/progress.js" in page


def test_decision_form_appears_only_while_pending():
    pending = screen_client(RowService({"id": "c1", "status": "pending_approval", "version": "1"})).get("/reviews/c1").text
    assert 'name="decision" value="approve"' in pending and 'name="version" value="1"' in pending
    published = screen_client(RowService({"id": "c1", "status": "published", "version": "1"})).get("/reviews/c1").text
    assert 'name="decision"' not in published
    isolated = screen_client(RowService({"id": "c1", "status": "pending_approval", "version": "1", "isolated": True})).get("/reviews/c1").text
    assert 'name="decision"' not in isolated


def test_decision_checks_input_and_returns_status_fragment(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "decision.sqlite"))
    with TestClient(create_app()) as client:
        body = {"source": "fixture", "pages": ["Validated API using test fixtures."]}
        thread = client.post("/v1/candidate/screen", json=body).json()["thread_id"]
        wait_for(client, thread, "pending_approval")
        url = f"/reviews/{thread}/decision"
        form = {"version": "1", "decision": "reject", "reason": "검토"}
        assert client.post(url, data=form, headers={"Origin": "https://another.example"}).status_code == 403
        assert client.post(url, data={**form, "decision": "maybe"}).status_code == 422
        assert client.post(url, data={**form, "reason": "  "}).status_code == 422
        changed = client.post(url, data=form, headers={"HX-Request": "true"})
        assert changed.status_code == 200 and "rejected" in changed.text and "<html" not in changed.text
        assert changed.headers["HX-Refresh"] == "true"


def test_decision_without_htmx_redirects_to_review(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "plain-form.sqlite"))
    with TestClient(create_app()) as client:
        body = {"source": "fixture-2", "pages": ["Validated API using test fixtures."]}
        thread = client.post("/v1/candidate/screen", json=body).json()["thread_id"]
        wait_for(client, thread, "pending_approval")
        form = {"version": "1", "decision": "approve", "reason": "검토"}
        response = client.post(f"/reviews/{thread}/decision", data=form, follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"] == f"/reviews/{thread}"


def test_reopen_button_appears_only_for_rejected_cards():
    rejected = screen_client(RowService({"id": "c1", "status": "rejected", "version": "1"})).get("/reviews/c1").text
    assert 'action="/reviews/c1/reopen"' in rejected
    pending = screen_client(RowService({"id": "c1", "status": "pending_approval", "version": "1"})).get("/reviews/c1").text
    assert "/reopen" not in pending


def test_rejected_review_reopens_as_new_version(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "reopen.sqlite"))
    with TestClient(create_app()) as client:
        body = {"source": "fixture-3", "pages": ["Validated API using test fixtures."]}
        thread = client.post("/v1/candidate/screen", json=body).json()["thread_id"]
        wait_for(client, thread, "pending_approval")
        form = {"version": "1", "decision": "reject", "reason": "보완 필요"}
        client.post(f"/reviews/{thread}/decision", data=form, headers={"HX-Request": "true"})
        page = client.get(f"/reviews/{thread}").text
        assert f'action="/reviews/{thread}/reopen"' in page and "결정 기록" in page and "보완 필요" in page
        response = client.post(f"/reviews/{thread}/reopen", data={"version": "1"}, follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"] == f"/reviews/{thread}"
        row = client.get(f"/v1/candidate/{thread}/dossier").json()
        assert row["status"] == "pending_approval" and row["version"] == "2"
        reopened = client.get(f"/reviews/{thread}").text
        assert 'name="version" value="2"' in reopened and "/reopen" not in reopened


def test_delete_button_hidden_while_working_or_after_deletion():
    for status, shown in (("published", True), ("screening", False), ("queued", False), ("deleted", False)):
        page = screen_client(RowService({"id": "c1", "status": status, "version": "1"})).get("/reviews/c1").text
        assert ('action="/reviews/c1/delete"' in page) is shown, status


class ListService:
    async def list(self):
        return [{"id": "c1", "status": "published"}, {"id": "c2", "status": "published"}]


def test_operations_without_experiment_report_says_so():
    page = screen_client(ListService()).get("/operations")
    assert page.status_code == 200 and "published · 2건" in page.text
    assert "이 실행 환경에는 실험 결과를 불러오지 않았습니다." in page.text


def test_delete_erases_candidate_data_and_returns_to_list(tmp_path, monkeypatch):
    monkeypatch.setenv("HR_DEMO_DB", str(tmp_path / "erase.sqlite"))
    with TestClient(create_app()) as client:
        body = {"source": "fixture-4", "pages": ["Validated API using test fixtures."]}
        thread = client.post("/v1/candidate/screen", json=body).json()["thread_id"]
        wait_for(client, thread, "pending_approval")
        assert f'action="/reviews/{thread}/delete"' in client.get(f"/reviews/{thread}").text
        response = client.post(f"/reviews/{thread}/delete", follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"] == "/"
        assert "facts" not in client.get(f"/v1/candidate/{thread}/dossier").json()
        assert 'action="/reviews/' + thread + '/delete"' not in client.get(f"/reviews/{thread}").text
