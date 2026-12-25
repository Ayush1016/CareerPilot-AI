import json
import re
from typing import Any, Dict, List, Set, Tuple
from app.db.models import DiscoveredJob, Resume, ResumeProfile
from app.services.job_hunter.taxonomy import (
    LEGITIMATE_ADJACENT_KEYWORDS,
    SKILL_ALIASES,
    extract_canonical_skills,
)

_PREFERRED_MARKERS = (
    "preferred",
    "nice to have",
    "nice-to-have",
    "bonus",
    "plus",
    "good to have",
    "desirable",
    "optional",
)


class KeywordAnalysisService:
    """
    Produces three rigorous keyword intelligence categories comparing a Resume against a JD:
    A. Existing keywords (already demonstrated in the resume with evidence)
    B. Missing keywords (with mandatory/preferred classification, why it matters, target section, and project/experience guidance)
    C. Recommended keywords (terminology legitimately supported by the candidate's actual adjacent stack—never fabricated)
    """

    def analyze_keywords(
        self,
        resume: Resume,
        profile: ResumeProfile,
        job: DiscoveredJob,
    ) -> Dict[str, Any]:
        resume_text = resume.extracted_text or ""
        jd_full = f"{job.title}\n{job.description or ''}"
        jd_sentences = [
            s.strip()
            for s in re.split(r"[\n.!?;]+", jd_full)
            if s and len(s.strip()) >= 8
        ]

        resume_skills_list = self._parse_json_list(profile.technical_skills_json)
        resume_skills_lower = {s.lower(): s for s in resume_skills_list}
        for s in extract_canonical_skills(resume_text):
            resume_skills_lower.setdefault(s.lower(), s)

        projects = self._parse_json_list(profile.projects_json)
        experiences = self._parse_json_list(profile.experience_json)

        jd_skills = extract_canonical_skills(jd_full)
        mandatory_skills, preferred_skills, sentence_map = self._classify_jd_skills(
            jd_skills, jd_sentences
        )

        # Also detect high-signal domain phrases from JD
        domain_terms = self._extract_domain_terms(jd_full)
        for term in domain_terms:
            if term.lower() not in {s.lower() for s in jd_skills}:
                ctx = self._find_context_sentence(term, jd_sentences)
                is_pref = any(m in ctx.lower() for m in _PREFERRED_MARKERS)
                if is_pref:
                    preferred_skills.append(term)
                else:
                    mandatory_skills.append(term)
                sentence_map[term] = ctx

        existing_keywords: List[Dict[str, str]] = []
        missing_mandatory: List[str] = []
        missing_preferred: List[str] = []
        missing_intel: List[Dict[str, str]] = []

        all_jd_keywords = []
        seen_kw: Set[str] = set()
        for kw, level in [(k, "Mandatory") for k in mandatory_skills] + [
            (k, "Preferred") for k in preferred_skills
        ]:
            low = kw.lower()
            if low in seen_kw:
                continue
            seen_kw.add(low)
            all_jd_keywords.append((kw, level))

        resume_sentences = [
            ln.strip() for ln in resume_text.splitlines() if ln and len(ln.strip()) >= 6
        ]

        for kw, req_level in all_jd_keywords:
            evidence = self._find_resume_evidence(kw, resume_text, resume_sentences, resume_skills_lower)
            if evidence:
                existing_keywords.append({"keyword": kw, "evidence": evidence})
            else:
                if req_level == "Mandatory":
                    missing_mandatory.append(kw)
                else:
                    missing_preferred.append(kw)

                jd_ctx = sentence_map.get(kw) or f"Listed in {job.title} job requirements."
                why_matters = self._build_why_it_matters(kw, req_level, jd_ctx, job.title)
                target_section = self._suggest_section(kw)
                demo_guidance = self._suggest_project_or_experience_anchor(
                    kw, projects, experiences
                )
                missing_intel.append(
                    {
                        "keyword": kw,
                        "requirement_level": req_level,
                        "why_it_matters": why_matters,
                        "suggested_resume_section": target_section,
                        "demonstrating_project_or_experience": demo_guidance,
                    }
                )

        # Category C: Recommended Keywords legitimately supported by candidate's actual skills
        recommended_keywords = self._compute_legitimate_recommendations(
            resume_skills=set(resume_skills_lower.values()),
            existing_kw_lower={item["keyword"].lower() for item in existing_keywords},
            jd_keywords_lower=seen_kw,
            resume_text=resume_text,
        )

        total_required = len(all_jd_keywords)
        coverage_pct = (
            round((len(existing_keywords) / total_required) * 100.0, 1)
            if total_required > 0
            else 0.0
        )

        return {
            "existing_keywords": existing_keywords,
            "missing_mandatory_skills": missing_mandatory,
            "missing_preferred_skills": missing_preferred,
            "missing_keywords_intel": missing_intel,
            "recommended_keywords": recommended_keywords,
            "keyword_coverage_pct": coverage_pct,
        }

    def _parse_json_list(self, raw: str | None) -> List[Any]:
        if not raw:
            return []
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _classify_jd_skills(
        self, skills: List[str], sentences: List[str]
    ) -> Tuple[List[str], List[str], Dict[str, str]]:
        mandatory: List[str] = []
        preferred: List[str] = []
        sentence_map: Dict[str, str] = {}
        in_preferred_block = False

        for skill in skills:
            patterns = SKILL_ALIASES.get(skill, [re.escape(skill.lower())])
            matched_sentence = ""
            skill_is_pref = False
            in_preferred_block = False

            for sent in sentences:
                low_s = sent.lower()
                if len(low_s) < 55 and any(m in low_s for m in _PREFERRED_MARKERS):
                    in_preferred_block = True
                elif len(low_s) < 55 and any(
                    r in low_s for r in ("responsibilities", "requirements", "must have", "essential")
                ):
                    in_preferred_block = False

                if any(re.search(r"(?<![a-z0-9])" + p + r"(?![a-z0-9])", low_s) for p in patterns):
                    matched_sentence = sent[:220]
                    if in_preferred_block or any(m in low_s for m in _PREFERRED_MARKERS):
                        skill_is_pref = True
                    break

            sentence_map[skill] = matched_sentence
            if skill_is_pref:
                preferred.append(skill)
            else:
                mandatory.append(skill)

        return mandatory, preferred, sentence_map

    def _extract_domain_terms(self, jd_text: str) -> List[str]:
        curated_phrases = [
            "Distributed Systems",
            "Event-Driven Architecture",
            "API Design",
            "Database Optimization",
            "Performance Tuning",
            "Cloud Architecture",
            "Observability",
            "Automated Testing",
            "Code Reviews",
            "Cross-Functional Collaboration",
            "Security Best Practices",
            "Scalability",
        ]
        found = []
        low = jd_text.lower()
        for phrase in curated_phrases:
            if phrase.lower() in low:
                found.append(phrase)
        return found

    def _find_context_sentence(self, term: str, sentences: List[str]) -> str:
        low_t = term.lower()
        for s in sentences:
            if low_t in s.lower():
                return s[:220]
        return ""

    def _find_resume_evidence(
        self,
        kw: str,
        resume_text: str,
        resume_lines: List[str],
        resume_skills_lower: Dict[str, str],
    ) -> str | None:
        low_kw = kw.lower()
        patterns = SKILL_ALIASES.get(kw, [re.escape(low_kw)])
        for ln in resume_lines:
            low_ln = ln.lower()
            if any(re.search(r"(?<![a-z0-9])" + p + r"(?![a-z0-9])", low_ln) for p in patterns):
                return ln[:180]
        if low_kw in resume_skills_lower:
            return f"Listed in extracted resume skills ({resume_skills_lower[low_kw]})."
        if low_kw in resume_text.lower():
            return f"Mentioned in resume document ({kw})."
        return None

    def _build_why_it_matters(
        self, kw: str, req_level: str, jd_ctx: str, job_title: str
    ) -> str:
        prefix = (
            f"Core {job_title} requirement"
            if req_level == "Mandatory"
            else f"Differentiating bonus skill for {job_title}"
        )
        snippet = jd_ctx.strip().lstrip("•-* ")
        if snippet:
            return f"{prefix}. JD context: \"{snippet}\""
        return f"{prefix} evaluated during ATS keyword screening."

    def _suggest_section(self, kw: str) -> str:
        if kw in SKILL_ALIASES:
            return "Technical Skills & Relevant Experience / Project Bullets"
        return "Experience Bullet Points or Professional Summary"

    def _suggest_project_or_experience_anchor(
        self,
        kw: str,
        projects: List[Any],
        experiences: List[Any],
    ) -> str:
        proj_names = [
            str(p.get("name", "")).strip()
            for p in projects
            if isinstance(p, dict) and p.get("name")
        ]
        exp_roles = [
            f"{e.get('role', 'Role')} at {e.get('company', 'Company')}"
            for e in experiences
            if isinstance(e, dict) and e.get("role")
        ]

        if proj_names and exp_roles:
            return (
                f"If you genuinely used {kw} during '{exp_roles[0]}' or in project '{proj_names[0]}', "
                f"document the concrete outcome there; otherwise do not claim it—build an extension to '{proj_names[0]}' to gain real experience."
            )
        if exp_roles:
            return (
                f"Include under '{exp_roles[0]}' only if you used {kw} in practice; never add unverified skills."
            )
        if proj_names:
            return (
                f"Highlight inside project '{proj_names[0]}' if actually used, or build a small hands-on module with {kw}."
            )
        return (
            f"Add {kw} only if backed by real project or work deliverables; otherwise prioritize a hands-on portfolio project."
        )

    def _compute_legitimate_recommendations(
        self,
        resume_skills: Set[str],
        existing_kw_lower: Set[str],
        jd_keywords_lower: Set[str],
        resume_text: str,
    ) -> List[Dict[str, str]]:
        recommendations: List[Dict[str, str]] = []

        for target_kw, (supporting_set, explanation) in LEGITIMATE_ADJACENT_KEYWORDS.items():
            low_target = target_kw.lower()
            if low_target in existing_kw_lower:
                continue
            overlap = sorted(resume_skills.intersection(supporting_set))
            if not overlap:
                continue
            # Prioritize terms requested by the JD, then high-value ATS standard terms
            in_jd = low_target in jd_keywords_lower or low_target in resume_text.lower()
            reason = (
                f"Requested by this JD and legitimately backed by your experience with {', '.join(overlap)}."
                if in_jd
                else f"Standard ATS terminology aligned with your verified stack ({', '.join(overlap)})."
            )
            recommendations.append(
                {
                    "keyword": target_kw,
                    "reason": reason,
                    "supporting_evidence": f"Verified resume skills: {', '.join(overlap)}. {explanation}",
                }
            )

        # Put JD-requested legitimate additions first
        recommendations.sort(key=lambda item: (0 if "Requested by this JD" in item["reason"] else 1))
        return recommendations[:8]
