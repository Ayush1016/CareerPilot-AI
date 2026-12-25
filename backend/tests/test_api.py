import io
import os
import pytest
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf  # type: ignore

from app.db.database import Base, get_db
from app.main import app
from app.services.ai_service import ai_service, compute_lexical_keyword_signals


@pytest.fixture()
def client(monkeypatch):
    # Ensure isolated in-memory SQLite database for tests
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setenv("OPENROUTER_API_KEY", "")

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def _build_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_docx_bytes(paragraphs: list[str]) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _force_no_key(monkeypatch):
    import app.config as cfg_mod
    import app.routers.system as system_mod
    import app.services.ai_service as ai_mod

    fake = lambda: cfg_mod.Settings(openrouter_api_key="")  # noqa: E731
    for mod in (cfg_mod, system_mod, ai_mod):
        monkeypatch.setattr(mod, "get_settings", fake)


def test_health_and_missing_key_config_status(client: TestClient, monkeypatch):
    _force_no_key(monkeypatch)
    res_health = client.get("/api/health")
    assert res_health.status_code == 200
    assert res_health.json()["status"] == "healthy"

    res_cfg = client.get("/api/config/status")
    assert res_cfg.status_code == 200
    body = res_cfg.json()
    assert body["ai_configured"] is False
    assert "OPENROUTER_API_KEY" in body["message"]


