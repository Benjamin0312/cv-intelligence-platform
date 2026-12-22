from dataclasses import dataclass


@dataclass(frozen=True)
class Requirement:
    name: str
    weight: float = 1.0
    required: bool = True


TRANSFERABLE_PAIRS: dict[tuple[str, str], str] = {
    ("mysql", "postgresql"): "Transferable relational SQL experience (MySQL -> PostgreSQL)",
    ("postgresql", "mysql"): "Transferable relational SQL experience (PostgreSQL -> MySQL)",
    ("fastapi", "flask"): "Transferable Python web API framework experience",
    ("flask", "fastapi"): "Transferable Python web API framework experience",
}


def compute_match(cv_skills: list[str], requirements: list[Requirement]) -> dict:
    normalized_cv = {s.strip().lower(): s.strip() for s in cv_skills if s.strip()}
    total_weight = sum(r.weight for r in requirements) or 1.0
    weighted_sum = 0.0
    items = []

    for req in requirements:
        key = req.name.strip().lower()
        if key in normalized_cv:
            m_val, status, evidence = 1.0, "matched", f"Direct match: {normalized_cv[key]}"
        else:
            transfer_note = next(
                (
                    note
                    for (src, dst), note in TRANSFERABLE_PAIRS.items()
                    if src in normalized_cv and dst == key
                ),
                None,
            )
            if transfer_note:
                m_val, status, evidence = 0.5, "partial", transfer_note
            else:
                m_val, status, evidence = 0.0, "missing", "No evidence found in CV"

        weighted_sum += req.weight * m_val
        items.append(
            {
                "requirement": req.name,
                "weight": req.weight,
                "match_value": m_val,
                "status": status,
                "evidence": evidence,
            }
        )

    score = round((weighted_sum / total_weight) * 100, 1)
    return {"score": score, "breakdown": items}