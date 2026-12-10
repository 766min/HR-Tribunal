import asyncio
import logging

from src.backend.application.ports import Screening


logger = logging.getLogger(__name__)


async def repeat(step, name: str, *, idle: float, error_delay: float):
    """작업 단계를 계속 반복해요. 할 일이 없으면 기다리고, 실패하면 로그를 남긴 뒤 잠시 쉬어요."""
    while True:
        try:
            result = await step()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("%s worker step failed", name)
            await asyncio.sleep(error_delay)
            continue
        if result is None:
            await asyncio.sleep(idle)


def workers(service: Screening, *, idle: float = 0.5, error_delay: float = 5.0, purge_every: float = 3600.0):
    """오래 걸리는 심사가 Notion 페이지 발행을 늦추지 않도록 심사와 발행을 따로 반복해요."""

    async def purge():
        removed = await service.purge_expired()
        if removed:
            logger.info("Retention removed %s cards", removed)
        return None

    return [
        repeat(service.process_one, "screening", idle=idle, error_delay=error_delay),
        repeat(service.publish_one, "publication", idle=idle, error_delay=error_delay),
        repeat(purge, "retention", idle=purge_every, error_delay=purge_every),
    ]
