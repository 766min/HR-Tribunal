import asyncio
from dataclasses import replace
import os
from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from src.common.errors import Conflict, InvalidInput, Unavailable, UpstreamFailed
from src.backend.application.ports import Intake, NotDelivered, Submission
from src.backend.adapters.outbound.fixed_model import FixedModel
from src.backend.adapters.outbound.demo_publisher import DemoPublisher
from src.backend.adapters.outbound.store import Store
from src.backend.workflow.workflow import Workflow
from src.backend.application.service import ScreeningService


PAGES = ["Production API integration and validation.\nReliability testing for timeout recovery.\n"
         "Collaboration with SRE teams.\nMeasured outcomes of the release."]
DRAFT = Submission("demo", "rev", "backend", PAGES)


class Clock:
    def __init__(self):
        self.value = 1_000_000

    def __call__(self):
        return self.value


class LostResponse(DemoPublisher):
    """페이지를 만든 다음 응답을 잃어버려요."""

    def __init__(self, searchable):
        super().__init__()
        self.searchable = searchable
        self.creates = 0

    async def create(self, key, dossier):
        self.creates += 1
        await super().create(key, dossier)
        raise TimeoutError

    async def find(self, key):
        return await super().find(key) if self.searchable else None


class ReplayRunner(Workflow):
    async def fork(self, branch, role, rubric, facts, record):
        return await self.run(branch, role, rubric, facts, record)


def build(tmp_path, publisher=None, model=None, **options):
    clock = Clock()
    service = ScreeningService(Store(str(tmp_path / "dossiers.sqlite"), clock=clock), ReplayRunner(model or FixedModel(), InMemorySaver()),
                               publisher or DemoPublisher(), clock=clock, **options)
    return service, clock


async def drain(service):
    while await service.process_one() is not None:
        pass


async def screened(service, submission=DRAFT):
    row = await service.start(submission)
    assert row["status"] == "screening"
    await drain(service)
    return await service.get(row["id"])


@pytest.mark.parametrize("searchable", [True, False])
async def test_publication_duplicate_and_loss(tmp_path, searchable):
    publisher = LostResponse(searchable)
    service, clock = build(tmp_path, publisher)
    record = await screened(service)
    repeat = await service.start(DRAFT)
    assert record["id"] == repeat["id"] and record["status"] == "pending_approval"
    review = record["id"], "1", "tester", True, "Evidence checked"
    assert all(row["status"] == "queued" for row in await asyncio.gather(service.decide(*review), service.decide(*review)))
    results = await asyncio.gather(service.publish_one(), service.publish_one())
    assert results.count(None) == 1
    if not searchable:
        # 발행 여부를 알 수 없어요. 나중에 페이지를 다시 조회하고 두 번 보내지 않아요.
        assert "retry_scheduled" in results
        while (status := await service.publish_one()) != "check_required":
            assert status in {None, "retry_scheduled"}
            clock.value += 3600
    row = await service.get(record["id"])
    assert row["status"] == ("published" if searchable else "check_required")
    assert publisher.creates == 1
    if not searchable:
        assert row["publication"]["attempts"] == 3 and row["publication"]["last_error"]
        assert await service.reconcile_publication(record["id"], "lee") == "check_required"
        assert (await service.get(record["id"]))["publication"]["reconciled_by"] == "lee"


async def test_undelivered_send_is_retried_with_backoff(tmp_path):
    class Flaky(DemoPublisher):
        calls = 0

        async def create(self, key, dossier):
            self.calls += 1
            if self.calls == 1:
                raise NotDelivered("connection refused")
            return await super().create(key, dossier)

    publisher = Flaky()
    service, clock = build(tmp_path, publisher)
    row = await screened(service)
    await service.decide(row["id"], "1", "kim", True, "checked")
    assert await service.publish_one() == "retry_scheduled"
    assert await service.publish_one() is None
    clock.value += 30
    assert await service.publish_one() == "published" and publisher.calls == 2


