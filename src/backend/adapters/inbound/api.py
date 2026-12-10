from collections.abc import Callable
import json
import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator

from src.backend.application.ports import Intake, Screening
from src.common.errors import InvalidInput


logger = logging.getLogger(__name__)


class IntakeBody(BaseModel):
    source: str = Field(min_length=1, max_length=160, pattern=r"^[a-zA-Z0-9_-]+$")
    role: str = Field(default="backend", pattern=r"^(backend|data)$")
    pages: list[str] | None = Field(default=None, min_length=1, max_length=30)
    years: int | None = Field(default=None, ge=0, le=60)
    desired_krw: int | None = Field(default=None, ge=0, le=2_000_000_000)
    reviewed_redaction: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def validate_pairs(self):
        if (self.years is None) != (self.desired_krw is None):
            raise InvalidInput("Provide both years and desired_krw")
        if self.pages and any(len(page) > 30_000 for page in self.pages):
            raise InvalidInput("Page too long")
        return self


class Decision(BaseModel):
    version: str = Field(min_length=1, max_length=24)
    approve: bool
    reason: str = Field(min_length=1, max_length=500)


class Reopen(BaseModel):
    version: str = Field(min_length=1, max_length=24)


def api(service: Callable[[Request], Screening], actor: Callable[[Request], str]):
    """HTTP 요청 형식을 검사하고, 해당 기능을 한 번 호출한 뒤 결과를 반환해요."""
    router = APIRouter(prefix="/v1")

    @router.post("/candidate/screen", status_code=202)
    async def screen(payload: IntakeBody, request: Request):
        return await service(request).submit(Intake(**payload.model_dump()))

    @router.get("/candidate/{thread_id}/dossier")
    async def dossier(thread_id: str, request: Request):
        return await service(request).get(thread_id)

    @router.get("/candidate/{thread_id}/events")
    async def events(thread_id: str, request: Request, after: int = 0):
        header = request.headers.get("last-event-id")
        if header:
            try:
                after = max(after, int(header))
            except ValueError as exc:
                raise HTTPException(400, "Invalid event ID") from exc
        await service(request).get(thread_id)

        async def output():
            yield "retry: 3000\n\n"
            async for kind, sequence, event in service(request).events(thread_id, max(0, after)):
                if await request.is_disconnected():
                    return
                if kind == "heartbeat":
                    yield ": heartbeat\n\n"
                elif kind == "end":
                    yield f"event: end\ndata: {json.dumps(event)}\n\n"
                else:
                    yield f"id: {sequence}\nevent: progress\ndata: {json.dumps(event)}\n\n"

        return StreamingResponse(output(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @router.post("/candidate/{thread_id}/decision")
    async def decide(thread_id: str, decision: Decision, request: Request):
        return await service(request).decide(thread_id, decision.version, actor(request), decision.approve, decision.reason)

    @router.post("/candidate/{thread_id}/reopen")
    async def reopen(thread_id: str, payload: Reopen, request: Request):
        row = await service(request).reopen(thread_id, payload.version)
        logger.info("Card %s reopened by %s", thread_id, actor(request))
        return row

    @router.post("/candidate/{thread_id}/fork", status_code=202)
    async def fork(thread_id: str, request: Request):
        row = await service(request).fork(thread_id, "v2")
        return {"thread_id": row["id"], "status": row["status"]}

    @router.post("/candidate/{thread_id}/publication/reconcile")
    async def reconcile(thread_id: str, request: Request):
        return {"status": await service(request).reconcile_publication(thread_id, actor(request))}

    @router.delete("/candidate/{thread_id}")
    async def erase(thread_id: str, request: Request):
        await service(request).erase(thread_id)
        logger.info("Card %s deleted by %s", thread_id, actor(request))
        return {"status": "deleted"}

    return router
