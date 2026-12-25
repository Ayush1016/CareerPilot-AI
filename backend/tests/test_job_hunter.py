import io
from datetime import datetime, timedelta, timezone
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
from app.services.ai_service import ai_service
from app.services.job_hunter.job_source_service import JobSourceService


@pytest.fixture()
def client(monkeypatch):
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


def _sample_resume_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (48, 60),
        (
            "Rohan Verma\n"
            "Senior Full-Stack & GenAI Engineer\n"
            "rohan.verma@example.com | +91 98765 43210 | Bengaluru\n\n"
            "SUMMARY\n"
            "Software Engineer with 5+ years of experience building Python, FastAPI, LangChain, "
            "PostgreSQL, SQLAlchemy, TypeScript, and React SaaS platforms.\n\n"
            "EXPERIENCE\n"
            "Senior Software Engineer | NexaCloud Systems | 2022 - Present\n"
            "- Built FastAPI backend services and LangChain document extraction workflows.\n"
            "- Optimized PostgreSQL database queries for analytics dashboards.\n\n"
            "PROJECTS\n"
            "DocPilot AI: Built RAG & PDF document parser using Python, FastAPI, LangChain, and React.\n\n"
            "EDUCATION\n"
            "B.Tech in Computer Science & Engineering | NIT Warangal (2016 - 2020)"
        ),
    )
    out = doc.tobytes()
    doc.close()
    return out


def test_resume_profile_extraction_and_source_status(client: TestClient):
    res_upload = client.post(
        "/api/resumes/upload",
        files={"file": ("rohan_verma.pdf", _sample_resume_pdf(), "application/pdf")},
    )
    assert res_upload.status_code == 201
    resume_id = res_upload.json()["id"]

    prof_res = client.get(f"/api/job-hunter/profile/{resume_id}")
    assert prof_res.status_code == 200
    prof = prof_res.json()
    assert prof["years_of_experience"] >= 4.0
    assert "FastAPI" in prof["technical_skills"]
    assert "LangChain" in prof["technical_skills"]
    assert "React" in prof["technical_skills"]
    assert len(prof["inferred_titles"]) >= 1

    sources_res = client.get("/api/job-hunter/sources")
    assert sources_res.status_code == 200
    source_ids = {s["id"] for s in sources_res.json()}
    assert {"remotive", "arbeitnow", "themuse", "linkedin", "naukri", "manual"}.issubset(source_ids)