async def test_failed_screening_is_retried_and_cause_is_kept(tmp_path):
    class Broken(FixedModel):
        failures = 1

        async def review(self, *args):
            if self.failures:
                self.failures -= 1
                raise TimeoutError("model timed out")
            return await super().review(*args)

    model = Broken()
    service, clock = build(tmp_path, model=model)
    row = await service.start(DRAFT)
    assert await service.process_one() == "retry_scheduled"
    waiting = await service.get(row["id"])
    assert waiting["status"] == "screening" and waiting["error"]["type"] == "TimeoutError"
    clock.value += 30
    assert await service.process_one() == "pending_approval"
    assert "error" not in await service.get(row["id"])

    model.failures = 99
    other = await service.start(replace(DRAFT, revision="other"))
    for _ in range(3):
        await service.process_one()
        clock.value += 3600
    failed = await service.get(other["id"])
    assert failed["status"] == "screening_failed" and failed["screening_attempts"] == 3
    assert failed["error"] == {"type": "TimeoutError", "message": "model timed out", "stage": "workflow", "attempt": 3}
    model.failures = 0
    assert (await service.start(replace(DRAFT, revision="other")))["status"] == "screening"


async def test_abandoned_job_is_picked_up_after_its_lease(tmp_path):
    service, clock = build(tmp_path, lease=300)
    row = await service.start(DRAFT)
    assert service.store.claim_screening(clock(), 300)["id"] == row["id"]  # 이 워커는 여기서 멈춰요.
    assert await service.process_one() is None
    clock.value += 301
    assert await service.process_one() == "pending_approval"


async def test_fork_and_version_isolation(tmp_path):
    service, _ = build(tmp_path)
    record = await screened(service)
    queued = await service.fork(record["id"], "v2")
    assert queued["status"] == "screening" and (await service.fork(record["id"], "v2"))["id"] == queued["id"]
    await drain(service)
    experiment = await service.get(queued["id"])
    assert experiment["facts"] == record["facts"] and experiment["technical"] != record["technical"]
    assert experiment["parent"] == record["id"] and experiment["status"] == "experiment"
    for row, version in [(record, "0"), (experiment, experiment["version"])]:
        with pytest.raises(Conflict):
            await service.decide(row["id"], version, "reviewer", True, "check")


async def test_rejected_card_can_be_reopened_as_new_version(tmp_path):
    service, _ = build(tmp_path)
    row = await screened(service)
    await service.decide(row["id"], "1", "kim", False, "Missing evidence")
    with pytest.raises(Conflict):
        await service.decide(row["id"], "1", "lee", True, "Changed my mind")
    reopened = await service.reopen(row["id"], "1")
    assert reopened["status"] == "pending_approval" and reopened["version"] == "2"
    with pytest.raises(Conflict):
        await service.reopen(row["id"], "1")
    approved = await service.decide(row["id"], "2", "lee", True, "Evidence found on page 1")
    assert approved["status"] == "queued" and approved["approval"]["actor"] == "lee"
    assert [item["decision"] for item in approved["approvals"]] == ["rejected", "approved"]


async def test_progress_stream_ends_at_final_status(tmp_path):
    service, _ = build(tmp_path)
    row = await screened(service)
    await service.decide(row["id"], "1", "kim", False, "Not a fit")
    items = [item async for item in service.events(row["id"], 0, poll=0)]
    assert items[-1] == ("end", None, {"status": "rejected"})
    assert [kind for kind, *_ in items].count("progress") == len(await asyncio.to_thread(service.store.events, row["id"], 0))


async def test_unreviewed_history_cannot_be_replayed_or_published_externally(tmp_path):
    local, _ = build(tmp_path)
    old = await screened(local)
    await local.decide(old["id"], "1", "reviewer", True, "checked locally")
    external = ScreeningService(local.store, local.workflow, local.publisher, require_reviewed_redaction=True)
    with pytest.raises(InvalidInput, match="redaction"):
        await external.start(DRAFT)
    with pytest.raises(InvalidInput, match="redaction"):
        await external.fork(old["id"], "v2")
    assert await external.publish_one() == "check_required" and not local.publisher.pages
    reviewed = await screened(external, replace(DRAFT, reviewed_redaction=True))
    assert reviewed["id"] != old["id"] and reviewed["reviewed_redaction"] is True
    await external.decide(reviewed["id"], "1", "reviewer", True, "redaction reviewed")
    assert await external.publish_one() == "published"


