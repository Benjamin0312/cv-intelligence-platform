import io
import re
import fitz  # PyMuPDF
from docx import Document

KNOWN_SKILLS = [
    "python", "java", "javascript", "typescript", "sql", "mysql", "postgresql",
    "fastapi", "flask", "django", "react", "node.js", "docker", "kubernetes",
    "git", "github", "rest api", "rest apis", "graphql", "pandas", "numpy",
    "power bi", "excel", "machine learning", "nlp", "cloud", "aws", "azure",
    "gcp", "linux", "ci/cd", "pytest", "sqlalchemy", "redis", "mongodb",
    "html", "css", "tailwind", "c#", "c++", "data pipelines", "etl", "rag",
]


def extract_text_from_file(filename: str, content: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        doc = fitz.open(stream=content, filetype="pdf")
        return "\n".join(page.get_text() for page in doc).strip()
    if lower.endswith(".docx"):
        doc = Document(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs).strip()
    return content.decode("utf-8", errors="ignore").strip()


def extract_skills(text: str) -> list[str]:
    lower = text.lower()
    found = []
    for skill in KNOWN_SKILLS:
        pattern = r"\b" + re.escape(skill) + r"\b"
        if re.search(pattern, lower):
            found.append(skill.title() if len(skill) > 3 else skill.upper())
    # Deduplicate while preserving order
    return list(dict.fromkeys(found))