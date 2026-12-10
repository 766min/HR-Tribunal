import asyncio
from dataclasses import asdict
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from src.backend.application.ports import ReviewModel
from src.backend.domain.assessment import RUBRICS, interview_questions, validate_reviews
from src.backend.domain.decisions import recommend
from src.backend.domain.models import Evidence, Review
from src.backend.domain.reconciliation import accept_revision, disagreements, evidence_coverage, should_discuss


class State(TypedDict, total=False):
    role: str
    rubric: str
    facts: list[dict]
    technical: list[dict]
    people: list[dict]
    attempts: int
    conflicts: list[str]
    discussion: list[dict]
    coverage: float
    recommendation: str
    questions: list[str]


async def reviewed(model, reviewer, criteria, facts, rubric, peer=None):
    items = await model.review(reviewer, criteria, facts, rubric, peer)
    validate_reviews(items, criteria, facts)
    return items


def build_graph(model: ReviewModel, saver):
    """노드는 상태만 넘겨요. 적용할 심사 규칙은 src.backend.domain에 있어요."""

    def verify_document(state: State):
        seen = {}
        for item in state["facts"]:
            fact = Evidence(**item)
            if fact.page >= 1 and fact.quote.strip():
                seen.setdefault(fact.key, item)
        return {"facts": list(seen.values())}

    def fact_checkpoint(state: State):
        # 재심사는 여기서 시작해요. aupdate_state(as_node="fact_checkpoint")로 새 심사 흐름의 초기 상태를 채워요.
        return {"facts": state["facts"], "attempts": 0}

    async def review(state: State, reviewer: str):
        rows = await reviewed(
            model, reviewer, RUBRICS[state["role"]], [Evidence(**item) for item in state["facts"]],
            state["rubric"],
        )
        return {reviewer: [asdict(row) for row in rows]}

    async def technical(state: State):
        return await review(state, "technical")

    async def people(state: State):
        return await review(state, "people")

    def reconcile(state: State):
        tech = [Review(**row) for row in state["technical"]]
        hr = [Review(**row) for row in state["people"]]
        return {"conflicts": disagreements(tech, hr), "coverage": evidence_coverage(tech, hr)}

    async def discuss(state: State):
        facts = [Evidence(**item) for item in state["facts"]]
        updates = {"attempts": state["attempts"] + 1}
        reviewers = ("technical", "people")
        results = await asyncio.gather(*(
            reviewed(model, reviewer, RUBRICS[state["role"]], facts, state["rubric"],
                     [Review(**row) for row in state[other]])
            for reviewer, other in (reviewers, reviewers[::-1])
        ))
        changes = []
        for reviewer, proposed in zip(reviewers, results, strict=True):
            prior = {row["criterion"]: Review(**row) for row in state[reviewer]}
            for item in proposed:
                old = prior[item.criterion]
                if accept_revision(old, item, state["conflicts"]):
                    prior[item.criterion] = item
                    changes.append({"reviewer": reviewer, "criterion": item.criterion,
                                    "before": old.score, "after": item.score,
                                    "evidence": item.evidence, "rationale": item.rationale})
            updates[reviewer] = [asdict(row) for row in prior.values()]
        updates["discussion"] = [*state.get("discussion", []), {"round": updates["attempts"], "changes": changes}]
        return updates

    def route(state: State):
        return "discuss" if should_discuss(state["conflicts"], state["attempts"]) else "dossier"

    def dossier(state: State):
        return {"recommendation": recommend(state["coverage"], state["conflicts"]),
                "questions": interview_questions(state["role"], state["conflicts"])}

    # 문서 검사는 별도 하위 그래프로 묶어요. 심사 흐름을 바꾸지 않고 문서 검사를 더 넣을 수 있어요.
    team = StateGraph(State)
    team.add_node("validate_evidence", verify_document)
    team.add_edge(START, "validate_evidence")
    team.add_edge("validate_evidence", END)

    graph = StateGraph(State)
    for node in (fact_checkpoint, technical, people, reconcile, discuss, dossier):
        graph.add_node(node.__name__, node)
    graph.add_node("document_review_team", team.compile())
    graph.add_edge(START, "document_review_team")
    graph.add_edge("document_review_team", "fact_checkpoint")
    graph.add_edge("fact_checkpoint", "technical")
    graph.add_edge("fact_checkpoint", "people")
    graph.add_edge(["technical", "people"], "reconcile")
    graph.add_conditional_edges("reconcile", route, ["discuss", "dossier"])
    graph.add_edge("discuss", "reconcile")
    graph.add_edge("dossier", END)
    return graph.compile(checkpointer=saver)
