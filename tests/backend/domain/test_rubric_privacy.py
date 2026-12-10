from src.backend.application.intake import extract_evidence
from src.backend.domain.assessment import RUBRICS


def test_rubric_uses_role_and_excludes_tagged_personal_fields():
    assert "api" in RUBRICS["backend"] and "api" not in RUBRICS["data"]
    assert "data quality" in RUBRICS["data"]
    assert extract_evidence(["학교: Example Academy\n전화: 010-1234-5678"]) == []
