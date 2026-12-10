from src.backend.application.experiments import promotion_gate, run_demo_experiments
from src.backend.adapters.outbound.fixed_model import FixedModel


async def test_experiments_are_reproducible_and_split_calibration():
    report = await run_demo_experiments(FixedModel())
    assert [row["calls"] for row in report["debate"]] == [2, 4, 4]
    assert {row["position"] for row in report["portfolio"]} == {"front", "middle", "end"}
    assert report["handoff"]["threshold"] == 0.75
    assert report["handoff"]["held_out"]["error_rate"] == 0


def test_gate_is_version_specific_and_fails_closed():
    assert not promotion_gate("v2", [])
    assert not promotion_gate("v2", [{"version": "v1", "passed": True}])
    assert not promotion_gate("v2", [{"version": "v2", "passed": False}])
    assert promotion_gate("v2", [{"version": "v2", "passed": True}])


async def test_gate_prevents_failed_external_write():
    from src.backend.application.promotion import promote_if_passed

    applied = []

    async def set_production(version):
        applied.append(version)

    assert not await promote_if_passed("3", [{"version": "3", "passed": False}], set_production)
    assert await promote_if_passed("3", [{"version": "3", "passed": True}], set_production)
    assert applied == ["3"]
