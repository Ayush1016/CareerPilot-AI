import io
import json
import re
import textwrap
from typing import Any, Dict, List, Optional
from docx import Document
from docx.shared import Pt
from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore

from app.db.models import DiscoveredJob, Resume, TailoredResume
from app.schemas.job_hunter import TailoredResumeResponse
from app.services.ai_service import ai_service
from app.services.job_hunter.keyword_analysis_service import KeywordAnalysisService
from app.services.job_hunter.resume_profile_service import ResumeProfileService


def _loads(raw: Optional[str]) -> List[Any]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except Exception:
        return []


def serialize_tailored_resume(tr: TailoredResume) -> TailoredResumeResponse:
    orig_filename = tr.original_resume.filename if tr.original_resume else f"Resume #{tr.original_resume_id}"
    orig_text = tr.original_resume.extracted_text if tr.original_resume else ""
    job_title = tr.job.title if tr.job else "Target Role"
    company_name = tr.job.company_name if tr.job else "Target Company"

    return TailoredResumeResponse(
        id=tr.id,
        original_resume_id=tr.original_resume_id,
        original_resume_filename=orig_filename,
        original_resume_text=orig_text,
        job_id=tr.job_id,
        job_title=job_title,
        company_name=company_name,
        version_label=tr.version_label,
        candidate_name=tr.candidate_name,
        contact_line=tr.contact_line,
        target_headline=tr.target_headline,
        tailored_summary=tr.tailored_summary,
        highlighted_skills=_loads(tr.highlighted_skills_json),
        tailored_experience=_loads(tr.tailored_experience_json),
        tailored_projects=_loads(tr.tailored_projects_json),
        education=_loads(tr.education_json),
        cover_letter=tr.cover_letter,
        keyword_coverage_before=round(tr.keyword_coverage_before, 1),
        keyword_coverage_after=round(tr.keyword_coverage_after, 1),
        keywords_added=_loads(tr.keywords_added_json),
        change_log=_loads(tr.change_log_json),
        model_used=tr.model_used,
        created_at=tr.created_at,
    )


