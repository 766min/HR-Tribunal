from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from src.backend.application.ports import Submission
from src.common.errors import InvalidInput, NotFound


TEMPLATES = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")


def web(service, actor, experiments, demo_case: Submission | None):
    router = APIRouter()

    @router.get("/")
    async def index(request: Request):
        return TEMPLATES.TemplateResponse(request, "index.html", {"rows": await service(request).list(), "demo_enabled": demo_case is not None})

    @router.post("/demo")
    async def demo(request: Request):
        if demo_case is None:
            raise NotFound("Synthetic demo is unavailable in this configuration")
        # API와 같은 경로예요. 작업을 대기열에 넣고, 워커가 실행하는 동안 카드를 보여 줘요.
        row = await service(request).start(demo_case)
        return RedirectResponse(f"/reviews/{row['id']}", 303)

    @router.get("/reviews/{thread_id}")
    async def review(thread_id: str, request: Request):
        row = await service(request).get(thread_id)
        parent = await service(request).get(row["parent"]) if row.get("parent") else None
        return TEMPLATES.TemplateResponse(request, "dossier.html", {"row": row, "parent": parent})

    @router.get("/reviews/{thread_id}/status")
    async def status(thread_id: str, request: Request, watch: str = ""):
        row = await service(request).get(thread_id)
        response = TEMPLATES.TemplateResponse(request, "status.html", {"row": row})
        if watch in {"screening", "queued"} and row["status"] != watch:
            # 점수가 방금 도착했어요. 상태 패널만이 아니라 카드 전체를 다시 불러와요.
            response.headers["HX-Refresh"] = "true"
        return response

    @router.post("/reviews/{thread_id}/decision")
    async def decide(thread_id: str, request: Request, version: str = Form(), decision: str = Form(), reason: str = Form()):
        if decision not in {"approve", "reject"} or not 1 <= len(reason.strip()) <= 500:
            raise InvalidInput("Decision and reason are required")
        row = await service(request).decide(thread_id, version, actor(request), decision == "approve", reason)
        if request.headers.get("HX-Request") == "true":
            return TEMPLATES.TemplateResponse(request, "status.html", {"row": row}, headers={"HX-Refresh": "true"})
        return RedirectResponse(f"/reviews/{thread_id}", 303)

    @router.post("/reviews/{thread_id}/reopen")
    async def reopen(thread_id: str, request: Request, version: str = Form()):
        await service(request).reopen(thread_id, version)
        return RedirectResponse(f"/reviews/{thread_id}", 303)

    @router.post("/reviews/{thread_id}/delete")
    async def erase(thread_id: str, request: Request):
        await service(request).erase(thread_id)
        return RedirectResponse("/", 303)

    @router.get("/operations")
    async def operations(request: Request):
        rows = await service(request).list()
        counts = {status: sum(row["status"] == status for row in rows) for status in sorted({row["status"] for row in rows})}
        return TEMPLATES.TemplateResponse(request, "operations.html", {"counts": counts, "report": experiments(request)})

    return router