async def test_submit_reads_ports_once_per_card(tmp_path):
    class Salary:
        calls = 0

        async def check(self, years, desired_krw):
            self.calls += 1
            return {"minimum": 50_000_000, "maximum": 85_000_000, "above_band": desired_krw > 85_000_000}

    class Drive:
        async def read(self, file_id, role):
            if file_id == "broken":
                raise RuntimeError("socket closed")
            return Submission(file_id, "sha", role, PAGES)

    salary = Salary()
    service, _ = build(tmp_path, drive=Drive(), salary=salary)
    first = await service.submit(Intake("file-1", "backend", years=4, desired_krw=90_000_000))
    again = await service.submit(Intake("file-1", "backend", years=4, desired_krw=90_000_000))
    assert first["thread_id"] == again["thread_id"] and salary.calls == 1
    assert again["salary_context"]["above_band"] is True
    other = await service.submit(Intake("file-1", "backend", years=4, desired_krw=60_000_000))
    assert other["thread_id"] != first["thread_id"]
    with pytest.raises(UpstreamFailed):
        await service.submit(Intake("broken", "backend"))
    with pytest.raises(InvalidInput):
        await service.submit(Intake("file-1", "backend", years=4))
    offline = ScreeningService(service.store, service.workflow, service.publisher)
    with pytest.raises(Unavailable):
        await offline.submit(Intake("file-1", "backend"))


async def test_erase_removes_candidate_data_and_retention_purges(tmp_path):
    service, clock = build(tmp_path)
    row = await screened(service)
    branch = await service.fork(row["id"], "v2")
    await drain(service)
    await service.decide(row["id"], "1", "kim", False, "Not a fit")
    await service.erase(row["id"])
    for thread_id in (row["id"], branch["id"]):
        erased = await service.get(thread_id)
        assert erased["status"] == "deleted" and "facts" not in erased and "technical" not in erased
        assert await asyncio.to_thread(service.store.events, thread_id, 0) == []
        assert not (await service.workflow.graph.aget_state(service.workflow.config(thread_id))).values
    assert (await service.get(row["id"]))["approvals"][0]["actor"] == "kim"

    busy = await service.start(replace(DRAFT, revision="busy"))
    with pytest.raises(Conflict):
        await service.erase(busy["id"])  # 워커가 지금 이 항목에 쓰고 있을 수 있어요.
    await drain(service)
    await service.erase(busy["id"])
    kept = await screened(service, replace(DRAFT, revision="later"))
    assert await service.purge_expired() == 0
    clock.value += 181 * 86_400
    assert await service.purge_expired() == 1
    assert (await service.get(kept["id"]))["status"] == "deleted"


@pytest.mark.postgres
async def test_postgres_restart():
    dsn = os.getenv("HR_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("HR_TEST_DATABASE_URL is unset")
    publisher = LostResponse(True)
    source = Submission(uuid4().hex, "rev", "backend", PAGES)
    options = {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    async with AsyncConnectionPool(dsn, kwargs=options, open=False) as pool:
        saver = AsyncPostgresSaver(pool)
        await saver.setup()
        store = Store(dsn)
        service = ScreeningService(store, Workflow(FixedModel(), saver), publisher)
        row = await screened(service, source)
        await service.decide(row["id"], "1", "reviewer", True, "evidence seen")
        store.close()
    async with AsyncConnectionPool(dsn, kwargs=options, open=False) as pool:
        store = Store(dsn)
        service = ScreeningService(store, ReplayRunner(FixedModel(), AsyncPostgresSaver(pool)), publisher)
        assert (await service.get(row["id"]))["status"] == "queued"
        branch = await service.fork(row["id"], "v2")
        await drain(service)
        assert (await service.get(branch["id"]))["technical"] != row["technical"]
        assert await service.publish_one() == "published"
        assert publisher.creates == 1
        await service.erase(branch["id"])
        assert (await service.get(branch["id"]))["status"] == "deleted"
        store.close()
