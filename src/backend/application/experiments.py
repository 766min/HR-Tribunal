import asyncio
from time import perf_counter

from src.backend.domain.decisions import needs_human
from src.backend.domain.models import Evidence
from src.backend.application.ports import USAGE


PUBLIC_FIXTURE = [
    "Name: Synthetic Candidate",
    "Built an API with documented request validation.",
    "Improved reliability by testing retries and timeouts.",
    "Led team collaboration through weekly design reviews.",
    "Measured outcomes after reducing average response time.",
]


def estimate_coverage(reviews):
    return sum(bool(item.evidence) for item in reviews) / len(reviews)


async def debate_experiment(model, facts, criteria, truth):
    async def evaluate(reviewer, peer=None):
        return await model.review(reviewer, criteria, facts, "v1", peer)

    def merge(results):
        return {criterion: next(
            (item.evidence for group in results for item in group
             if item.criterion == criterion and item.evidence), ""
        ) for criterion in criteria}

    async def run(strategy):
        initial = await asyncio.gather(evaluate("technical"), evaluate("people"))
        baseline = merge(initial)
        if strategy == "rule_merge":
            return initial, baseline, 2, baseline
        peer = strategy == "peer_debate"
        revised = await asyncio.gather(
            evaluate("technical", initial[1] if peer else None),
            evaluate("people", initial[0] if peer else None),
        )
        return initial, merge(revised), 4, baseline

    output = []
    for strategy in ("rule_merge", "independent_recheck", "peer_debate"):
        started = perf_counter()
        # 전략마다 새 사용량 집계기를 만들어요. gather가 시작한 작업들은 실행 문맥을 통해 같은 집계기를 써요.
        usage = {"input_tokens": 0, "output_tokens": 0}
        token = USAGE.set(usage)
        try:
            initial, result, calls, baseline = await run(strategy)
        finally:
            USAGE.reset(token)
        output.append({
            "strategy": strategy, "calls": calls, "usage": usage,
            "error_rate": sum(result[k] != truth[k] for k in truth) / len(truth),
            "reversals": sum(baseline[k] == truth[k] != result[k] for k in truth),
            "duration_ms": round((perf_counter() - started) * 1000, 2),
        })
    return output


async def portfolio_experiment(model):
    text = "Verified data quality by comparing source totals and audit logs."
    noise = [f"Unrelated portfolio paragraph {i}." for i in range(60)]
    facts = [Evidence(1, line) for line in noise]
    target = Evidence(2, text)
    results = []
    for position, index in (("front", 0), ("middle", 30), ("end", 60)):
        full = facts[:index] + [target] + facts[index:]
        for mode, candidates in (("full", full), ("retrieved", [x for x in full if "data quality" in x.quote])):
            reviews = await model.review("technical", ("data quality",), candidates, "v1", None)
            results.append({"position": position, "mode": mode, "retrieved": target in candidates,
                            "found": any(row.evidence == target.key for row in reviews),
                            "input_characters": sum(len(x.quote) for x in candidates)})
    return results


def handoff_experiment(calibration, held_out):
    if not calibration or not held_out:
        raise ValueError("Calibration and held-out cases are required")

    def measure(cases, threshold):
        accepted = [case for case in cases if not needs_human(*case[:3], threshold)]
        return {
            "coverage": len(accepted) / len(cases),
            "error_rate": sum(case[3] for case in accepted) / len(accepted) if accepted else None,
        }

    candidates = [(threshold, measure(calibration, threshold)) for threshold in (0.5, 0.75, 1.0)]
    eligible = [(threshold, report) for threshold, report in candidates if report["error_rate"] == 0]
    chosen = max(eligible, key=lambda row: row[1]["coverage"])[0] if eligible else 1.01
    return {"threshold": chosen, "calibration": measure(calibration, chosen),
            "held_out": measure(held_out, chosen)}


def promotion_gate(version, results):
    """평가를 명시적으로 마친 버전만 사용을 허용해요."""
    return bool(results) and all(
        row["version"] == version and row["passed"] is True for row in results
    )


async def run_demo_experiments(model):
    facts = [Evidence(1, line) for line in PUBLIC_FIXTURE[1:]]
    criteria = ("api", "reliability", "collaboration", "outcomes")
    truth = {criterion: fact.key for criterion, fact in zip(criteria, facts, strict=True)}
    debate = await debate_experiment(model, facts, criteria, truth)
    portfolio = await portfolio_experiment(model)
    handoff = handoff_experiment(
        [(0.5, False, True, True), (0.75, False, True, False), (1.0, True, True, True)],
        [(0.8, False, True, False), (1.0, False, False, True), (0.6, False, True, True)],
    )
    return {"debate": debate, "portfolio": portfolio, "handoff": handoff,
            "promotion_allowed": promotion_gate("v1", [{"version": "v1", "passed": debate[0]["error_rate"] == 0}])}
