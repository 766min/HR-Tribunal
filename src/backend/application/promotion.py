from collections.abc import Awaitable, Callable

from src.backend.application.experiments import promotion_gate


async def promote_if_passed(
    version: str,
    results: list[dict],
    set_production: Callable[[str], Awaitable[None]],
) -> bool:
    if not promotion_gate(version, results):
        return False
    await set_production(version)
    return True