def test_job_discovery_deduplication_date_filtering_and_weighted_scoring(
    client: TestClient, monkeypatch
):
    res_upload = client.post(
        "/api/resumes/upload",
        files={"file": ("rohan_verma.pdf", _sample_resume_pdf(), "application/pdf")},
    )
    resume_id = res_upload.json()["id"]

    now = datetime.now(timezone.utc)
    recent_posted = (now - timedelta(hours=6)).isoformat()
    old_posted = (now - timedelta(days=14)).isoformat()

    async def fake_fetch_from_sources(self, **_kwargs):
        return (
            [
                {
                    "external_id": "job-101",
                    "title": "Senior GenAI & FastAPI Engineer",
                    "company_name": "HyperScale AI",
                    "location": "Remote, India",
                    "work_mode": "Remote",
                    "employment_type": "Full-time",
                    "salary_text": "$140,000 - $170,000",
                    "description": (
                        "We need a Senior GenAI Engineer with 4+ years of experience in Python, "
                        "FastAPI, LangChain, PostgreSQL, React, and TypeScript. "
                        "Preferred bonus skills: Kubernetes and GraphQL. Bachelor's degree in Computer Science."
                    ),
                    "job_url": "https://remotive.com/jobs/101?utm_source=feed&utm_medium=api",
                    "platform": "Remotive",
                    "posted_at": recent_posted,
                },
                # Duplicate of job-101 with different UTM tracking params
                {
                    "external_id": "job-101-dup",
                    "title": "Senior GenAI & FastAPI Engineer",
                    "company_name": "HyperScale AI",
                    "location": "Remote, India",
                    "description": (
                        "We need a Senior GenAI Engineer with 4+ years of experience in Python, FastAPI, LangChain."
                    ),
                    "job_url": "https://remotive.com/jobs/101?utm_source=newsletter",
                    "platform": "Remotive",
                    "posted_at": recent_posted,
                },
                # Older posting (14 days ago) requiring Java/Spring/Kubernetes
                {
                    "external_id": "job-202",
                    "title": "Java Microservices Architect",
                    "company_name": "LegacyCorp",
                    "location": "Mumbai",
                    "work_mode": "On-site",
                    "employment_type": "Full-time",
                    "description": (
                        "8+ years of experience in Java, Spring Boot, Kubernetes, Terraform, and MySQL required."
                    ),
                    "job_url": "https://arbeitnow.com/jobs/202",
                    "platform": "Arbeitnow",
                    "posted_at": old_posted,
                },
            ],
            ["Remotive", "Arbeitnow"],
            [],
        )

    monkeypatch.setattr(JobSourceService, "fetch_from_sources", fake_fetch_from_sources)

    disc_res = client.post("/api/job-hunter/discover", json={"resume_id": resume_id})
    assert disc_res.status_code == 200
    summary = disc_res.json()
    assert summary["total_fetched"] == 3
    assert summary["newly_stored"] == 2
    assert summary["duplicates_skipped"] == 1

    # Re-running discovery skips existing DB duplicates cleanly
    disc_again = client.post("/api/job-hunter/discover", json={"resume_id": resume_id})
    assert disc_again.json()["newly_stored"] == 0
    assert disc_again.json()["duplicates_skipped"] >= 2

    # Filter: Last 24 Hours -> returns ONLY HyperScale AI (posted 6h ago), not LegacyCorp (14d ago)
    last_24h = client.get(f"/api/job-hunter/jobs?resume_id={resume_id}&posted_within=24h").json()
    assert len(last_24h) == 1
    top_job = last_24h[0]
    assert top_job["company_name"] == "HyperScale AI"
    assert top_job["posted_at"] is not None
    assert top_job["discovered_at"] is not None
    assert top_job["posted_at"] != top_job["discovered_at"]

    # Verify Transparent Weighted Evaluation & 3-Category Keyword Intelligence
    ev = top_job["evaluation"]
    assert ev is not None
    assert ev["overall_match_pct"] >= 80.0
    assert len(ev["weight_breakdown"]) == 5
    weights_sum = round(sum(item["weight"] for item in ev["weight_breakdown"]), 2)
    assert weights_sum == 1.00

    # Category A: Existing keywords
    existing_names = {k["keyword"] for k in ev["existing_keywords"]}
    assert {"Python", "FastAPI", "LangChain", "React"}.issubset(existing_names)

    # Category B: Missing keywords (Kubernetes & GraphQL marked Preferred)
    missing_map = {m["keyword"]: m for m in ev["missing_keywords_intel"]}
    assert "Kubernetes" in missing_map
    assert missing_map["Kubernetes"]["requirement_level"] == "Preferred"
    assert len(missing_map["Kubernetes"]["why_it_matters"]) > 10
    assert len(missing_map["Kubernetes"]["demonstrating_project_or_experience"]) > 10

    # Category C: Legitimate recommended keywords (e.g. REST APIs / JavaScript / SQL backed by FastAPI/React/PostgreSQL)
    rec_names = {r["keyword"] for r in ev["recommended_keywords"]}
    assert len(rec_names) >= 1

    # Manual LinkedIn Job URL Import auto-detects LinkedIn platform
    manual_res = client.post(
        "/api/job-hunter/jobs/manual",
        json={
            "job_url": "https://www.linkedin.com/jobs/view/3998877665?trk=public_jobs",
            "title": "AI Backend Engineer",
            "company_name": "Razorpay",
            "location": "Bengaluru",
            "work_mode": "Hybrid",
            "description": "Hiring an AI Backend Engineer experienced in Python, FastAPI, PostgreSQL, Docker, and LangChain.",
            "resume_id": resume_id,
        },
    )
    assert manual_res.status_code == 201
    assert manual_res.json()["platform"] == "LinkedIn"
    assert manual_res.json()["evaluation"]["overall_match_pct"] >= 70.0


