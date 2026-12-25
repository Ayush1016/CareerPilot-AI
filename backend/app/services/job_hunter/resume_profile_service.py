import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.models import Resume, ResumeAnalysis, ResumeProfile
from app.services.job_hunter.experience_engine import experience_engine
from app.services.job_hunter.taxonomy import ROLE_ARCHETYPES, extract_canonical_skills


class ResumeProfileService:
    """
    Extracts and persists a structured candidate profile from a stored Resume using
    date-verified employment records (never graduation years or project timelines).
    Supports user-editable employment history overrides.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_or_build_profile(
        self,
        resume: Resume,
        force_rebuild: bool = False,
        reset_user_edits: bool = False,
    ) -> ResumeProfile:
        stmt = select(ResumeProfile).where(ResumeProfile.resume_id == resume.id)
        existing = self.db.scalars(stmt).first()
        if existing and not force_rebuild:
            return existing

        preserve_edits = bool(existing and existing.user_edited_experience and not reset_user_edits)
        extracted = self._parse_resume(
            resume,
            existing_user_records=(
                json.loads(existing.employment_records_json or "[]")
                if preserve_edits and existing
                else None
            ),
        )

        if existing:
            for k, v in extracted.items():
                setattr(existing, k, v)
            existing.updated_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(existing)
            return existing

        profile = ResumeProfile(resume_id=resume.id, **extracted)
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)
        return profile

    def update_user_experience_records(
        self,
        resume_id: int,
        records: List[Dict[str, Any]],
    ) -> ResumeProfile:
        resume = self.db.get(Resume, resume_id)
        if not resume:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
        profile = self.get_or_build_profile(resume)

        exp_calc = experience_engine.recalculate_from_records(
            records=records,
            had_experience_section=True,
            user_edited=True,
        )

        profile.years_of_experience = exp_calc["full_time_years"]
        profile.full_time_months = exp_calc["full_time_months"]
        profile.internship_months = exp_calc["internship_months"]
        profile.total_verified_months = exp_calc["total_verified_months"]
        profile.overlap_months_deducted = exp_calc["overlap_months_deducted"]
        profile.verification_status = exp_calc["verification_status"]
        profile.confidence_label = exp_calc["confidence"]
        profile.experience_display = exp_calc["experience_display"]
        profile.seniority_level = exp_calc["seniority_band"]
        profile.employment_records_json = json.dumps(exp_calc["records"])
        profile.calculation_details_json = json.dumps(exp_calc["calculation_details"])
        profile.user_edited_experience = 1
        profile.updated_at = datetime.now(timezone.utc)

        # Re-infer suitable titles with updated verified seniority
        skills = set(json.loads(profile.technical_skills_json or "[]"))
        titles = self._infer_job_titles(
            text=resume.extracted_text or "",
            headline=None,
            skills=skills,
            full_time_months=exp_calc["full_time_months"],
        )
        profile.inferred_titles_json = json.dumps(titles)

        self.db.commit()
        self.db.refresh(profile)
        return profile

    def _parse_resume(
        self,
        resume: Resume,
        existing_user_records: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        text = resume.extracted_text or ""
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

        latest_analysis: Optional[ResumeAnalysis] = None
        if resume.analyses:
            latest_analysis = sorted(resume.analyses, key=lambda a: a.created_at, reverse=True)[0]

        candidate_name = (
            latest_analysis.candidate_name
            if latest_analysis and latest_analysis.candidate_name
            else self._extract_name(lines)
        )
        email = self._extract_email(text)
        phone = self._extract_phone(text)
        location = self._extract_location(text)

        canonical_first = extract_canonical_skills(text)
        skills_set = set(canonical_first)
        if latest_analysis:
            try:
                for group in json.loads(latest_analysis.skills_json or "[]"):
                    for item in group.get("items", []):
                        if isinstance(item, str) and item.strip():
                            skills_set.add(item.strip())
            except Exception:
                pass

        extra_skills = sorted(s for s in skills_set if s not in canonical_first)
        all_skills = canonical_first + extra_skills

        if existing_user_records is not None:
            exp_calc = experience_engine.recalculate_from_records(
                records=existing_user_records,
                had_experience_section=True,
                user_edited=True,
            )
            user_edited_flag = 1
        else:
            exp_calc = experience_engine.extract_and_calculate(text)
            user_edited_flag = 0

        edu_level = self._infer_education_level(text)
        education_list = self._extract_section_items(
            latest_analysis.education_json if latest_analysis else None,
            fallback=self._heuristic_education(lines),
        )
        projects_list = self._extract_section_items(
            latest_analysis.projects_json if latest_analysis else None,
            fallback=self._heuristic_projects(text, lines),
        )

        # Experience items mirrored cleanly from verified records
        experience_list = [
            {
                "role": r["designation"],
                "company": r["company"],
                "period": f"{r['start_label']} – {r['end_label']}" if r["dates_verified"] else "Dates not verified",
                "highlights": r.get("highlights") or [],
            }
            for r in exp_calc["records"]
        ]

        inferred_titles = self._infer_job_titles(
            text=text,
            headline=latest_analysis.headline if latest_analysis else None,
            skills=set(canonical_first),
            full_time_months=exp_calc["full_time_months"],
        )

        return {
            "candidate_name": candidate_name,
            "email": email,
            "phone": phone,
            "location": location,
            "years_of_experience": exp_calc["full_time_years"],
            "full_time_months": exp_calc["full_time_months"],
            "internship_months": exp_calc["internship_months"],
            "total_verified_months": exp_calc["total_verified_months"],
            "overlap_months_deducted": exp_calc["overlap_months_deducted"],
            "verification_status": exp_calc["verification_status"],
            "confidence_label": exp_calc["confidence"],
            "experience_display": exp_calc["experience_display"],
            "employment_records_json": json.dumps(exp_calc["records"]),
            "calculation_details_json": json.dumps(exp_calc["calculation_details"]),
            "user_edited_experience": user_edited_flag,
            "seniority_level": exp_calc["seniority_band"],
            "education_level": edu_level,
            "technical_skills_json": json.dumps(all_skills),
            "education_json": json.dumps(education_list),
            "experience_json": json.dumps(experience_list),
            "projects_json": json.dumps(projects_list),
            "inferred_titles_json": json.dumps(inferred_titles),
        }

    def _extract_name(self, lines: List[str]) -> Optional[str]:
        for ln in lines[:4]:
            cleaned = re.sub(r"[|•\-].*$", "", ln).strip()
            if 2 <= len(cleaned.split()) <= 4 and not re.search(r"[@0-9:/]", cleaned):
                if cleaned.lower() not in {"curriculum vitae", "resume", "professional summary"}:
                    return cleaned
        return None

    def _extract_email(self, text: str) -> Optional[str]:
        m = re.search(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", text)
        return m.group(0) if m else None

    def _extract_phone(self, text: str) -> Optional[str]:
        m = re.search(r"(?:\+?\d{1,3}[\s\-]?)?(?:\(?\d{3,5}\)?[\s\-]?)?\d{3,5}[\s\-]?\d{4,5}", text)
        if m:
            candidate = m.group(0).strip()
            digits = re.sub(r"\D", "", candidate)
            if 10 <= len(digits) <= 13:
                return candidate
        return None

    def _extract_location(self, text: str) -> Optional[str]:
        known_hubs = [
            "Noida", "Greater Noida", "Gurgaon", "Gurugram", "New Delhi", "Delhi",
            "Bengaluru", "Bangalore", "Hyderabad", "Pune", "Mumbai", "Chennai",
            "Kolkata", "Bihar", "Muzaffarpur", "Mohali", "Chandigarh", "India",
            "San Francisco", "New York", "Seattle", "London", "Berlin", "Singapore", "Dubai",
        ]
        header = "\n".join(text.splitlines()[:6])
        for hub in known_hubs:
            if re.search(r"\b" + re.escape(hub) + r"\b", header, re.IGNORECASE):
                return hub
        return None

    def _infer_education_level(self, text: str) -> str:
        low = text.lower()
        if re.search(r"\b(?:ph\.?d|doctorate)\b", low):
            return "PhD"
        if re.search(r"\b(?:m\.?tech|m\.?s\.?|master|mba|mca)\b", low):
            return "Master's"
        if re.search(r"\b(?:b\.?tech|b\.?e\.?|b\.?s\.?|bachelor|bca|b\.?sc)\b", low):
            return "Bachelor's"
        return "Unspecified"

    def _extract_section_items(self, raw_json: Optional[str], fallback: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if raw_json:
            try:
                parsed = json.loads(raw_json)
                if isinstance(parsed, list) and parsed:
                    return parsed
            except Exception:
                pass
        return fallback

    def _heuristic_education(self, lines: List[str]) -> List[Dict[str, Any]]:
        results = []
        for ln in lines:
            if re.search(
                r"\b(b\.?tech|m\.?tech|bachelor|master|b\.?e\.|b\.?s\.|m\.?s\.|university|institute|college|iit|nit)\b",
                ln,
                re.IGNORECASE,
            ):
                results.append({"institution": ln, "degree": ln, "period": None, "details": None})
        return results[:3]

    def _heuristic_projects(self, text: str, lines: List[str]) -> List[Dict[str, Any]]:
        projects: List[Dict[str, Any]] = []
        in_projects = False
        for ln in lines:
            upper = re.sub(r"[:\-–—|•*#]+", " ", ln).strip().upper()
            if upper in {"PROJECT", "PROJECTS", "GENAI PROJECTS", "KEY PROJECTS", "ACADEMIC PROJECTS", "PERSONAL PROJECTS"}:
                in_projects = True
                continue
            if in_projects and upper in {"EDUCATION", "CERTIFICATION", "CERTIFICATIONS", "ACHIEVEMENTS", "SKILLS", "TECHNICAL SKILLS", "EXPERIENCE"}:
                in_projects = False
                continue
            if in_projects and not ln.startswith(("•", "-", "*")) and len(ln) <= 115:
                title = ln.split("|")[0].split("–")[0].strip()[:80]
                techs = extract_canonical_skills(ln)
                projects.append(
                    {
                        "name": title,
                        "technologies": techs,
                        "description": ln,
                    }
                )
        return projects[:6]

    def _infer_job_titles(
        self,
        text: str,
        headline: Optional[str],
        skills: set[str],
        full_time_months: int,
    ) -> List[str]:
        titles: List[str] = []

        # 1. Explicit header role banner (lines 2-4 with pipe separators and role nouns, not sentences)
        for ln in text.splitlines()[:5]:
            if "@" in ln or len(ln) > 95 or "." in ln:
                continue
            if re.search(r"\b(engineer|developer|scientist|analyst)\b", ln, re.IGNORECASE):
                for part in re.split(r"[|/•]", ln):
                    part_clean = part.strip()
                    if (
                        2 <= len(part_clean.split()) <= 4
                        and re.search(r"\b(engineer|developer|scientist|analyst)\b", part_clean, re.IGNORECASE)
                    ):
                        titles.append(part_clean)

        if headline and len(headline.split()) <= 6:
            titles.append(headline.strip())

        # 2. Skill-archetype matching — ONLY prefix 'Senior' if verified full-time >= 48 months (4+ yrs)
        scored_archetypes = []
        for role_name, required_set, min_hits in ROLE_ARCHETYPES:
            hits = len(skills.intersection(required_set))
            if hits >= min_hits:
                scored_archetypes.append((hits, role_name))

        scored_archetypes.sort(reverse=True)
        for _, role_name in scored_archetypes:
            if full_time_months >= 48 and not role_name.startswith("Senior"):
                titles.append(f"Senior {role_name}")
            else:
                titles.append(role_name)

        if not titles:
            titles.append("Software Engineer")

        seen = set()
        deduped = []
        for t in titles:
            low = t.lower()
            if low not in seen:
                seen.add(low)
                deduped.append(t)
        return deduped[:5]
