from src.backend.domain.models import Review


MAX_ROUNDS = 2


CONFLICT_GAP = 2


def disagreements(technical: list[Review], people: list[Review]) -> list[str]:
    scores = {item.criterion: item.score for item in technical}
    return [item.criterion for item in people if abs(scores[item.criterion] - item.score) >= CONFLICT_GAP]


def evidence_coverage(technical: list[Review], people: list[Review]) -> float:
    def cited(rows):
        return {row.criterion for row in rows if row.score and row.evidence}
    return len(cited(technical) & cited(people)) / len(technical)


def should_discuss(conflicts: list[str], rounds: int) -> bool:
    return bool(conflicts) and rounds < MAX_ROUNDS


def accept_revision(before: Review, after: Review, conflicts: list[str]) -> bool:
    """의견이 갈린 항목에서 인용과 이유가 있는 수정 점수만 반영해요."""
    return (after.criterion in conflicts and after.score != before.score
            and bool(after.evidence) and bool(after.rationale.strip()))