class ResumeTailoringService:
    """
    Generates job-specific tailored resumes and cover letters while keeping the
    original Resume record 100% untouched, and exports ATS-friendly PDF & DOCX files.
    """

    def __init__(self, db: Session):
        self.db = db
        self.profile_service = ResumeProfileService(db)
        self.keyword_service = KeywordAnalysisService()

    async def generate_for_job(self, resume_id: int, job_id: int) -> TailoredResume:
        resume = self.db.get(Resume, resume_id)
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original resume not found.")
        job = self.db.get(DiscoveredJob, job_id)
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Discovered job not found.")

        profile = self.profile_service.get_or_build_profile(resume)
        kw_before = self.keyword_service.analyze_keywords(resume, profile, job)

        existing_kws = [item["keyword"] for item in kw_before["existing_keywords"]]
        recommended_kws = [item["keyword"] for item in kw_before["recommended_keywords"]]

        ai_data, model_used = await ai_service.generate_tailored_resume(
            resume_text=resume.extracted_text,
            job_title=job.title,
            company_name=job.company_name,
            job_description=job.description,
            existing_keywords=existing_kws,
            recommended_keywords=recommended_kws,
        )

        # Build synthetic plain text of tailored version to measure actual post-tailoring keyword coverage
        tailored_plain = self._compose_plain_text_from_dict(
            candidate_name=profile.candidate_name or "Candidate",
            ai_data=ai_data,
        )
        synthetic_resume = Resume(
            id=resume.id,
            filename=resume.filename,
            file_type=resume.file_type,
            file_size_bytes=len(tailored_plain),
            extracted_text=tailored_plain,
            word_count=len(tailored_plain.split()),
        )
        kw_after = self.keyword_service.analyze_keywords(synthetic_resume, profile, job)

        contact_parts = [p for p in [profile.email, profile.phone, profile.location] if p]
        contact_line = " | ".join(contact_parts)
        version_label = f"Tailored for {job.title} @ {job.company_name}"[:250]

        tailored = TailoredResume(
            original_resume_id=resume.id,
            job_id=job.id,
            version_label=version_label,
            candidate_name=profile.candidate_name or "Candidate",
            contact_line=contact_line,
            target_headline=ai_data.get("target_headline", job.title)[:250],
            tailored_summary=ai_data.get("tailored_summary", ""),
            highlighted_skills_json=json.dumps(ai_data.get("highlighted_skills", [])),
            tailored_experience_json=json.dumps(ai_data.get("tailored_experience", [])),
            tailored_projects_json=json.dumps(ai_data.get("tailored_projects", [])),
            education_json=json.dumps(ai_data.get("education", [])),
            cover_letter=ai_data.get("cover_letter", ""),
            keyword_coverage_before=float(kw_before["keyword_coverage_pct"]),
            keyword_coverage_after=max(
                float(kw_before["keyword_coverage_pct"]),
                float(kw_after["keyword_coverage_pct"]),
            ),
            keywords_added_json=json.dumps(ai_data.get("keywords_added", [])),
            change_log_json=json.dumps(ai_data.get("change_log", [])),
            model_used=model_used,
        )
        self.db.add(tailored)
        self.db.commit()
        return self.get_tailored_resume(tailored.id)

    def get_tailored_resume(self, tailored_id: int) -> TailoredResume:
        stmt = (
            select(TailoredResume)
            .options(joinedload(TailoredResume.original_resume), joinedload(TailoredResume.job))
            .where(TailoredResume.id == tailored_id)
        )
        tr = self.db.scalars(stmt).first()
        if not tr:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tailored resume not found.")
        return tr

    def list_tailored_resumes(
        self, resume_id: Optional[int] = None, job_id: Optional[int] = None
    ) -> List[TailoredResume]:
        stmt = (
            select(TailoredResume)
            .options(joinedload(TailoredResume.original_resume), joinedload(TailoredResume.job))
            .order_by(desc(TailoredResume.created_at))
        )
        if resume_id is not None:
            stmt = stmt.where(TailoredResume.original_resume_id == resume_id)
        if job_id is not None:
            stmt = stmt.where(TailoredResume.job_id == job_id)
        return list(self.db.scalars(stmt).all())

    def safe_export_filename(self, tr: TailoredResume, ext: str) -> str:
        base = re.sub(r"[^A-Za-z0-9_\-]+", "_", f"{tr.candidate_name}_{tr.version_label}").strip("_")
        return f"{base[:75]}.{ext}"

    def export_docx(self, tailored_id: int) -> tuple[bytes, str]:
        tr = self.get_tailored_resume(tailored_id)
        doc = Document()

        title_p = doc.add_heading(tr.candidate_name, level=0)
        title_p.style.font.size = Pt(20)

        if tr.target_headline:
            sub = doc.add_paragraph(tr.target_headline)
            sub.runs[0].bold = True
        if tr.contact_line:
            doc.add_paragraph(tr.contact_line)

        doc.add_heading("Professional Summary", level=1)
        doc.add_paragraph(tr.tailored_summary)

        skills = _loads(tr.highlighted_skills_json)
        if skills:
            doc.add_heading("Core Technical Skills", level=1)
            doc.add_paragraph(" • ".join(str(s) for s in skills))

        experiences = _loads(tr.tailored_experience_json)
        if experiences:
            doc.add_heading("Professional Experience", level=1)
            for exp in experiences:
                if not isinstance(exp, dict):
                    continue
                header = f"{exp.get('role', 'Role')} — {exp.get('company', 'Company')}"
                if exp.get("period"):
                    header += f" ({exp['period']})"
                p = doc.add_paragraph()
                runner = p.add_run(header)
                runner.bold = True
                for bullet in exp.get("highlights") or []:
                    doc.add_paragraph(str(bullet), style="List Bullet")

        projects = _loads(tr.tailored_projects_json)
        if projects:
            doc.add_heading("Relevant Projects", level=1)
            for proj in projects:
                if not isinstance(proj, dict):
                    continue
                techs = ", ".join(proj.get("technologies") or [])
                header = proj.get("name", "Project") + (f" ({techs})" if techs else "")
                p = doc.add_paragraph()
                p.add_run(header).bold = True
                if proj.get("description"):
                    doc.add_paragraph(str(proj["description"]))

        education = _loads(tr.education_json)
        if education:
            doc.add_heading("Education", level=1)
            for edu in education:
                if not isinstance(edu, dict):
                    continue
                line = f"{edu.get('degree', '')} — {edu.get('institution', '')}"
                if edu.get("period"):
                    line += f" ({edu['period']})"
                doc.add_paragraph(line.strip(" —"))

        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue(), self.safe_export_filename(tr, "docx")

    def export_pdf(self, tailored_id: int) -> tuple[bytes, str]:
        tr = self.get_tailored_resume(tailored_id)
        doc = pymupdf.open()
        page_width, page_height = 595.0, 842.0  # A4 points
        margin_x = 48.0
        y = 52.0

        page = doc.new_page(width=page_width, height=page_height)

        def _ensure_space(needed: float):
            nonlocal page, y
            if y + needed > page_height - 48.0:
                page = doc.new_page(width=page_width, height=page_height)
                y = 52.0

        def _write_wrapped(text: str, fontsize: float = 10.0, bold: bool = False, indent: float = 0.0, color=(0.08, 0.11, 0.18)):
            nonlocal y
            fontname = "helv" if not bold else "hebo"
            max_chars = max(35, int((page_width - 2 * margin_x - indent) / (fontsize * 0.52)))
            for raw_line in (text or "").splitlines() or [""]:
                wrapped = textwrap.wrap(raw_line, width=max_chars) or [""]
                for ln in wrapped:
                    _ensure_space(fontsize + 5.0)
                    # Encode ASCII-safe fallback for standard PDF base14 fonts
                    safe_ln = ln.replace("•", "-").replace("—", "-").replace("–", "-")
                    safe_ln = safe_ln.encode("latin-1", errors="replace").decode("latin-1")
                    page.insert_text(
                        (margin_x + indent, y),
                        safe_ln,
                        fontsize=fontsize,
                        fontname=fontname,
                        color=color,
                    )
                    y += fontsize + 4.2

        def _section_header(title: str):
            nonlocal y
            y += 6.0
            _ensure_space(26.0)
            _write_wrapped(title.upper(), fontsize=10.5, bold=True, color=(0.24, 0.22, 0.72))
            page.draw_line((margin_x, y - 2.0), (page_width - margin_x, y - 2.0), color=(0.82, 0.85, 0.90), width=0.8)
            y += 5.0

        # Header
        _write_wrapped(tr.candidate_name, fontsize=18.0, bold=True)
        if tr.target_headline:
            _write_wrapped(tr.target_headline, fontsize=11.0, bold=True, color=(0.25, 0.30, 0.40))
        if tr.contact_line:
            _write_wrapped(tr.contact_line, fontsize=9.2, color=(0.35, 0.40, 0.48))

        _section_header("Professional Summary")
        _write_wrapped(tr.tailored_summary, fontsize=10.0)

        skills = _loads(tr.highlighted_skills_json)
        if skills:
            _section_header("Core Technical Skills")
            _write_wrapped(", ".join(str(s) for s in skills), fontsize=10.0)

        experiences = _loads(tr.tailored_experience_json)
        if experiences:
            _section_header("Professional Experience")
            for exp in experiences:
                if not isinstance(exp, dict):
                    continue
                head = f"{exp.get('role', 'Role')} | {exp.get('company', 'Company')}"
                if exp.get("period"):
                    head += f" ({exp['period']})"
                _write_wrapped(head, fontsize=10.3, bold=True)
                for b in exp.get("highlights") or []:
                    _write_wrapped(f"- {b}", fontsize=9.7, indent=10.0)
                y += 3.0

        projects = _loads(tr.tailored_projects_json)
        if projects:
            _section_header("Relevant Projects")
            for proj in projects:
                if not isinstance(proj, dict):
                    continue
                techs = ", ".join(proj.get("technologies") or [])
                head = proj.get("name", "Project") + (f" [{techs}]" if techs else "")
                _write_wrapped(head, fontsize=10.2, bold=True)
                if proj.get("description"):
                    _write_wrapped(str(proj["description"]), fontsize=9.7, indent=10.0)
                y += 3.0

        education = _loads(tr.education_json)
        if education:
            _section_header("Education")
            for edu in education:
                if not isinstance(edu, dict):
                    continue
                line = f"{edu.get('degree', '')} - {edu.get('institution', '')}"
                if edu.get("period"):
                    line += f" ({edu['period']})"
                _write_wrapped(line.strip(" -"), fontsize=9.8)

        pdf_bytes = doc.tobytes()
        doc.close()
        return pdf_bytes, self.safe_export_filename(tr, "pdf")

    def _compose_plain_text_from_dict(self, candidate_name: str, ai_data: Dict[str, Any]) -> str:
        parts = [
            candidate_name,
            ai_data.get("target_headline", ""),
            ai_data.get("tailored_summary", ""),
            " ".join(ai_data.get("highlighted_skills") or []),
        ]
        for exp in ai_data.get("tailored_experience") or []:
            if isinstance(exp, dict):
                parts.append(f"{exp.get('role', '')} {exp.get('company', '')}")
                parts.extend(exp.get("highlights") or [])
        for proj in ai_data.get("tailored_projects") or []:
            if isinstance(proj, dict):
                parts.append(f"{proj.get('name', '')} {' '.join(proj.get('technologies') or [])}")
                parts.append(proj.get("description", ""))
        return "\n".join(str(p) for p in parts if p)
