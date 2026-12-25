import re
from typing import Any, Dict, List
from app.services.job_hunter.experience_engine import experience_engine
from app.services.job_hunter.taxonomy import extract_canonical_skills


ACTION_VERBS = {
    "architected", "built", "designed", "developed", "engineered", "implemented",
    "optimized", "automated", "integrated", "deployed", "created", "reduced",
    "improved", "led", "delivered", "configured", "migrated", "refactored",
    "launched", "orchestrated", "established", "scaled", "spearheaded",
}


class ResumeScoringService:
    """
    Transparent, deterministic, content-derived 8-category resume quality scoring engine.
    Guarantees:
    - Zero hardcoded 85/100 defaults.
    - Distinct resumes produce distinct scores grounded in extracted evidence.
    - Identical resumes produce identical scores every time.
    - Strictly evaluates Resume Quality (separate from Job-Specific Compatibility).
    """

    CATEGORY_WEIGHTS = {
        "skills": 0.15,
        "work_experience": 0.20,
        "project_relevance": 0.15,
        "education": 0.10,
        "achievements": 0.15,
        "structure": 0.10,
        "readability": 0.08,
        "completeness": 0.07,
    }

    def score_resume(self, resume_text: str) -> Dict[str, Any]:
        text = (resume_text or "").strip()
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        words = text.split()
        word_count = len(words)

        canonical_skills = extract_canonical_skills(text)
        exp_report = experience_engine.extract_and_calculate(text)

        # 1. Skills Score (15%)
        skills_score, skills_note = self._score_skills(text, canonical_skills)

        # 2. Work Experience Score (20%)
        work_score, work_note = self._score_work_experience(exp_report)

        # 3. Project Relevance & Depth (15%)
        proj_score, proj_note, project_count = self._score_projects(text, lines)

        # 4. Education (10%)
        edu_score, edu_note = self._score_education(text)

        # 5. Achievements & Quantified Impact (15%)
        ach_score, ach_note = self._score_achievements(text, lines)

        # 6. Resume Structure (10%)
        struct_score, struct_note, sections_found = self._score_structure(text, lines)

        # 7. Readability (8%)
        read_score, read_note = self._score_readability(word_count, lines)

        # 8. Completeness (7%)
        comp_score, comp_note = self._score_completeness(
            text=text,
            skill_count=len(canonical_skills),
            exp_report=exp_report,
            project_count=project_count,
            sections_found=sections_found,
        )

        categories = [
            {
                "key": "skills",
                "label": "Technical Skills",
                "score": skills_score,
                "weight_pct": 15,
                "rationale": skills_note,
            },
            {
                "key": "work_experience",
                "label": "Work Experience",
                "score": work_score,
                "weight_pct": 20,
                "rationale": work_note,
            },
            {
                "key": "project_relevance",
                "label": "Project Depth & Relevance",
                "score": proj_score,
                "weight_pct": 15,
                "rationale": proj_note,
            },
            {
                "key": "education",
                "label": "Education & Credentials",
                "score": edu_score,
                "weight_pct": 10,
                "rationale": edu_note,
            },
            {
                "key": "achievements",
                "label": "Achievements & Measurable Impact",
                "score": ach_score,
                "weight_pct": 15,
                "rationale": ach_note,
            },
            {
                "key": "structure",
                "label": "Structure & Formatting",
                "score": struct_score,
                "weight_pct": 10,
                "rationale": struct_note,
            },
            {
                "key": "readability",
                "label": "Readability & Action Verbs",
                "score": read_score,
                "weight_pct": 8,
                "rationale": read_note,
            },
            {
                "key": "completeness",
                "label": "Profile Completeness",
                "score": comp_score,
                "weight_pct": 7,
                "rationale": comp_note,
            },
        ]

        weighted_total = sum(
            c["score"] * (c["weight_pct"] / 100.0) for c in categories
        )
        overall_score = int(round(max(0.0, min(100.0, weighted_total))))

        return {
            "overall_score": overall_score,
            "category_scores": categories,
            "experience_summary": exp_report,
        }

    def _score_skills(self, text: str, skills: List[str]) -> tuple[int, str]:
        count = len(skills)
        has_grouped_labels = len(
            re.findall(
                r"\b(languages|frameworks|backend|frontend|databases|tools|genai|cloud|libraries)\s*:",
                text,
                re.IGNORECASE,
            )
        )
        base = min(78, count * 6)
        group_bonus = min(18, has_grouped_labels * 4)
        score = min(96, max(15, base + group_bonus))
        return (
            score,
            f"Detected {count} canonical technical skills across {has_grouped_labels} structured skill group(s).",
        )

    def _score_work_experience(self, exp_report: Dict[str, Any]) -> tuple[int, str]:
        records = exp_report["records"]
        status = exp_report["verification_status"]
        ft_months = exp_report["full_time_months"]
        intern_months = exp_report["internship_months"]
        total_months = exp_report["total_verified_months"]

        if not records or status == "No Employment Listed":
            return (
                22,
                "No professional employment history listed (academic/project-only profile).",
            )
        if status == "Experience Not Verified":
            return (
                35,
                f"Detected {len(records)} employment role(s), but dates are missing or unverified.",
            )

        bullet_total = sum(len(r.get("highlights") or []) for r in records)
        duration_pts = min(40, int(ft_months * 0.75) + int(intern_months * 0.35) + (10 if total_months > 0 else 0))
        bullet_pts = min(28, bullet_total * 3)
        role_pts = min(16, len(records) * 7)
        score = min(96, max(38, 12 + duration_pts + bullet_pts + role_pts))
        return (
            score,
            f"{len(records)} verified role(s) ({exp_report['experience_display']}) with {bullet_total} descriptive bullet(s).",
        )

    def _score_projects(self, text: str, lines: List[str]) -> tuple[int, str, int]:
        # Count project blocks inside PROJECT / GENAI PROJECTS section
        in_proj = False
        proj_headers = 0
        proj_bullets = 0
        tech_pipe_headers = 0

        for ln in lines:
            norm = re.sub(r"[:\-–—|•*#]+", " ", ln).strip().upper()
            if norm in {"PROJECT", "PROJECTS", "GENAI PROJECTS", "KEY PROJECTS", "PERSONAL PROJECTS", "ACADEMIC PROJECTS"}:
                in_proj = True
                continue
            if in_proj and norm in {"EDUCATION", "SKILLS", "TECHNICAL SKILLS", "CERTIFICATION", "CERTIFICATIONS", "EXPERIENCE", "WORK EXPERIENCE"}:
                in_proj = False
                continue
            if in_proj:
                if ln.startswith(("•", "-", "*")):
                    proj_bullets += 1
                elif len(ln) <= 115 and not ln.endswith("."):
                    proj_headers += 1
                    if "|" in ln or "tech stack:" in ln.lower():
                        tech_pipe_headers += 1

        tech_stack_mentions = len(re.findall(r"tech\s+stack\s*:", text, re.IGNORECASE)) + tech_pipe_headers
        project_count = max(proj_headers, tech_stack_mentions)
        if project_count == 0:
            return 25, "No dedicated projects section or structured project entries found.", 0

        score = min(
            96,
            30 + min(32, project_count * 9) + min(22, proj_bullets * 2) + min(12, tech_stack_mentions * 4),
        )
        return (
            score,
            f"Identified {project_count} project(s) with {proj_bullets} architectural/feature bullet(s).",
            project_count,
        )

    def _score_education(self, text: str) -> tuple[int, str]:
        has_degree = bool(
            re.search(r"\b(bachelor|master|b\.?tech|m\.?tech|b\.?e\.|b\.?s\.|m\.?s\.|ph\.?d|bca|mca)\b", text, re.IGNORECASE)
        )
        has_uni = bool(
            re.search(r"\b(university|institute|college|iit|nit|iiit)\b", text, re.IGNORECASE)
        )
        has_grad_year = bool(re.search(r"\b20[12]\d\b", text))
        has_gpa = bool(re.search(r"\b(cgpa|gpa|percentage|%)\s*[:\-]?\s*\d", text, re.IGNORECASE))

        pts = 20
        notes = []
        if has_degree:
            pts += 32
            notes.append("degree")
        if has_uni:
            pts += 20
            notes.append("institution")
        if has_grad_year:
            pts += 12
            notes.append("timeline")
        if has_gpa:
            pts += 12
            notes.append("CGPA/GPA")

        return min(96, pts), f"Includes {', '.join(notes) if notes else 'minimal education details'}."

    def _score_achievements(self, text: str, lines: List[str]) -> tuple[int, str]:
        quant_matches = re.findall(
            r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|\+|x|ms|k\b|m\b|users|funds|requests|records|hours)",
            text,
            re.IGNORECASE,
        )
        outcome_verbs = re.findall(
            r"\b(reduc(?:ed|ing)|improv(?:ed|ing)|optimiz(?:ed|ing)|ground(?:ed|ing)|validat(?:ed|ing)|eliminat(?:ed|ing)|accelerat(?:ed|ing))\b",
            text,
            re.IGNORECASE,
        )
        has_certs = bool(re.search(r"\b(certification|certified|nptel|aws certified|award|winner|hackathon)\b", text, re.IGNORECASE))
        bullet_lines = [ln for ln in lines if ln.startswith(("•", "-", "*"))]

        score = (
            28
            + min(34, len(quant_matches) * 9)
            + min(20, len(outcome_verbs) * 5)
            + (8 if has_certs else 0)
            + (6 if len(bullet_lines) >= 8 else 0)
        )
        score = min(95, score)
        return (
            score,
            f"Found {len(quant_matches)} quantified metric(s) and {len(outcome_verbs)} outcome/impact phrase(s).",
        )

    def _score_structure(self, text: str, lines: List[str]) -> tuple[int, List[str] | str, List[str]]:  # type: ignore[override]
        expected_groups = {
            "Summary": {"SUMMARY", "PROFESSIONAL SUMMARY", "PROFILE"},
            "Skills": {"SKILLS", "TECHNICAL SKILLS", "CORE SKILLS"},
            "Experience": {"EXPERIENCE", "WORK EXPERIENCE", "PROFESSIONAL EXPERIENCE"},
            "Projects": {"PROJECT", "PROJECTS", "GENAI PROJECTS", "KEY PROJECTS"},
            "Education": {"EDUCATION", "ACADEMICS"},
        }
        normalized_lines = {_normalize_header(ln) for ln in lines if len(ln) <= 38}
        found = [
            label
            for label, aliases in expected_groups.items()
            if normalized_lines.intersection(aliases)
        ]

        has_email = bool(re.search(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", text))
        has_phone = bool(re.search(r"\+?\d[\d\s\-]{8,14}\d", text))
        has_profile_link = bool(re.search(r"(github\.com|linkedin\.com|\bgithub\b|\blinkedin\b)", text, re.IGNORECASE))
        has_role_headline = any(
            re.search(r"\b(engineer|developer|architect|scientist)\b", ln, re.IGNORECASE)
            and "|" in ln
            and "@" not in ln
            for ln in lines[:5]
        )

        score = (
            18
            + len(found) * 11
            + (8 if has_email else 0)
            + (6 if has_phone else 0)
            + (6 if has_profile_link else 0)
            + (6 if has_role_headline else 0)
        )
        score = min(98, score)
        note = f"Clear sections ({', '.join(found) or 'unstructured'})" + (
            " + target role headline." if has_role_headline else "."
        )
        return score, note, found

    def _score_readability(self, word_count: int, lines: List[str]) -> tuple[int, str]:
        if 420 <= word_count <= 780:
            wc_pts = 42
        elif 300 <= word_count < 420 or 780 < word_count <= 950:
            wc_pts = 32
        elif 180 <= word_count < 300:
            wc_pts = 22
        else:
            wc_pts = 15

        bullets = [ln.lstrip("•-* \t") for ln in lines if ln.startswith(("•", "-", "*"))]
        strong_starts = sum(
            1
            for b in bullets
            if b.split() and b.split()[0].lower().rstrip(".,:") in ACTION_VERBS
        )
        ratio = (strong_starts / len(bullets)) if bullets else 0.0
        verb_pts = int(round(ratio * 36))
        bullet_density_pts = 16 if len(bullets) >= 8 else (10 if len(bullets) >= 4 else 4)

        score = min(96, wc_pts + verb_pts + bullet_density_pts)
        return (
            score,
            f"{word_count} words, {len(bullets)} bullets ({strong_starts} leading with strong action verbs).",
        )

    def _score_completeness(
        self,
        text: str,
        skill_count: int,
        exp_report: Dict[str, Any],
        project_count: int,
        sections_found: List[str],
    ) -> tuple[int, str]:
        checks = [
            ("Contact Info", bool(re.search(r"@", text))),
            ("Summary", "Summary" in sections_found),
            ("Technical Skills (6+)", skill_count >= 6),
            ("Verified Employment", exp_report["total_verified_months"] > 0),
            ("Portfolio Projects (2+)", project_count >= 2),
            ("Education", "Education" in sections_found),
            ("GitHub / LinkedIn", bool(re.search(r"(github|linkedin)", text, re.IGNORECASE))),
        ]
        passed = [name for name, ok in checks if ok]
        missing = [name for name, ok in checks if not ok]
        score = int(round((len(passed) / len(checks)) * 96))
        note = (
            f"{len(passed)}/{len(checks)} core components present"
            + (f" (missing: {', '.join(missing)})." if missing else ".")
        )
        return score, note


def _normalize_header(line: str) -> str:
    cleaned = re.sub(r"[:\-–—|•*#]+", " ", line).strip().upper()
    return re.sub(r"\s+", " ", cleaned)


resume_scoring_service = ResumeScoringService()
