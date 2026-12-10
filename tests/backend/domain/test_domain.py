import pytest

from src.backend.domain.assessment import validate_review
from src.backend.domain.decisions import needs_human, recommend, require_decision
from src.common.errors import InvalidInput
from src.backend.domain.models import Review
from src.backend.domain.reconciliation import accept_revision, should_discuss


def test_scoring_requires_verified_id():
    with pytest.raises(ValueError):
        validate_review(Review("api", 3, "outside evidence"), ("api",), {})

def test_discussion_rules_live_in_domain():
    assert should_discuss(["api"], 1) and not should_discuss(["api"], 2) and not should_discuss([], 0)
    before = Review("api", 3, "p1:quote") 
    assert accept_revision(before, Review("api", 1, "p1:quote", "No metric in the quote."), ["api"])
    assert not accept_revision(before, Review("api", 1, "p1:quote", ""), ["api"])
    assert not accept_revision(before, Review("api", 1, "p1:quote", "Reason"), [])
    assert recommend(1.0, []) == "interview_draft" and recommend(1.0, ["api"]) == "manual_review"
    with pytest.raises(InvalidInput):
        require_decision("kim", " ")

def test_handoff_requires_enough_verified_evidence():
    assert needs_human(0.8, True, True)
    assert needs_human(1.0, False, False)
    assert not needs_human(0.8, False, True)
