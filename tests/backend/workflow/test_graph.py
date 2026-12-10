import pytest
from langgraph.checkpoint.memory import InMemorySaver

from src.backend.domain.models import Review
from src.backend.adapters.outbound.fixed_model import FixedModel
from src.backend.workflow.workflow import Workflow


FACTS = [{"page": 1, "quote": "Built a production API with tests."}]

@pytest.mark.parametrize("rationale", ["The quote shows tests without impact metrics.", ""])
async def test_consensus_may_use_same_verified_quote(rationale):
    class Model(FixedModel):
        async def review(self, reviewer, criteria, evidence, rubric, peer):
            rows = await super().review(reviewer, criteria, evidence, rubric, peer)
            if reviewer == "technical" and peer is None:
                return [Review(r.criterion, 3, r.evidence) if r.criterion == "api" else r for r in rows]
            if reviewer == "people" and peer is None:
                return [Review(r.criterion, 1, r.evidence) if r.criterion == "api" else r for r in rows]
            return [Review(r.criterion, 1, r.evidence, rationale)
                    if r.criterion == "api" else r for r in rows]

    async def record(_):
        pass

    result = await Workflow(Model(), InMemorySaver()).run("agreement", "backend", "v1", FACTS, record)
    if not rationale:
        assert result["technical"][0]["score"] == 3
        assert result["attempts"] == 2 and result["conflicts"] == ["api"]
        assert all(not item["changes"] for item in result["discussion"])
        return
    assert result["technical"][0]["score"] == 1
    assert result["attempts"] == 1 and result["conflicts"] == []
    change, = result["discussion"][0]["changes"]
    assert (change["before"], change["after"]) == (3, 1)
    assert change["evidence"] == result["technical"][0]["evidence"]



class DisagreeModel(FixedModel):
    def __init__(self):
        self.independent = 0
        self.peer = 0

    async def review(self, reviewer, criteria, evidence, rubric, peer):
        if peer is None:
            self.independent += 1
        else:
            self.peer += 1
        return [Review(c, 3 if reviewer == "technical" else 0, evidence[0].key)
                if c == "api" else Review(c, 0, "") for c in criteria]


async def test_graph_two_round_limit_and_independent_first():
    model = DisagreeModel()
    flow = Workflow(model, InMemorySaver())
    nodes = []

    async def record(node):
        nodes.append(node)

    row = await flow.run("synthetic", "backend", "v1", FACTS, record)
    assert model.independent == 2 and model.peer == 4
    assert nodes.count("discuss") == 2
    assert row["conflicts"] == ["api"] and row["recommendation"] == "manual_review"
