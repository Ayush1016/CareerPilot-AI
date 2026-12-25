from datetime import datetime
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field
from app.schemas.models import EducationItem, ExperienceItem, ProjectItem


# ---- Job Source & Platform Integration Status ----

class JobSourceStatusItem(BaseModel):
    id: str
    name: str
    category: Literal["Public Live Feed", "Authorized Partner API", "Public ATS Feed", "Manual Import"]
    connected: bool
    supports_auto_apply: bool
    required_credentials: List[str] = Field(default_factory=list)
    status_message: str


# ---- Verified & Editable Resume Profile ----

class EmploymentRecordItem(BaseModel):
    id: Optional[str] = None
    company: str = Field(min_length=1, max_length=255)
    designation: str = Field(min_length=1, max_length=255)
    employment_type: Literal[
        "Full-time",
        "Internship",
        "Trainee / Apprenticeship",
        "Freelance",
        "Part-time",
        "Contract",
    ] = "Full-time"
    start_date: Optional[str] = Field(default=None, description="YYYY-MM")
    end_date: Optional[str] = Field(default=None, description="YYYY-MM or null if current")
    start_label: Optional[str] = None
    end_label: Optional[str] = None
    is_current: bool = False
    duration_months: int = 0
    duration_label: str = "Experience not verified"
    dates_verified: bool = False
    highlights: List[str] = Field(default_factory=list)


class UpdateExperienceProfileRequest(BaseModel):
    records: List[EmploymentRecordItem]


class ResumeProfileResponse(BaseModel):
    resume_id: int
    resume_filename: str
    candidate_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    years_of_experience: float
    full_time_months: int = 0
    internship_months: int = 0
    total_verified_months: int = 0
    overlap_months_deducted: int = 0
    verification_status: str = "Not Verified"
    confidence_label: str = "Unverified"
    experience_display: str = "Experience not verified"
    user_edited_experience: bool = False
    employment_records: List[EmploymentRecordItem] = Field(default_factory=list)
    calculation_details: List[str] = Field(default_factory=list)
    seniority_level: str
    education_level: str
    technical_skills: List[str] = Field(default_factory=list)
    inferred_titles: List[str] = Field(default_factory=list)
    education: List[Dict[str, Optional[str]]] = Field(default_factory=list)
    experience: List[Dict[str, object]] = Field(default_factory=list)
    projects: List[Dict[str, object]] = Field(default_factory=list)
    updated_at: datetime


# ---- Transparent Weighted Scoring & Keyword Intelligence ----

class WeightBreakdownItem(BaseModel):
    dimension: str
    raw_score_pct: float
    weight: float
    weighted_points: float
    explanation: str


class RelevantProjectMatch(BaseModel):
    name: str
    matched_technologies: List[str] = Field(default_factory=list)
    relevance_note: str


class ExistingKeywordItem(BaseModel):
    keyword: str
    evidence: str


class MissingKeywordIntelItem(BaseModel):
    keyword: str
    requirement_level: Literal["Mandatory", "Preferred"]
    why_it_matters: str
    suggested_resume_section: str
    demonstrating_project_or_experience: str


class RecommendedKeywordItem(BaseModel):
    keyword: str
    reason: str
    supporting_evidence: str


class JobEvaluationResponse(BaseModel):
    id: int
    resume_id: int
    job_id: int
    overall_match_pct: float
    skills_match_pct: float
    experience_compatibility_pct: float
    education_compatibility_pct: float
    responsibilities_match_pct: float
    keyword_coverage_pct: float
    weight_breakdown: List[WeightBreakdownItem] = Field(default_factory=list)
    matching_skills: List[str] = Field(default_factory=list)
    missing_mandatory_skills: List[str] = Field(default_factory=list)
    missing_preferred_skills: List[str] = Field(default_factory=list)
    experience_comparison: str
    location_compatibility: str = "Compatible"
    salary_compatibility: str = "Not specified"
    score_reasons: List[str] = Field(default_factory=list)
    responsibilities_comparison: str
    relevant_projects: List[RelevantProjectMatch] = Field(default_factory=list)
    suitability_explanation: str
    recommended_improvements: List[str] = Field(default_factory=list)
    existing_keywords: List[ExistingKeywordItem] = Field(default_factory=list)
    missing_keywords_intel: List[MissingKeywordIntelItem] = Field(default_factory=list)
    recommended_keywords: List[RecommendedKeywordItem] = Field(default_factory=list)
    scoring_method: str
    evaluated_at: datetime