def test_resume_tailoring_pdf_docx_export_and_application_automation(
    client: TestClient, monkeypatch
):
    res_upload = client.post(
        "/api/resumes/upload",
        files={"file": ("rohan_verma.pdf", _sample_resume_pdf(), "application/pdf")},
    )
    orig_resume = res_upload.json()
    resume_id = orig_resume["id"]
    orig_text = orig_resume["extracted_text"]

    job_res = client.post(
        "/api/job-hunter/jobs/manual",
        json={
            "job_url": "https://www.naukri.com/job-listings-senior-ai-engineer-12345",
            "title": "Senior AI Platform Engineer",
            "company_name": " ZetaTech ",
            "location": "Bengaluru",
            "work_mode": "Hybrid",
            "description": (
                "Looking for a Senior AI Platform Engineer skilled in Python, FastAPI, REST APIs, "
                "LangChain, PostgreSQL, React, and TypeScript."
            ),
            "resume_id": resume_id,
        },
    )
    job_id = job_res.json()["id"]
    assert job_res.json()["platform"] == "Naukri"

    async def fake_generate_tailored(*_args, **_kwargs):
        return (
            {
                "target_headline": "Senior AI Platform & FastAPI Engineer",
                "tailored_summary": "Senior Full-Stack & GenAI Engineer with 5+ years building FastAPI REST APIs, LangChain pipelines, and React dashboards.",
                "highlighted_skills": ["Python", "FastAPI", "REST APIs", "LangChain", "PostgreSQL", "React", "TypeScript"],
                "tailored_experience": [
                    {
                        "role": "Senior Software Engineer",
                        "company": "NexaCloud Systems",
                        "period": "2022 - Present",
                        "highlights": [
                            "Architected FastAPI REST APIs and LangChain document extraction workflows.",
                            "Optimized PostgreSQL analytical queries powering customer dashboards.",
                        ],
                    }
                ],
                "tailored_projects": [
                    {
                        "name": "DocPilot AI",
                        "technologies": ["Python", "FastAPI", "LangChain", "React"],
                        "description": "Built RAG & PDF intelligence platform.",
                    }
                ],
                "education": [
                    {
                        "institution": "NIT Warangal",
                        "degree": "B.Tech in Computer Science",
                        "period": "2016 - 2020",
                        "details": None,
                    }
                ],
                "cover_letter": "Dear ZetaTech Hiring Team,\n\nI am excited to apply for the Senior AI Platform Engineer position...",
                "keywords_added": ["REST APIs"],
                "change_log": ["Surfaced REST APIs legitimately from FastAPI work", "Aligned summary to AI Platform focus"],
            },
            "openai/gpt-4o-mini",
        )

    async def fake_generate_answers(*_args, **_kwargs):
        return (
            {
                "cover_letter": "Dear ZetaTech Hiring Team, I bring 5+ years of Python, FastAPI, and LangChain engineering.",
                "screening_answers": [
                    {
                        "question": "Describe your production experience with FastAPI and LLMs.",
                        "answer": "At NexaCloud Systems, I built FastAPI services orchestrating LangChain document extraction.",
                    }
                ],
            },
            "openai/gpt-4o-mini",
        )

    monkeypatch.setattr(ai_service, "generate_tailored_resume", fake_generate_tailored)
    monkeypatch.setattr(ai_service, "generate_application_answers", fake_generate_answers)

    tailor_res = client.post(
        "/api/job-hunter/tailor",
        json={"resume_id": resume_id, "job_id": job_id},
    )
    assert tailor_res.status_code == 200
    tailored = tailor_res.json()
    tailored_id = tailored["id"]
    assert tailored["keyword_coverage_after"] >= tailored["keyword_coverage_before"]

    # Verify original resume remains 100% unchanged
    orig_check = client.get(f"/api/resumes/{resume_id}").json()
    assert orig_check["extracted_text"] == orig_text

    # Verify PDF export returns valid PDF document containing tailored content
    pdf_exp = client.get(f"/api/job-hunter/tailored-resumes/{tailored_id}/export/pdf")
    assert pdf_exp.status_code == 200
    assert pdf_exp.headers["content-type"] == "application/pdf"
    assert pdf_exp.content.startswith(b"%PDF-")
    parsed_pdf = pymupdf.open(stream=pdf_exp.content, filetype="pdf")
    assert "NexaCloud Systems" in parsed_pdf[0].get_text("text")
    parsed_pdf.close()

    # Verify DOCX export returns valid Word document containing tailored content
    docx_exp = client.get(f"/api/job-hunter/tailored-resumes/{tailored_id}/export/docx")
    assert docx_exp.status_code == 200
    parsed_docx = Document(io.BytesIO(docx_exp.content))
    full_docx_text = "\n".join(p.text for p in parsed_docx.paragraphs)
    assert "Senior AI Platform & FastAPI Engineer" in full_docx_text

    # Mode A: Prepare Assisted Application Package & Confirm User Submission
    pkg_res = client.post(
        "/api/job-hunter/applications/prepare",
        json={
            "job_id": job_id,
            "resume_id": resume_id,
            "tailored_resume_id": tailored_id,
            "mode": "assisted",
            "use_ai_answers": True,
        },
    )
    assert pkg_res.status_code == 200
    pkg = pkg_res.json()
    assert pkg["authorized_api_eligible"] is False
    assert len(pkg["screening_answers"]) == 1
    assert pkg["autofill_fields"]["Email"] == "rohan.verma@example.com"

    # Mode B without authorization must reject cleanly
    unauth_res = client.post(
        f"/api/job-hunter/applications/packages/{pkg['id']}/authorize-submit",
        json={"user_authorized": False},
    )
    assert unauth_res.status_code == 400

    # Confirm Assisted Submission -> updates Smart Application Tracker to 'Applied'
    conf_res = client.post(f"/api/job-hunter/applications/packages/{pkg['id']}/confirm-assisted")
    assert conf_res.status_code == 200
    assert "Submitted" in conf_res.json()["submission_status"]

    # Verify Smart Application Tracker & Analytics reflect actual stored records
    apps = client.get("/api/applications").json()
    assert len(apps) == 1
    assert apps[0]["status"] == "Applied"
    assert apps[0]["platform"] == "Naukri"
    assert "Tailored for Senior AI Platform Engineer" in apps[0]["resume_version_used"]

    # Advance status to Interview & set follow_up_date
    upd = client.patch(
        f"/api/applications/{apps[0]['id']}",
        json={
            "status": "Interview",
            "interview_status": "Technical Round 1",
            "follow_up_date": "2027-01-15",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "Interview"

    analytics = client.get("/api/applications/analytics").json()
    assert analytics["total_tracked"] == 1
    assert analytics["by_status"]["Interview"] == 1
    assert analytics["by_platform"]["Naukri"] == 1
    assert analytics["interview_or_offer_count"] == 1
    assert analytics["upcoming_follow_ups_count"] == 1

    hunter_dash = client.get(f"/api/job-hunter/dashboard?resume_id={resume_id}").json()
    assert hunter_dash["total_discovered"] == 1
    assert hunter_dash["applied_jobs_count"] == 1
