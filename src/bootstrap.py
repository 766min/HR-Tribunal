import asyncio
from collections.abc import Callable
from contextlib import AsyncExitStack, asynccontextmanager, suppress
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from src.common.errors import Conflict, DomainError, InvalidInput, NotFound, Unavailable, UpstreamFailed
from src.backend.application.ports import ReviewModel, Submission
from src.backend.application.experiments import PUBLIC_FIXTURE, run_demo_experiments
from src.backend.application.service import ScreeningService
from src.backend.workflow.workflow import Workflow
from src.backend.adapters.outbound.fixed_model import FixedModel
from src.backend.adapters.outbound.demo_publisher import DemoPublisher
from src.mcp.clients.drive import DriveMCP
from src.mcp.clients.transport import MCP
from src.mcp.clients.notion import NotionMCP
from src.mcp.clients.salary import SalaryMCP
from src.backend.adapters.outbound.store import Store
from src.backend.adapters.inbound.api import api
from src.backend.adapters.inbound.auth import install_auth
from src.frontend.routes.web import web
from src.backend.adapters.inbound.worker import workers
from src.common.db import checkpoint_pool
from src.common.settings import Settings


logger = logging.getLogger(__name__)
ERROR_STATUS = ((NotFound, 404), (Conflict, 409), (InvalidInput, 422), (Unavailable, 503), (UpstreamFailed, 502))


async def checkpoint_saver(stack: AsyncExitStack, database: str | None):
    if not database:
        # 시연용이에요. 재시작하면 저장 지점이 사라져서 대기 중인 작업은 처음부터 실행하고 재심사는 저장된 근거에서 시작해요.
        return InMemorySaver()
    pool = checkpoint_pool(database)
    await pool.open()
    stack.push_async_callback(pool.close)
    saver = AsyncPostgresSaver(pool)
    await saver.setup()
    return saver


def create_app(*, model_factory: Callable[[str], ReviewModel] | None = None):
    settings = Settings.from_env()
    if settings.model and model_factory is None:
        raise ValueError("Configure a ReviewModel factory before enabling HR_MODEL")
    demo = Submission("synthetic-case", "v1", "backend", PUBLIC_FIXTURE) if settings.demo else None

    @asynccontextmanager
    async def lifespan(app):
        async with AsyncExitStack() as stack:
            saver = await checkpoint_saver(stack, settings.database)
            location = settings.database or settings.demo_db
            if not settings.database:
                Path(location).parent.mkdir(parents=True, exist_ok=True)
            store = await asyncio.to_thread(Store, location)
            stack.callback(store.close)
            model = model_factory(settings.model) if settings.model else FixedModel()
            publisher = DemoPublisher()
            if settings.notion_parent:
                publisher = NotionMCP(MCP("https://mcp.notion.com/mcp", settings.notion_token), settings.notion_parent)
            drive = (DriveMCP(MCP("https://drivemcp.googleapis.com/mcp/v1", settings.drive_token), settings.drive_folder)
                     if settings.drive_token else None)
            salary = SalaryMCP(MCP(settings.salary_url)) if settings.salary_url else None
            app.state.store = store
            app.state.service = ScreeningService(
                store, Workflow(model, saver), publisher, drive=drive, salary=salary,
                require_reviewed_redaction=not settings.demo, retention_days=settings.retention_days,
            )
            app.state.report = await run_demo_experiments(model) if settings.demo else None
            tasks = [asyncio.create_task(loop) for loop in workers(app.state.service)]
            try:
                yield
            finally:
                for task in tasks:
                    task.cancel()
                for task in tasks:
                    with suppress(asyncio.CancelledError):
                        await task

    app = FastAPI(title="HR Screening Lab", lifespan=lifespan)
    actor = install_auth(app, settings.reviewers)

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        # 요청한 쪽에는 업무 규칙 오류의 메시지만 보여 줘요. 다른 오류는 로그에 남기고 500으로 응답해요.
        status = next((code for kind, code in ERROR_STATUS if isinstance(exc, kind)), 400)
        return JSONResponse({"detail": str(exc)}, status)

    @app.get("/healthz")
    async def healthz():
        await asyncio.to_thread(app.state.store.ping)
        return {"status": "ok"}

    service = lambda request: request.app.state.service
    app.include_router(api(service, actor))
    app.include_router(web(service, actor, lambda request: request.app.state.report, demo))
    app.mount("/static", StaticFiles(directory=Path(__file__).parent / "frontend" / "static"), name="static")
    if settings.nicegui:
        from src.frontend.routes.alternate import mount_alternate

        mount_alternate(app, lambda: app.state.service)
    return app
