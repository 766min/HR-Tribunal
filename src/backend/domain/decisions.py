from src.common.errors import InvalidInput


# 카드가 가질 수 있는 상태예요. 첫 번째 묶음만 처리 중이에요.
ACTIVE = ("screening", "queued")


TERMINAL = ("published", "rejected", "check_required", "screening_failed", "experiment", "deleted")


HANDOFF_THRESHOLD = 0.75


def require_decision(actor: str, reason: str) -> None:
    if not actor.strip() or not reason.strip() or len(reason) > 500:
        raise InvalidInput("Reviewer and a reason of at most 500 characters are required")


def needs_human(coverage: float, conflict: bool, verified: bool, threshold: float = HANDOFF_THRESHOLD) -> bool:
    return coverage < threshold or conflict or not verified


def recommend(coverage: float, conflicts: list[str]) -> str:
    return "manual_review" if needs_human(coverage, bool(conflicts), True) else "interview_draft"
