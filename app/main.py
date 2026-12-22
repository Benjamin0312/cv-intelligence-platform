from pathlib import Path
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai_engine import analyze_with_ai
from app.db import Base, engine, get_db
from app.matching import Requirement, compute_match
from app.models import ApplicationRecord, CVDocument, JobPosting
from app.parser import extract_text_from_file

app = FastAPI(title="CV & Job Intelligence Platform", version="1.0.0")

STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)


@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/v1/match/preview")
def match_preview(cv_skills: list[str], requirements: list[dict]):
    reqs = [
        Requirement(
            name=r["name"],
            weight=float(r.get("weight", 1.0)),
            required=bool(r.get("required", True)),
        )
        for r in requirements
    ]
    return compute_match(cv_skills, reqs)


@app.post("/api/v1/analyze")
async def analyze_application(
    job_title: str = Form(...),
    company: str = Form(""),
    job_description: str = Form(...),
    cv_text: str = Form(""),
    cv_file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    raw_cv = cv_text.strip()
    filename = "pasted_cv.txt"

    if cv_file and cv_file.filename:
        content = await cv_file.read()
        raw_cv = extract_text_from_file(cv_file.filename, content)
        filename = cv_file.filename

    if not raw_cv:
        raise HTTPException(
            status_code=400, detail="Please upload a CV file or paste CV text."
        )

    analysis = analyze_with_ai(
        cv_text=raw_cv,
        job_description=job_description,
        job_title=job_title,
        company=company,
    )

    breakdown_payload = [item.model_dump() for item in analysis.breakdown]
    questions_payload = [q.model_dump() for q in analysis.interview_questions]

    cv_doc = CVDocument(filename=filename, raw_text=raw_cv, skills_json=analysis.cv_skills)
    job_doc = JobPosting(
        title=job_title,
        company=company,
        raw_text=job_description,
        requirements_json=analysis.job_requirements,
    )
    db.add_all([cv_doc, job_doc])
    db.flush()

    record = ApplicationRecord(
        cv_id=cv_doc.id,
        job_id=job_doc.id,
        status="analyzed",
        compatibility_score=analysis.score,
        match_breakdown={
            "score": analysis.score,
            "summary": analysis.summary,
            "breakdown": breakdown_payload,
            "cv_improvements": analysis.cv_improvements,
            "interview_questions": questions_payload,
            "mode": analysis.mode,
        },
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "id": record.id,
        "job_title": job_title,
        "company": company,
        "mode": analysis.mode,
        "summary": analysis.summary,
        "cv_skills": analysis.cv_skills,
        "score": analysis.score,
        "breakdown": breakdown_payload,
        "cv_improvements": analysis.cv_improvements,
        "interview_questions": questions_payload,
        "status": record.status,
    }


@app.get("/api/v1/applications")
def list_applications(db: Session = Depends(get_db)):
    rows = db.query(ApplicationRecord).order_by(ApplicationRecord.id.desc()).all()
    return [
        {
            "id": r.id,
            "job_title": r.job.title,
            "company": r.job.company,
            "score": r.compatibility_score,
            "status": r.status,
            "updated_at": r.updated_at.isoformat() if r.updated_at else "",
        }
        for r in rows
    ]


class StatusUpdate(BaseModel):
    status: str


@app.patch("/api/v1/applications/{app_id}")
def update_status(app_id: int, payload: StatusUpdate, db: Session = Depends(get_db)):
    row = db.query(ApplicationRecord).filter(ApplicationRecord.id == app_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Application not found")
    row.status = payload.status
    db.commit()
    return {"id": row.id, "status": row.status}