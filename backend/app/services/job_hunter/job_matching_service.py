import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.models import DiscoveredJob, DiscoveredJobEvaluation, Resume, ResumeProfile
from app.services.job_hunter.currency_service import currency_service
from app.services.job_hunter.job_normalization_service import ALL_INDIA_TOKENS
from app.services.job_hunter.keyword_analysis_service import KeywordAnalysisService
from app.services.job_hunter.taxonomy import (
    extract_canonical_skills,
    is_relevant_tech_role_title,
    is_unrelated_non_tech_title,
)

# Transparent 5-factor scoring weights summing to 1.00 (100%)
WEIGHT_MANDATORY_SKILLS = 0.40
WEIGHT_PREFERRED_AND_KEYWORDS = 0.15
WEIGHT_EXPERIENCE = 0.20
WEIGHT_RESPONSIBILITIES_PROJECTS = 0.15
WEIGHT_EDUCATION = 0.10
SCORING_VERSION = "Transparent Weighted Engine v3 (5-Factor + Domain & Seniority Guards)"


class JobMatchingService:
    """
    High-precision, domain-aware Resume-to-JD compatibility engine.
    - Penalizes unrelated job categories (e.g. Freelance Writer, Sales, Customer Service).
    - Prevents single-keyword score inflation by enforcing realistic skill denominators.
    - Evaluates verified professional experience (never graduation-year spans).
    - Evaluates location and salary compatibility and generates explicit reasons.
    """

    def __init__(self, db: Session):
        self.db = db
        self.keyword_service = KeywordAnalysisService()

    def evaluate_and_save(
        self,
        resume: Resume,
        profile: ResumeProfile,
        job: DiscoveredJob,
        preferred_region: Optional[str] = None,
        min_salary_lpa: Optional[float] = None,
    ) -> DiscoveredJobEvaluation:
        kw_intel = self.keyword_service.analyze_keywords(resume, profile, job)

        existing_kws = [item["keyword"] for item in kw_intel["existing_keywords"]]
        missing_mandatory = kw_intel["missing_mandatory_skills"]
        missing_preferred = kw_intel["missing_preferred_skills"]
        keyword_coverage_pct = float(kw_intel["keyword_coverage_pct"])

        unrelated_category = is_unrelated_non_tech_title(job.title)
        tech_role = is_relevant_tech_role_title(job.title)

        # 1. Mandatory & Core Skills Score (40%) — enforce minimum denominator of 4 so 1 stray keyword != 100%
        raw_mandatory_total = len(existing_kws) + len(missing_mandatory)
        effective_denom = max(4, raw_mandatory_total)
        if raw_mandatory_total > 0:
            mandatory_score = round((len(existing_kws) / effective_denom) * 100.0, 1)
        else:
            mandatory_score = 0.0

        # 2. Preferred Skills & Keyword Coverage Score (15%)
        if raw_mandatory_total == 0 and not missing_preferred:
            pref_kw_score = 0.0
        elif missing_preferred:
            pref_penalty = min(45.0, len(missing_preferred) * 10.0)
            pref_kw_score = round(
                max(10.0, (keyword_coverage_pct * 0.7) + ((100.0 - pref_penalty) * 0.3)), 1
            )
        else:
            pref_kw_score = round(min(100.0, keyword_coverage_pct), 1)

        skills_match_pct = round((mandatory_score * 0.75) + (pref_kw_score * 0.25), 1)

        # 3. Verified Experience & Seniority Compatibility Score (20%)
        exp_score, exp_explanation = self._score_verified_experience(profile, job)

        # 4. Responsibilities & Relevant Projects Score (15%)
        resp_score, resp_explanation, relevant_projects = self._score_responsibilities_and_projects(
            resume, profile, job
        )

        # 5. Education Compatibility Score (10%)
        edu_score, edu_explanation = self._score_education(profile, job)

        breakdown = [
            {
                "dimension": "Mandatory & Core Skills",
                "raw_score_pct": mandatory_score,
                "weight": WEIGHT_MANDATORY_SKILLS,
                "weighted_points": round(mandatory_score * WEIGHT_MANDATORY_SKILLS, 2),
                "explanation": (
                    f"Matched {len(existing_kws)} skill(s) across {effective_denom} expected core requirements; "
                    f"{len(missing_mandatory)} mandatory gap(s)."
                ),
            },
            {
                "dimension": "Preferred Skills & Keyword Coverage",
                "raw_score_pct": pref_kw_score,
                "weight": WEIGHT_PREFERRED_AND_KEYWORDS,
                "weighted_points": round(pref_kw_score * WEIGHT_PREFERRED_AND_KEYWORDS, 2),
                "explanation": (
                    f"{keyword_coverage_pct}% JD keyword coverage; {len(missing_preferred)} preferred gap(s)."
                ),
            },
            {
                "dimension": "Verified Experience & Seniority",
                "raw_score_pct": exp_score,
                "weight": WEIGHT_EXPERIENCE,
                "weighted_points": round(exp_score * WEIGHT_EXPERIENCE, 2),
                "explanation": exp_explanation,
            },
            {
                "dimension": "Responsibilities & Relevant Projects",
                "raw_score_pct": resp_score,
                "weight": WEIGHT_RESPONSIBILITIES_PROJECTS,
                "weighted_points": round(resp_score * WEIGHT_RESPONSIBILITIES_PROJECTS, 2),
                "explanation": resp_explanation,
            },
            {
                "dimension": "Education & Qualifications",
                "raw_score_pct": edu_score,
                "weight": WEIGHT_EDUCATION,
                "weighted_points": round(edu_score * WEIGHT_EDUCATION, 2),
                "explanation": edu_explanation,
            },
        ]

        raw_weighted_sum = sum(item["weighted_points"] for item in breakdown)

        # Domain / Category mismatch penalty
        domain_penalty = 0.0
        if unrelated_category:
            domain_penalty = 45.0
        elif not tech_role and len(existing_kws) <= 1:
            domain_penalty = 30.0

        if domain_penalty > 0:
            breakdown.append(
                {
                    "dimension": "Role Category & Domain Alignment",
                    "raw_score_pct": 0.0,
                    "weight": 0.0,
                    "weighted_points": -domain_penalty,
                    "explanation": f"Role title '{job.title}' is outside your target software/AI engineering discipline (-{int(domain_penalty)} pts penalty).",
                }
            )

        overall_match = round(min(100.0, max(4.0, raw_weighted_sum - domain_penalty)), 1)
        if unrelated_category:
            overall_match = min(overall_match, 18.0)
        # Seniority guard: a large experience gap cannot be offset by keyword overlap
        if exp_score <= 40.0 and not unrelated_category:
            overall_match = min(overall_match, 52.0)
            breakdown.append(
                {
                    "dimension": "Seniority Guard",
                    "raw_score_pct": exp_score,
                    "weight": 0.0,
                    "weighted_points": 0.0,
                    "explanation": "Score capped at 52%: required seniority is well above your verified experience.",
                }
            )

        loc_compat = self._assess_location_compatibility(profile, job, preferred_region)
        sal_compat = self._assess_salary_compatibility(job, min_salary_lpa)
        reasons = self._build_score_reasons(
            existing_kws=existing_kws,
            missing_mandatory=missing_mandatory,
            missing_preferred=missing_preferred,
            exp_explanation=exp_explanation,
            loc_compat=loc_compat,
            unrelated_category=unrelated_category,
            relevant_projects=relevant_projects,
        )

        why_matches = self._build_suitability_narrative(
            overall_match=overall_match,
            job=job,
            existing_kws=existing_kws,
            missing_mandatory=missing_mandatory,
            exp_explanation=exp_explanation,
            relevant_projects=relevant_projects,
            unrelated_category=unrelated_category,
        )

        improvements = self._build_recommended_improvements(
            missing_mandatory=missing_mandatory,
            missing_preferred=missing_preferred,
            recommended_kws=kw_intel["recommended_keywords"],
            relevant_projects=relevant_projects,
            job=job,
        )

        stmt = select(DiscoveredJobEvaluation).where(
            DiscoveredJobEvaluation.resume_id == resume.id,
            DiscoveredJobEvaluation.job_id == job.id,
        )
        existing_eval = self.db.scalars(stmt).first()

        fields = {
            "overall_match_pct": overall_match,
            "skills_match_pct": skills_match_pct,
            "experience_compatibility_pct": exp_score,
            "education_compatibility_pct": edu_score,
            "responsibilities_match_pct": resp_score,
            "keyword_coverage_pct": keyword_coverage_pct,
            "weight_breakdown_json": json.dumps(breakdown),
            "matching_skills_json": json.dumps(existing_kws),
            "missing_mandatory_skills_json": json.dumps(missing_mandatory),
            "missing_preferred_skills_json": json.dumps(missing_preferred),
            "experience_comparison": exp_explanation,
            "location_compatibility": loc_compat,
            "salary_compatibility": sal_compat,
            "score_reasons_json": json.dumps(reasons),
            "responsibilities_comparison": resp_explanation,
            "relevant_projects_json": json.dumps(relevant_projects),
            "suitability_explanation": why_matches,
            "recommended_improvements_json": json.dumps(improvements),
            "existing_keywords_json": json.dumps(kw_intel["existing_keywords"]),
            "missing_keywords_intel_json": json.dumps(kw_intel["missing_keywords_intel"]),
            "recommended_keywords_json": json.dumps(kw_intel["recommended_keywords"]),
            "scoring_method": SCORING_VERSION,
            "evaluated_at": datetime.now(timezone.utc),
        }

        if existing_eval:
            for k, v in fields.items():
                setattr(existing_eval, k, v)
            self.db.commit()
            self.db.refresh(existing_eval)
            return existing_eval

        evaluation = DiscoveredJobEvaluation(
            resume_id=resume.id,
            job_id=job.id,
            **fields,
        )
        self.db.add(evaluation)
        self.db.commit()
        self.db.refresh(evaluation)
        return evaluation

    def _score_verified_experience(
        self, profile: ResumeProfile, job: DiscoveredJob
    ) -> tuple[float, str]:
        ver_status = profile.verification_status or "Not Verified"
        ft_months = profile.full_time_months or 0
        total_months = profile.total_verified_months or 0
        cand_years = round(ft_months / 12.0, 1)
        exp_label = profile.experience_display or "0 mos"

        req_min = job.experience_min_years
        req_max = job.experience_max_years
        title_low = (job.title or "").lower()

        if ver_status == "Experience Not Verified":
            return (
                50.0,
                "Resume employment dates are unverified; verify dates in Experience Profile for exact seniority matching.",
            )

        if req_min is not None:
            if cand_years >= req_min:
                if req_max and cand_years > req_max + 4:
                    return (
                        85.0,
                        f"Verified experience ({exp_label}) exceeds JD range ({req_min}–{req_max} yrs).",
                    )
                return (
                    96.0,
                    f"Verified experience ({exp_label}) satisfies JD requirement ({req_min}+ yrs).",
                )
            # Candidate has less verified experience than JD minimum
            effective_yrs = max(cand_years, round(total_months / 12.0, 1) * 0.7)
            gap = round(req_min - cand_years, 1)
            if req_min >= 5 and cand_years < 2:
                return (
                    28.0,
                    f"Seniority mismatch: JD requires {req_min}+ yrs; verified full-time is {exp_label} ({gap} yr gap).",
                )
            ratio = max(0.2, effective_yrs / max(req_min, 1.0))
            score = round(min(78.0, ratio * 82.0), 1)
            return (
                score,
                f"JD requests {req_min}+ yrs; verified profile shows {exp_label} ({gap} yr stretch).",
            )

        # Infer seniority expectation from job title when JD omits year numbers
        if any(w in title_low for w in ["principal", "staff", "director", "head of", "vp"]):
            if cand_years >= 6:
                return 92.0, f"Staff/Principal seniority compatible with {exp_label}."
            return 25.0, f"Seniority gap: Staff/Principal title vs verified {exp_label}."

        if any(w in title_low for w in ["senior", "sr.", "tech lead", "lead ", "architect", "manager"]):
            if cand_years >= 4:
                return 93.0, f"Senior role compatible with verified {exp_label}."
            if cand_years >= 2:
                return 68.0, f"Senior title is a moderate stretch for verified {exp_label}."
            return 38.0, f"Seniority stretch: Senior/Lead title vs verified {exp_label}."

        if any(w in title_low for w in ["intern", "trainee", "junior", "entry", "graduate", "associate", "fresher"]):
            if cand_years <= 3:
                return 95.0, f"Early-career / Associate level aligns well with {exp_label}."
            return 76.0, f"Junior/Associate title; verified experience is {exp_label}."

        # Standard mid/open level role without seniority prefix
        if total_months > 0:
            return 84.0, f"Open-level engineering role compatible with verified {exp_label}."
        return 70.0, f"Open-level role; candidate has academic/project profile ({exp_label})."

    def _score_responsibilities_and_projects(
        self, resume: Resume, profile: ResumeProfile, job: DiscoveredJob
    ) -> tuple[float, str, List[Dict[str, Any]]]:
        if is_unrelated_non_tech_title(job.title):
            return 10.0, "Job responsibilities do not match software or AI engineering.", []

        jd_text = (job.description or "").lower()
        resume_text = (resume.extracted_text or "").lower()

        action_themes = [
            ("Backend & API services", ["api", "backend", "microservice", "endpoint", "fastapi", "spring"]),
            ("Frontend & UI applications", ["frontend", "ui", "dashboard", "component", "react", "javascript"]),
            ("GenAI, LLM & RAG systems", ["genai", "llm", "rag", "langchain", "langgraph", "agent", "prompt"]),
            ("Data & SQL persistence", ["database", "sql", "postgres", "mysql", "vector", "query"]),
            ("Architecture & reliability", ["scale", "performance", "testing", "multithread", "deploy", "cloud"]),
        ]

        jd_themes = []
        matched_themes = []
        for label, tokens in action_themes:
            if any(t in jd_text for t in tokens):
                jd_themes.append(label)
                if any(t in resume_text for t in tokens):
                    matched_themes.append(label)

        theme_ratio = (len(matched_themes) / len(jd_themes)) if jd_themes else 0.35

        jd_skills_set = set(extract_canonical_skills(f"{job.title} {job.description}"))
        try:
            raw_projects = json.loads(profile.projects_json or "[]")
        except Exception:
            raw_projects = []

        relevant_projects: List[Dict[str, Any]] = []
        for proj in raw_projects:
            if not isinstance(proj, dict):
                continue
            p_name = str(proj.get("name") or "Project")
            p_desc = str(proj.get("description") or "")
            p_techs = set(proj.get("technologies") or []) | set(
                extract_canonical_skills(f"{p_name} {p_desc}")
            )
            overlap = sorted(p_techs.intersection(jd_skills_set))
            if overlap:
                relevant_projects.append(
                    {
                        "name": p_name,
                        "matched_technologies": overlap,
                        "relevance_note": f"Directly demonstrates {', '.join(overlap)} required by {job.title}.",
                    }
                )

        proj_bonus = min(18.0, len(relevant_projects) * 7.0)
        score = round(min(100.0, (theme_ratio * 82.0) + proj_bonus), 1)
        explanation = (
            f"Aligned on {len(matched_themes)}/{len(jd_themes) or 1} technical responsibility areas "
            f"with {len(relevant_projects)} skill-matched project(s)."
        )
        return score, explanation, relevant_projects

    def _score_education(self, profile: ResumeProfile, job: DiscoveredJob) -> tuple[float, str]:
        jd_low = (job.description or "").lower()
        cand_edu = profile.education_level or "Unspecified"

        requires_phd = bool(re.search(r"\bph\.?d\b|\bdoctorate\b", jd_low)) and "or master" not in jd_low
        requires_masters = bool(re.search(r"\bmaster'?s\b|\bm\.?s\.?\b|\bm\.?tech\b", jd_low)) and "bachelor" not in jd_low
        requires_bachelors = bool(
            re.search(r"\bbachelor'?s\b|\bb\.?s\.?\b|\bb\.?tech\b|\bcomputer science\b|\bdegree\b", jd_low)
        )

        rank = {"PhD": 4, "Master's": 3, "Bachelor's": 2, "Unspecified": 1}
        c_rank = rank.get(cand_edu, 1)

        if requires_phd:
            return (98.0, "PhD qualification matched.") if c_rank >= 4 else (50.0, f"JD requires PhD; resume lists {cand_edu}.")
        if requires_masters:
            return (96.0, f"{cand_edu} meets Master's expectation.") if c_rank >= 3 else (70.0, f"JD prefers Master's; resume lists {cand_edu}.")
        if requires_bachelors:
            return (95.0, f"{cand_edu} meets Bachelor's CS/Engineering requirement.") if c_rank >= 2 else (72.0, "Technical degree expected.")
        return 90.0, f"Education compatible ({cand_edu})."

    def _assess_location_compatibility(
        self, profile: ResumeProfile, job: DiscoveredJob, preferred_region: Optional[str]
    ) -> str:
        cand_loc = (profile.location or "India").lower()
        job_loc = job.location or "Unspecified"
        low_j = job_loc.lower()

        cand_in_india = any(tok in cand_loc for tok in ALL_INDIA_TOKENS)
        job_in_india = any(tok in low_j for tok in ALL_INDIA_TOKENS)

        if cand_loc and cand_loc in low_j:
            return f"Exact City Match ({job_loc})"
        if cand_in_india and job_in_india:
            return f"India Domestic Match ({job_loc})"
        if job.work_mode == "Remote" and any(w in low_j for w in ["india", "worldwide", "anywhere", "apac"]):
            return f"Remote Eligible from India ({job_loc})"
        if preferred_region == "global":
            return f"International Role ({job_loc} • Check visa/relocation policy)"
        if cand_in_india and not job_in_india:
            return f"International Location ({job_loc} • May require local work authorization)"
        return f"{job.work_mode} — {job_loc}"

    def _assess_salary_compatibility(
        self, job: DiscoveredJob, min_salary_lpa: Optional[float]
    ) -> str:
        sal_info = currency_service.build_salary_display(
            salary_min=job.salary_min,
            salary_max=job.salary_max,
            salary_currency=job.salary_currency,
            salary_text=job.salary_text,
            search_mode="india" if job.region_scope == "india" else "global",
        )
        if sal_info["display_primary"] == "Salary not disclosed":
            return "Not disclosed by employer"
        inr_max = sal_info["annual_inr_max"] or sal_info["annual_inr_min"]
        if min_salary_lpa and inr_max:
            target_inr = min_salary_lpa * 100000.0
            if inr_max >= target_inr:
                return f"Meets ≥ ₹{min_salary_lpa:g} LPA target ({sal_info['display_primary']})"
            return f"Below ₹{min_salary_lpa:g} LPA filter ({sal_info['display_primary']})"
        if sal_info["display_secondary"]:
            return f"{sal_info['display_primary']} ({sal_info['display_secondary']})"
        return sal_info["display_primary"]

    def _build_score_reasons(
        self,
        existing_kws: List[str],
        missing_mandatory: List[str],
        missing_preferred: List[str],
        exp_explanation: str,
        loc_compat: str,
        unrelated_category: bool,
        relevant_projects: List[Dict[str, Any]],
    ) -> List[str]:
        reasons: List[str] = []
        if unrelated_category:
            reasons.append("Penalty applied: Role belongs to an unrelated non-engineering job category.")
            return reasons

        if existing_kws:
            reasons.append(f"Matched {len(existing_kws)} required skill(s): {', '.join(existing_kws[:6])}.")
        else:
            reasons.append("Low technical overlap: 0 core JD technologies detected in resume.")

        if missing_mandatory:
            reasons.append(f"Missing mandatory requirement(s): {', '.join(missing_mandatory[:5])}.")
        if missing_preferred:
            reasons.append(f"Missing preferred bonus skill(s): {', '.join(missing_preferred[:4])}.")

        reasons.append(exp_explanation)
        if relevant_projects:
            reasons.append(
                f"Backed by {len(relevant_projects)} relevant project(s): {', '.join(p['name'] for p in relevant_projects[:2])}."
            )
        reasons.append(f"Location: {loc_compat}.")
        return reasons

    def _build_suitability_narrative(
        self,
        overall_match: float,
        job: DiscoveredJob,
        existing_kws: List[str],
        missing_mandatory: List[str],
        exp_explanation: str,
        relevant_projects: List[Dict[str, Any]],
        unrelated_category: bool,
    ) -> str:
        if unrelated_category:
            return (
                f"Low Suitability ({overall_match}%): '{job.title}' is a non-engineering role outside your "
                "verified technical background."
            )
        tier = (
            "High Match"
            if overall_match >= 75
            else "Moderate Match"
            if overall_match >= 52
            else "Low / Stretch Match"
        )
        matched_str = ", ".join(existing_kws[:6]) if existing_kws else "minimal overlapping technologies"
        gap_str = (
            f" Primary mandatory gaps: {', '.join(missing_mandatory[:4])}."
            if missing_mandatory
            else " Core technical stack aligns cleanly."
        )
        proj_str = (
            f" Your project '{relevant_projects[0]['name']}' provides direct supporting evidence."
            if relevant_projects
            else ""
        )
        return (
            f"{tier} ({overall_match}%) for {job.title} at {job.company_name} based on {matched_str}. "
            f"{exp_explanation}{gap_str}{proj_str}"
        )

    def _build_recommended_improvements(
        self,
        missing_mandatory: List[str],
        missing_preferred: List[str],
        recommended_kws: List[Dict[str, str]],
        relevant_projects: List[Dict[str, Any]],
        job: DiscoveredJob,
    ) -> List[str]:
        tips: List[str] = []
        if recommended_kws:
            legit_list = ", ".join(item["keyword"] for item in recommended_kws[:4])
            tips.append(f"Surface legitimate adjacent terminology supported by your stack: {legit_list}.")
        if missing_mandatory:
            tips.append(
                f"Close mandatory skill gaps ({', '.join(missing_mandatory[:4])}) via verified project work before applying."
            )
        if missing_preferred:
            tips.append(f"Optional bonus skills mentioned: {', '.join(missing_preferred[:4])}.")
        if relevant_projects:
            tips.append(
                f"Lead with '{relevant_projects[0]['name']}' when tailoring your resume for {job.company_name}."
            )
        return tips
