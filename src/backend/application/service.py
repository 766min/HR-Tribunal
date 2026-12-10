import asyncio
from dataclasses import asdict, replace
from hashlib import sha256
import json
import logging
from time import time

from src.backend.application.intake import extract_evidence
from src.backend.domain.assessment import RUBRICS
from src.backend.domain.decisions import ACTIVE, TERMINAL, require_decision
from src.common.errors import Conflict, DomainError, InvalidInput, Unavailable, UpstreamFailed
from src.backend.application.ports import (
    DriveSource, Intake, NotDelivered, Publisher, SalaryBand, ScreeningRepository, Submission, WorkflowRunner,
)


logger = logging.getLogger(__name__)
REPLAYABLE = ("pending_approval", "queued", "published", "rejected", "check_required")


def failure(exc: BaseException, stage: str, attempt: int) -> dict:
    """심사자에게 보여 줄 오류 설명이에요. 전체 오류 추적 정보는 로그에 남겨요."""
    return {"type": type(exc).__name__, "message": str(exc)[:200], "stage": stage, "attempt": attempt}


class ScreeningService:
    def __init__(
        self, store: ScreeningRepository, workflow: WorkflowRunner, publisher: Publisher, *,
        drive: DriveSource | None = None, salary: SalaryBand | None = None,
        require_reviewed_redaction: bool = False, clock=time, lease: int = 300,
        max_attempts: int = 3, retry_delay: int = 30, retention_days: int = 180,
    ):
        self.store = store
        self.workflow = workflow
        self.publisher = publisher
        self.drive = drive
        self.salary = salary
        self.require_reviewed_redaction = require_reviewed_redaction
        self.clock = clock
        self.lease = lease
        self.max_attempts = max_attempts
        self.retry_delay = retry_delay
        self.retention_days = retention_days

    def now(self) -> int:
        return int(self.clock())

    def check_redaction(self, reviewed_redaction: bool) -> None:
        """사람이 개인정보 가림을 확인한 뒤에만 지원자 글을 외부로 보내요."""
        if self.require_reviewed_redaction and reviewed_redaction is not True:
            raise InvalidInput("Review document redaction before external processing")

    async def submit(self, intake: Intake) -> dict:
        if intake.role not in RUBRICS:
            raise InvalidInput("Unknown role")
        if (intake.years is None) != (intake.desired_krw is None):
            raise InvalidInput("Provide both years and desired_krw")
        self.check_redaction(intake.reviewed_redaction)
        if intake.pages is None:
            if self.drive is None:
                raise Unavailable("Drive connection is unavailable")
            try:
                submission = await self.drive.read(intake.source, intake.role)
            except DomainError:
                raise
            except Exception as exc:
                logger.exception("Drive read failed")
                raise UpstreamFailed("Drive read failed") from exc
        else:
            content = json.dumps(intake.pages, ensure_ascii=False)
            submission = Submission(intake.source, sha256(content.encode()).hexdigest(), intake.role, intake.pages)
        submission = replace(submission, years=intake.years, desired_krw=intake.desired_krw,
                             reviewed_redaction=intake.reviewed_redaction)
        thread_id = submission.key[:24]
        if await asyncio.to_thread(self.store.exists, thread_id):
            # 파일, 직무, 희망 연봉 입력이 같으면 연봉 도구를 다시 부르지 않아도 돼요.
            row = await self.start(submission)
            return {"thread_id": row["id"], "status": row["status"], "salary_context": row.get("compensation")}
        compensation = None
        if intake.years is not None:
            if self.salary is None:
                raise Unavailable("Salary MCP is unavailable")
            try:
                compensation = await self.salary.check(intake.years, intake.desired_krw)
            except Exception as exc:
                logger.exception("Salary band call failed")
                raise UpstreamFailed("Salary band tool failed") from exc
        row = await self.start(submission, compensation)
        return {"thread_id": row["id"], "status": row["status"], "salary_context": compensation}

    async def start(self, submission: Submission, compensation: dict | None = None) -> dict:
        """심사를 대기열에 넣어요. 여기서는 입력만 저장하고, 워커가 심사를 실행해요."""
        if submission.role not in RUBRICS:
            raise InvalidInput("Unknown role")
        self.check_redaction(submission.reviewed_redaction)
        body = {
            "role": submission.role, "rubric": "v1", "parent": None,
            "reviewed_redaction": submission.reviewed_redaction,
            # 심사 카드에 근거를 한 벌만 저장해요. 다시 심사할 때는 이 근거에서 시작해요.
            "facts": [asdict(item) for item in extract_evidence(submission.pages)],
        }
        if compensation is not None:
            body["compensation"] = compensation
        thread_id = submission.key[:24]
        await asyncio.to_thread(self.store.reserve, thread_id, submission.key, body, False)
        return await self.get(thread_id)

    async def process_one(self) -> str | None:
        job = await asyncio.to_thread(self.store.claim_screening, self.now(), self.lease)
        if job is None:
            return None
        thread_id, body, attempt = job["id"], job["body"], job["attempts"]

        async def record(step):
            await asyncio.to_thread(self.store.event, thread_id, step)

        try:
            self.check_redaction(body.get("reviewed_redaction", False))
            run = self.workflow.fork if body.get("parent") else self.workflow.run
            result = await run(thread_id, body["role"], body["rubric"], body["facts"], record)
        except Exception as exc:
            logger.error("Screening %s failed on attempt %s (%s)", thread_id, attempt, type(exc).__name__)
            error = failure(exc, "workflow", attempt)
            if self.require_reviewed_redaction:
                error["message"] = "Screening failed"
            body = {**body, "error": error}
            terminal = isinstance(exc, DomainError) or attempt >= self.max_attempts
            status = "screening_failed" if terminal else "screening"
            retry_at = 0 if terminal else self.now() + self.retry_delay * 2 ** (attempt - 1)
            if not await asyncio.to_thread(self.store.write, thread_id, status, body, retry_at=retry_at, attempt=attempt):
                return None
            progress = status if terminal else "retry_scheduled"
            await record(progress)
            return progress
        status = "experiment" if body.get("parent") else "pending_approval"
        body.pop("error", None)
        if not await asyncio.to_thread(self.store.write, thread_id, status, {**body, **result}, attempt=attempt):
            return None
        await record(status)
        return status

    async def get(self, thread_id):
        return await asyncio.to_thread(self.store.read, thread_id)

    async def list(self):
        return await asyncio.to_thread(self.store.read)

    async def events(self, thread_id, after, *, poll: float = 1.0, limit: float = 300.0):
        """저장된 진행 기록을 순서대로 보내요. 최종 상태에 도달하거나 `limit`초가 지나면 끝나고, 요청한 쪽이 다시 연결해요."""
        deadline = asyncio.get_running_loop().time() + limit
        while True:
            row = await self.get(thread_id)
            for seq, event in await asyncio.to_thread(self.store.events, thread_id, after):
                after = seq
                yield "progress", seq, event
            if row["status"] in TERMINAL:
                yield "end", None, {"status": row["status"]}
                return
            if asyncio.get_running_loop().time() >= deadline:
                return
            yield "heartbeat", None, None
            await asyncio.sleep(poll)

    async def decide(self, thread_id, version, actor, approve, reason):
        require_decision(actor, reason)
        await asyncio.to_thread(self.store.decide, thread_id, version, actor, approve, reason)
        return await self.get(thread_id)

    async def reopen(self, thread_id, version):
        await asyncio.to_thread(self.store.reopen, thread_id, version)
        return await self.get(thread_id)

    async def fork(self, thread_id, rubric):
        dossier = await self.get(thread_id)
        if dossier["status"] not in REPLAYABLE or dossier["isolated"] or rubric not in {"v1", "v2"}:
            raise Conflict("Only completed primary reviews can be replayed against a supported rubric")
        self.check_redaction(dossier.get("reviewed_redaction", False))
        # 같은 카드와 채점 기준은 항상 같은 분기로 이어져요. 여러 번 눌러도 심사가 더 생기지 않아요.
        if not callable(getattr(self.workflow, "fork", None)):
            raise Unavailable("Workflow replay is not configured")
        key = sha256(f"fork\0{thread_id}\0{rubric}".encode()).hexdigest()
        body = {"role": dossier["role"], "rubric": rubric, "parent": thread_id,
                "reviewed_redaction": dossier.get("reviewed_redaction", False), "facts": dossier["facts"]}
        await asyncio.to_thread(self.store.reserve, key[:24], key, body, True)
        return await self.get(key[:24])

    async def publish_one(self) -> str | None:
        item = await asyncio.to_thread(self.store.claim_publication, self.now(), self.lease)
        if item is None:
            return None
        key, thread_id, attempt = item["key"], item["dossier_id"], item["attempts"]
        dossier = await self.get(thread_id)
        try:
            self.check_redaction(dossier.get("reviewed_redaction", False))
        except InvalidInput as exc:
            await asyncio.to_thread(self.store.finish, key, thread_id, "check_required", None, str(exc))
            return "check_required"
        if item["ambiguous"]:
            # 앞서 보낸 요청이 발행 도구에 도착했을 수 있어요. 기존 페이지를 조회하고 새 페이지를 또 만들지 않아요.
            try:
                url = await self.publisher.find(key)
            except Exception as exc:
                logger.exception("Publication lookup %s failed", key)
                return await self._retry(key, thread_id, attempt, exc, ambiguous=True)
            if url:
                await asyncio.to_thread(self.store.finish, key, thread_id, "published", url)
                return "published"
            return await self._retry(key, thread_id, attempt, None, ambiguous=True)
        try:
            url = await self.publisher.create(key, dossier)
        except NotDelivered as exc:
            logger.warning("Publication %s was not delivered: %s", key, exc)
            return await self._retry(key, thread_id, attempt, exc, ambiguous=False)
        except Exception as exc:
            logger.exception("Publication %s has an unknown outcome", key)
            try:
                url = await self.publisher.find(key)
            except Exception:
                logger.exception("Publication lookup %s failed", key)
                url = None
            if not url:
                return await self._retry(key, thread_id, attempt, exc, ambiguous=True)
        await asyncio.to_thread(self.store.finish, key, thread_id, "published", url)
        return "published"

    async def _retry(self, key, thread_id, attempt, exc, *, ambiguous):
        error = f"{type(exc).__name__}: {exc}"[:300] if exc else "Page not found after an unconfirmed send"
        if attempt >= self.max_attempts:
            # 자동 처리를 끝낸 실패 항목은 사람이 발행 결과를 확인하고 reconcile을 호출해요.
            await asyncio.to_thread(self.store.finish, key, thread_id, "check_required", None, error)
            return "check_required"
        retry_at = self.now() + self.retry_delay * 2 ** (attempt - 1)
        await asyncio.to_thread(self.store.retry_publication, key, retry_at, error, ambiguous)
        return "retry_scheduled"

    async def reconcile_publication(self, thread_id, actor):
        item = await asyncio.to_thread(self.store.pending_resolution, thread_id)
        try:
            url = await self.publisher.find(item["key"])
        except Exception as exc:
            logger.exception("Publication lookup %s failed", item["key"])
            raise UpstreamFailed("Publication lookup failed") from exc
        status = "published" if url else "check_required"
        await asyncio.to_thread(self.store.finish, item["key"], thread_id, status, url, None, actor)
        return status

    async def erase(self, thread_id):
        """지원자 정보가 담긴 카드와 재심사 기록, 그리고 다시 시작할 때 쓰는 저장 지점을 지워요."""
        row = await self.get(thread_id)
        if row["status"] in ACTIVE:
            raise Conflict("Wait until screening or publication finishes before deleting")
        children = [item for item in await self.list() if item.get("parent") == thread_id]
        if any(child["status"] in ACTIVE for child in children):
            raise Conflict("Wait until the replay finishes before deleting")
        for target in [child["id"] for child in children] + [thread_id]:
            await asyncio.to_thread(self.store.erase, target)
            await self.workflow.delete(target)

    async def purge_expired(self) -> int:
        before = self.now() - self.retention_days * 86_400
        removed = 0
        for thread_id in await asyncio.to_thread(self.store.expired, before):
            try:
                await self.erase(thread_id)
                removed += 1
            except Conflict:
                continue
        return removed
