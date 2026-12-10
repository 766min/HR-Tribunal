from src.backend.domain.models import Evidence
from src.backend.application.experiments import debate_experiment
from src.backend.adapters.outbound.fixed_model import FixedModel


async def test_debate_budget_and_baseline():
    facts = [Evidence(1, "Documented API with tests.")]
    report = await debate_experiment(FixedModel(), facts, ("api",), {"api": facts[0].key})
    assert [item["calls"] for item in report] == [2, 4, 4]
    assert report[0]["reversals"] == 0
