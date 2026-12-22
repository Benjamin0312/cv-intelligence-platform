import pytest

from app.matching import Requirement, compute_match


def test_deterministic_match_with_transferable_skill():
    cv_skills = ["Python", "SQL", "MySQL", "REST APIs"]
    reqs = [
        Requirement("Python", weight=2.0),
        Requirement("PostgreSQL", weight=1.5),
        Requirement("Docker", weight=1.0),
    ]
    result = compute_match(cv_skills, reqs)
    assert result["score"] == pytest.approx(61.1, abs=0.2)
    by_name = {item["requirement"]: item for item in result["breakdown"]}
    assert by_name["Python"]["status"] == "matched"
    assert by_name["PostgreSQL"]["status"] == "partial"
    assert by_name["Docker"]["status"] == "missing"