# ---- Discovered Job ----

class SourceAttributionItem(BaseModel):
    platform: str
    source_url: str = ""
    external_id: Optional[str] = None
    first_seen_at: datetime
    last_seen_at: datetime


class DiscoveredJobResponse(BaseModel):
    id: int
    job_url: str
    canonical_url: str
    platform: str
    external_id: Optional[str] = None
    title: str
    company_name: str
    location: str
    country: str = "Global"
    region_scope: str = "global"
    work_mode: str
    employment_type: str
    experience_min_years: Optional[float] = None
    experience_max_years: Optional[float] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    salary_text: Optional[str] = None
    salary_display_primary: str = "Salary not disclosed"
    salary_display_secondary: Optional[str] = None
    inr_equivalent_lpa: Optional[str] = None
    fx_date: Optional[str] = None
    fx_provider: Optional[str] = None
    description_preview: str
    description: str
    job_category: str = "Software Engineering"
    job_status: str = "active"
    scam_risk_level: str = "low"
    scam_risk_flags: List[str] = Field(default_factory=list)
    posted_at: Optional[datetime] = None
    discovered_at: datetime
    first_seen_at: Optional[datetime] = None
    last_updated_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    last_verified_at: Optional[datetime] = None
    source_attributions: List[SourceAttributionItem] = Field(default_factory=list)
    is_saved: bool = False
    evaluation: Optional[JobEvaluationResponse] = None
    tracker_status: Optional[str] = None


class DiscoverJobsRequest(BaseModel):
    resume_id: int
    search_mode: Literal["india", "global"] = "india"
    country: Optional[str] = "India"
    city: Optional[str] = "All India"
    custom_roles: List[str] = Field(default_factory=list)
    location_hint: Optional[str] = None
    sources: List[str] = Field(default_factory=list)
    max_per_source: int = Field(default=15, ge=3, le=40)


class DiscoverJobsSummaryResponse(BaseModel):
    resume_id: int
    searched_titles: List[str]
    sources_queried: List[str]
    source_warnings: List[str] = Field(default_factory=list)
    total_fetched: int
    newly_stored: int
    duplicates_skipped: int
    jobs: List[DiscoveredJobResponse]


class ManualJobAddRequest(BaseModel):
    job_url: str = Field(min_length=5, max_length=700)
    title: str = Field(min_length=2, max_length=255)
    company_name: str = Field(min_length=1, max_length=255)
    platform: str = Field(default="Manual", max_length=80)
    location: str = Field(default="Unspecified", max_length=255)
    work_mode: Literal["Remote", "Hybrid", "On-site"] = "On-site"
    employment_type: str = Field(default="Full-time", max_length=60)
    experience_min_years: Optional[float] = Field(default=None, ge=0, le=40)
    experience_max_years: Optional[float] = Field(default=None, ge=0, le=40)
    salary_text: Optional[str] = Field(default=None, max_length=160)
    posted_at: Optional[datetime] = None
    description: str = Field(min_length=30, max_length=35000)
    resume_id: Optional[int] = None


# ---- AI Resume Tailoring & Export ----

