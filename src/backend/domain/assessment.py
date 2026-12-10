from src.backend.domain.models import Evidence, Review


RUBRICS = {
    "backend": ("api", "reliability", "collaboration", "outcomes"),
    "data": ("data quality", "validation", "collaboration", "outcomes"),
}


def validate_review(review: Review, criteria: tuple[str, ...], evidence: dict[str, Evidence]) -> None:
    if review.criterion not in criteria or type(review.score) is not int or not 0 <= review.score <= 3:
        raise ValueError("Invalid review criterion or score")
    if review.score and review.evidence not in evidence:
        raise ValueError("Scored review must reference verified evidence")
    if review.evidence and review.evidence not in evidence:
        raise ValueError("Unknown evidence")
    if len(review.rationale) > 500:
        raise ValueError("Review rationale too long")


def validate_reviews(reviews: list[Review], criteria: tuple[str, ...], evidence: list[Evidence]) -> None:
    if sorted(item.criterion for item in reviews) != sorted(criteria):
        raise ValueError("Each criterion must appear exactly once")
    index = {item.key: item for item in evidence}
    for item in reviews:
        validate_review(item, criteria, index)


def interview_questions(role: str, conflicts: list[str]) -> list[str]:
    focus = conflicts + [item for item in RUBRICS[role] if item not in conflicts]
    return [f"{item} 관련 사례에서 맡은 역할, 검증 방법, 결과를 설명해 주세요." for item in focus[:3]]
