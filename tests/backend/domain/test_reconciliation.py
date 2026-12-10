from src.backend.domain.models import Review
from src.backend.domain.reconciliation import disagreements


def test_only_large_score_difference_is_escalated():
    technical = [Review("api", 3, "one"), Review("outcomes", 2, "two")]
    people = [Review("outcomes", 1, "two"), Review("api", 1, "one")]
    assert disagreements(technical, people) == ["api"]
