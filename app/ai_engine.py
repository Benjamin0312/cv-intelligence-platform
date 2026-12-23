import os
import time
from typing import Literal
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.matching import Requirement, compute_match
from app.parser import extract_skills


class MatchItem(BaseModel):
    requirement: str
    status: Literal["matched", "partial", "missing"]
    evidence: str
    weight: float = Field(default=1.0, ge=0.5, le=3.0)


class InterviewQuestion(BaseModel):
    category: Literal["technical", "behavioral", "gap_probe"]
    question: str
    focus_area: str


class AIAnalysisResult(BaseModel):
    cv_skills: list[str]
    job_requirements: list[str]
    score: float = Field(ge=0.0, le=100.0)
    summary: str
    breakdown: list[MatchItem]
    cv_improvements: list[str]
    interview_questions: list[InterviewQuestion]
    mode: Literal["gemini", "deterministic_fallback"]


def _build_fallback_result(
    cv_text: str, job_title: str, fallback_cv_skills: list[str], fallback_jd_skills: list[str], reason: str
) -> AIAnalysisResult:
    reqs = [
        Requirement(name=s, weight=1.0, required=True)
        for s in (fallback_jd_skills or ["Communication"])
    ]
    base = compute_match(fallback_cv_skills, reqs)
    return AIAnalysisResult(
        cv_skills=fallback_cv_skills,
        job_requirements=[r.name for r in reqs],
        score=base["score"],
        summary=f"Deterministic fallback mode ({reason}).",
        breakdown=[
            MatchItem(
                requirement=item["requirement"],
                status=(
                    item["status"]
                    if item["status"] in ("matched", "partial", "missing")
                    else "missing"
                ),
                evidence=item["evidence"],
                weight=item["weight"],
            )
            for item in base["breakdown"]
        ],
        cv_improvements=[
            "Add quantified outcomes (metrics, latency, scale) to your top 2-3 projects.",
            "Explicitly mention tools from the job ad where you have hands-on experience.",
        ],
        interview_questions=[
            InterviewQuestion(
                category="technical",
                question=f"Walk through a backend API you built and how you handled database reliability for {job_title}.",
                focus_area="System Design & Persistence",
            ),
            InterviewQuestion(
                category="behavioral",
                question="Tell me about a time you debugged a tricky production or Docker issue under a tight deadline.",
                focus_area="Ownership",
            ),
        ],
        mode="deterministic_fallback",
    )


def analyze_with_ai(
    cv_text: str, job_description: str, job_title: str, company: str
) -> AIAnalysisResult:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    fallback_cv_skills = extract_skills(cv_text)
    fallback_jd_skills = extract_skills(job_description)

    if not api_key:
        return _build_fallback_result(
            cv_text,
            job_title,
            fallback_cv_skills,
            fallback_jd_skills,
            "GEMINI_API_KEY not set",
        )

    client = genai.Client(api_key=api_key)
    prompt = f"""
You are a technical recruiter and career intelligence engine.
Analyze the candidate's CV against the job posting for {job_title} at {company or 'the company'}.

Rules:
- Distinguish direct matches, partial/transferable matches, and missing requirements.
- Ground every evidence note in actual text from the CV.
- Compute an explainable weighted score (0-100) aligned with the breakdown.
- Provide 3-5 concrete CV rewrite/improvement suggestions.
- Provide 4-6 interview questions (technical, behavioral, and gap_probe for missing skills).

CV TEXT:
{cv_text[:12000]}

JOB DESCRIPTION:
{job_description[:8000]}
"""

    primary_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    fallback_models = [
        m.strip()
        for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-2.5-flash-lite,gemini-2.0-flash").split(",")
        if m.strip()
    ]
    model_candidates = list(dict.fromkeys([primary_model, *fallback_models]))

    last_error = "unknown Gemini error"
    for model_name in model_candidates:
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=AIAnalysisResult,
                        temperature=0.2,
                    ),
                )
                parsed = AIAnalysisResult.model_validate_json(response.text)
                parsed.mode = "gemini"
                return parsed
            except Exception as exc:
                last_error = f"{model_name}: {type(exc).__name__}"
                msg = str(exc)
                if ("503" in msg or "UNAVAILABLE" in msg or "429" in msg) and attempt == 0:
                    time.sleep(1.5)
                    continue
                break

    return _build_fallback_result(
        cv_text,
        job_title,
        fallback_cv_skills,
        fallback_jd_skills,
        f"Gemini temporary error ({last_error})",
    )