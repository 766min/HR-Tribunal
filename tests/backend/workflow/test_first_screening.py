from langgraph.checkpoint.memory import InMemorySaver

from src.backend.adapters.outbound.fixed_model import FixedModel
from src.backend.workflow.workflow import Workflow


async def test_fixed_screening_creates_review_card():
    steps = []

    async def record(step):
        steps.append(step)

    facts = [{"page": 1, "quote": "Built a production API with tests."}]
    row = await Workflow(FixedModel(), InMemorySaver()).run("first", "backend", "v1", facts, record)
    assert row["facts"] == facts
    assert row["technical"][0]["evidence"] and row["people"][0]["evidence"]
    assert len(row["questions"]) == 3
    assert set(steps[2:4]) == {"technical", "people"}
    assert steps[-2:] == ["reconcile", "dossier"]