class LLMTailoredResumeOutput(BaseModel):
    target_headline: str = Field(description="Role-aligned professional headline truthful to candidate background")
    tailored_summary: str = Field(description="3-4 sentence tailored professional summary")
    highlighted_skills: List[str] = Field(description="Relevant skills genuinely possessed by the candidate, prioritized for this JD")
    tailored_experience: List[ExperienceItem] = Field(description="Truthfully rewritten work experience bullets highlighting JD alignment")
    tailored_projects: List[ProjectItem] = Field(description="Truthfully rewritten project descriptions aligned to JD requirements")
    education: List[EducationItem] = Field(description="Candidate's factual education entries")
    cover_letter: str = Field(description="Tailored, professional 3-paragraph cover letter for this company and role")
    keywords_added: List[str] = Field(description="Legitimate keywords surfaced or clarified in the tailored version")
    change_log: List[str] = Field(description="Summary of factual optimizations made vs original resume")


class GenerateTailoredResumeRequest(BaseModel):
    resume_id: int
    job_id: int


class TailoredResumeResponse(BaseModel):
    id: int
    original_resume_id: int
    original_resume_filename: str
    original_resume_text: str
    job_id: int
    job_title: str
    company_name: str
    version_label: str
    candidate_name: str
    contact_line: str
    target_headline: str
    tailored_summary: str
    highlighted_skills: List[str]
    tailored_experience: List[ExperienceItem]
    tailored_projects: List[ProjectItem]
    education: List[EducationItem]
    cover_letter: str
    keyword_coverage_before: float
    keyword_coverage_after: float
    keywords_added: List[str]
    change_log: List[str]
    model_used: str
    created_at: datetime


# ---- Application Automation (Mode A & Mode B) ----

class ScreeningQuestionAnswer(BaseModel):
    question: str
    answer: str


class LLMApplicationAnswersOutput(BaseModel):
    cover_letter: str = Field(description="Polished, concise cover letter tailored to the role and company")
    screening_answers: List[ScreeningQuestionAnswer] = Field(
        description="4-5 high-impact answers to standard employer application questions grounded in the resume"
    )


class PrepareApplicationRequest(BaseModel):
    job_id: int
    resume_id: int
    tailored_resume_id: Optional[int] = None
    mode: Literal["assisted", "authorized_auto"] = "assisted"
    use_ai_answers: bool = True


class AuthorizeAutoSubmitRequest(BaseModel):
    user_authorized: bool = Field(description="Explicit user authorization required before automatic submission")
    applicant_email: Optional[str] = None
    applicant_name: Optional[str] = None


class ApplicationPackageResponse(BaseModel):
    id: int
    job_id: int
    job_title: str
    company_name: str
    job_url: str
    platform: str
    resume_id: int
    tailored_resume_id: Optional[int] = None
    resume_version_label: str
    mode: str
    cover_letter: str
    screening_answers: List[ScreeningQuestionAnswer]
    autofill_fields: Dict[str, str]
    authorized_api_eligible: bool
    eligibility_reason: str
    user_authorized: bool
    authorized_at: Optional[datetime] = None
    submission_status: str
    confirmation_id: Optional[str] = None
    created_at: datetime


# ---- Job Hunter Dashboard & Smart Tracker Analytics ----

class JobHunterDashboardResponse(BaseModel):
    active_resume_id: Optional[int] = None
    resume_profile: Optional[ResumeProfileResponse] = None
    total_discovered: int
    posted_last_24h_count: int
    high_match_80_plus_count: int
    needs_improvement_count: int
    saved_jobs_count: int
    applied_jobs_count: int
    latest_discovered_jobs: List[DiscoveredJobResponse]
    highest_matching_jobs: List[DiscoveredJobResponse]
    posted_last_24h_jobs: List[DiscoveredJobResponse]
    high_compatibility_jobs: List[DiscoveredJobResponse]
    needs_improvement_jobs: List[DiscoveredJobResponse]
    saved_jobs: List[DiscoveredJobResponse]
    applied_jobs_progress: Dict[str, int]
    sources_status: List[JobSourceStatusItem]


class SmartTrackerAnalyticsResponse(BaseModel):
    total_tracked: int
    by_status: Dict[str, int]
    by_platform: Dict[str, int]
    by_interview_status: Dict[str, int]
    avg_match_score: Optional[float] = None
    applied_or_beyond_count: int
    interview_or_offer_count: int
    offers_count: int
    upcoming_follow_ups_count: int