def test_upload_pdf_and_docx_extraction_and_validation(client: TestClient):
    pdf_bytes = _build_pdf_bytes(
        "Jordan Taylor\nSenior Full-Stack Engineer\nSkills: Python, FastAPI, React, TypeScript, SQLite, PostgreSQL.\n"
        "Experience: Built distributed backend services processing 50k requests per minute."
    )
    res_pdf = client.post(
        "/api/resumes/upload",
        files={"file": ("jordan_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_pdf.status_code == 201
    pdf_data = res_pdf.json()
    assert pdf_data["file_type"] == "pdf"
    assert "FastAPI" in pdf_data["extracted_text"]
    assert pdf_data["word_count"] > 10

    docx_bytes = _build_docx_bytes(
        [
            "Avery Chen — Backend & AI Engineer",
            "Skills: Python, LangChain, FastAPI, Docker, SQL",
            "Education: B.Tech in Computer Science",
        ]
    )
    res_docx = client.post(
        "/api/resumes/upload",
        files={
            "file": (
                "avery_resume.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert res_docx.status_code == 201
    assert "LangChain" in res_docx.json()["extracted_text"]

    # Reject unsupported file format
    res_bad = client.post(
        "/api/resumes/upload",
        files={"file": ("malware.exe", b"binarycontent", "application/octet-stream")},
    )
    assert res_bad.status_code == 400
    assert "Unsupported file type" in res_bad.json()["detail"]


def test_ai_endpoints_return_clear_503_when_api_key_missing(client: TestClient, monkeypatch):
    _force_no_key(monkeypatch)

    pdf_bytes = _build_pdf_bytes(
        "Alex Rivera\nSoftware Engineer experienced in Python, FastAPI, React, TypeScript, and SQL databases."
    )
    upload_res = client.post(
        "/api/resumes/upload",
        files={"file": ("alex.pdf", pdf_bytes, "application/pdf")},
    )
    resume_id = upload_res.json()["id"]

    # Resume Analyze -> 503 API_KEY_MISSING
    r1 = client.post(f"/api/resumes/{resume_id}/analyze")
    assert r1.status_code == 503
    assert r1.json()["detail"]["error_code"] == "API_KEY_MISSING"

    # Resume Improver -> 503 API_KEY_MISSING
    r2 = client.post(
        "/api/improver/improve",
        json={
            "section_type": "experience",
            "content": "Built backend REST endpoints in Python and FastAPI for user accounts.",
        },
    )
    assert r2.status_code == 503
    assert r2.json()["detail"]["error_code"] == "API_KEY_MISSING"


def test_full_ai_workflows_and_dashboard_persistence(client: TestClient, monkeypatch):
    pdf_bytes = _build_pdf_bytes(
        "Priya Sharma — Full-Stack & GenAI Engineer\n"
        "Skills: Python, FastAPI, React, TypeScript, LangChain, SQL\n"
        "Experience: Engineered AI document pipelines and SaaS analytics dashboards."
    )
    upload_res = client.post(
        "/api/resumes/upload",
        files={"file": ("priya_resume.pdf", pdf_bytes, "application/pdf")},
    )
    resume_id = upload_res.json()["id"]

    async def fake_analyze_resume(*_args, **_kwargs):
        return (
            {
                "candidate_name": "Priya Sharma",
                "headline": "Full-Stack & GenAI Engineer",
                "overall_score": 86,
                "summary": "Strong full-stack and applied AI profile.",
                "skills": [{"category": "Core Stack", "items": ["Python", "FastAPI", "React", "TypeScript"]}],
                "education": [{"institution": "IIT", "degree": "B.Tech CS", "period": "2023", "details": None}],
                "experience": [
                    {
                        "role": "Software Engineer",
                        "company": "TechNova",
                        "period": "2023-Present",
                        "highlights": ["Built AI document pipelines"],
                    }
                ],
                "projects": [
                    {
                        "name": "CareerPilot",
                        "technologies": ["FastAPI", "React"],
                        "description": "AI career assistant",
                    }
                ],
                "strengths": ["Clear modern stack"],
                "weaknesses": ["Add latency metrics"],
                "recommendations": ["Quantify throughput gains"],
            },
            "openai/gpt-4o-mini",
        )

    async def fake_analyze_ats(*_args, **_kwargs):
        return (
            {
                "detected_job_title": "Senior AI Engineer",
                "ats_score": 82,
                "keyword_coverage_pct": 78.5,
                "summary": "High keyword alignment with minor cloud gaps.",
                "matched_keywords": ["Python", "FastAPI", "LangChain"],
                "missing_keywords": ["Kubernetes"],
                "missing_skills": ["Kubernetes"],
                "formatting_findings": ["Clean single-column structure"],
                "recommendations": ["Highlight container orchestration if applicable"],
            },
            "openai/gpt-4o-mini",
        )

    async def fake_improve(*_args, **_kwargs):
        return (
            {
                "improved_content": "Architected FastAPI microservices processing [N+] daily document workflows.",
                "alternative_version": "Built scalable FastAPI microservices for document automation.",
                "key_changes": ["Strengthened action verb", "Added metric placeholder"],
                "impact_notes": "Replace [N+] with your verified daily volume.",
            },
            "openai/gpt-4o-mini",
        )

    async def fake_match_job(*_args, **_kwargs):
        return (
            {
                "detected_role_title": "GenAI Engineer",
                "compatibility_score": 88,
                "technical_fit_score": 90,
                "experience_fit_score": 85,
                "education_fit_score": 88,
                "verdict": "Strong Match",
                "summary": "Excellent technical overlap.",
                "matching_skills": ["Python", "FastAPI", "React", "LangChain"],
                "missing_skills": ["GraphQL"],
                "skill_gap_details": [
                    {
                        "skill": "FastAPI",
                        "importance": "Critical",
                        "status": "Matched",
                        "guidance": "Demonstrated in production experience.",
                    }
                ],
                "recommendations": ["Emphasize LLM structured output reliability"],
            },
            "openai/gpt-4o-mini",
        )

    async def fake_gen_questions(*_args, **_kwargs):
        return (
            [
                {
                    "category": "Technical",
                    "difficulty": "Intermediate",
                    "question_text": "How do you validate structured LLM outputs in FastAPI?",
                    "rationale": "Tests production GenAI reliability.",
                    "suggested_answer": "Use Pydantic v2 schemas with LangChain structured parsers and retry logic.",
                }
            ],
            "openai/gpt-4o-mini",
        )

    async def fake_eval_answer(**_kwargs):
        return (
            {
                "score": 91,
                "feedback": "Clear explanation of Pydantic schema validation.",
                "strengths": ["Mentioned Pydantic validation"],
                "improvements": ["Discuss timeout handling"],
                "refined_suggested_answer": "Validate via Pydantic schemas with explicit timeout and error handling.",
            },
            "openai/gpt-4o-mini",
        )

    monkeypatch.setattr(ai_service, "analyze_resume", fake_analyze_resume)
    monkeypatch.setattr(ai_service, "analyze_ats", fake_analyze_ats)
    monkeypatch.setattr(ai_service, "improve_resume_section", fake_improve)
    monkeypatch.setattr(ai_service, "match_job", fake_match_job)
    monkeypatch.setattr(ai_service, "generate_interview_questions", fake_gen_questions)
    monkeypatch.setattr(ai_service, "evaluate_interview_answer", fake_eval_answer)

    # 1. Resume Analysis
    res_a = client.post(f"/api/resumes/{resume_id}/analyze")
    assert res_a.status_code == 200
    assert res_a.json()["overall_score"] == 86

    # 2. ATS Analysis
    jd_text = "We are hiring a Senior AI Engineer skilled in Python, FastAPI, LangChain, React, and Kubernetes."
    res_ats = client.post(
        "/api/ats/analyze",
        data={"resume_id": str(resume_id), "job_description": jd_text},
    )
    assert res_ats.status_code == 200
    assert res_ats.json()["ats_score"] == 82

    # 3. Resume Improver
    res_imp = client.post(
        "/api/improver/improve",
        json={
            "section_type": "experience",
            "content": "Worked on FastAPI microservices for document workflows.",
            "target_role": "AI Engineer",
        },
    )
    assert res_imp.status_code == 200
    assert "[N+]" in res_imp.json()["improved_content"]

    # 4. Job Match
    res_jm = client.post(
        "/api/job-match/analyze",
        data={
            "resume_id": str(resume_id),
            "role_title": "GenAI Engineer",
            "company_name": "Acme AI",
            "job_description": jd_text,
        },
    )
    assert res_jm.status_code == 200
    assert res_jm.json()["compatibility_score"] == 88

    # 5. Interview Session & Answer Evaluation
    res_int = client.post(
        "/api/interviews/sessions",
        data={
            "resume_id": str(resume_id),
            "target_role": "GenAI Engineer",
            "job_description": jd_text,
            "category_focus": "technical",
            "question_count": "3",
        },
    )
    assert res_int.status_code == 201
    q_id = res_int.json()["questions"][0]["id"]

    res_eval = client.post(
        f"/api/interviews/questions/{q_id}/answer",
        json={"user_answer": "I use Pydantic v2 models with LangChain output parsers to enforce strict schemas."},
    )
    assert res_eval.status_code == 200
    assert res_eval.json()["evaluation_score"] == 91

    # 6. Application Tracker CRUD
    res_app = client.post(
        "/api/applications",
        json={
            "company_name": "Acme AI",
            "role_title": "GenAI Engineer",
            "status": "Applied",
            "match_score": 88,
        },
    )
    assert res_app.status_code == 201
    app_id = res_app.json()["id"]

    res_patch = client.patch(f"/api/applications/{app_id}", json={"status": "Interview"})
    assert res_patch.status_code == 200
    assert res_patch.json()["status"] == "Interview"

    # 7. Dashboard Overview reflects real database records
    res_dash = client.get("/api/dashboard/overview")
    assert res_dash.status_code == 200
    dash = res_dash.json()
    assert dash["total_resumes"] == 1
    assert dash["total_analyses"] == 1
    assert dash["avg_resume_score"] == 86.0
    assert dash["total_ats_checks"] == 1
    assert dash["total_improvements"] == 1
    assert dash["total_job_matches"] == 1
    assert dash["interview_progress"]["answered_questions"] == 1
    assert dash["total_applications"] == 1
    assert dash["applications_by_status"]["Interview"] == 1


def test_lexical_keyword_signals():
    signals = compute_lexical_keyword_signals(
        "Experienced in Python, FastAPI, SQLite, and React.",
        "Looking for Python, FastAPI, Kubernetes, and GraphQL expertise.",
    )
    assert "Python" in signals["top_jd_terms_present"]
    assert "Kubernetes" in signals["top_jd_terms_absent"]
