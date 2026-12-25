from datetime import datetime
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


# ---- Structured LLM Output Schemas ----

class EducationItem(BaseModel):
    institution: str = Field(description="University, college, or school name")
    degree: str = Field(description="Degree, certification, or program")
    period: Optional[str] = Field(default=None, description="Graduation year or date range")
    details: Optional[str] = Field(default=None, description="GPA, honors, or relevant coursework if mentioned")


class ExperienceItem(BaseModel):
    role: str = Field(description="Job title or role")
    company: str = Field(description="Employer or organization name")
    period: Optional[str] = Field(default=None, description="Employment dates or duration")
    highlights: List[str] = Field(default_factory=list, description="Key accomplishments or responsibilities")


class ProjectItem(BaseModel):
    name: str = Field(description="Project title")
    technologies: List[str] = Field(default_factory=list, description="Tech stack or tools used")
    description: str = Field(description="Concise summary of what was built and its impact")


class SkillCategory(BaseModel):
    category: str = Field(description="Skill group such as Languages, Frameworks, Cloud/DevOps, Data, or Soft Skills")
    items: List[str] = Field(default_factory=list, description="Individual skills found in the resume")


class LLMResumeAnalysisOutput(BaseModel):
    candidate_name: Optional[str] = Field(default=None, description="Full name of the candidate if present")
    headline: Optional[str] = Field(default=None, description="Inferred professional title or headline")
    overall_score: int = Field(ge=0, le=100, description="Holistic resume quality score from 0 to 100")
    summary: str = Field(description="2-3 sentence executive assessment of the resume")
    skills: List[SkillCategory] = Field(default_factory=list, description="Categorized skills extracted from resume")
    education: List[EducationItem] = Field(default_factory=list, description="Education history")
    experience: List[ExperienceItem] = Field(default_factory=list, description="Work experience entries")
    projects: List[ProjectItem] = Field(default_factory=list, description="Notable projects")
    strengths: List[str] = Field(default_factory=list, description="3-6 specific strengths of the resume")
    weaknesses: List[str] = Field(default_factory=list, description="3-6 concrete weaknesses or gaps")
    recommendations: List[str] = Field(default_factory=list, description="4-7 actionable improvement recommendations")


class LLMATSAnalysisOutput(BaseModel):
    detected_job_title: str = Field(description="Job title detected from the job description")
    ats_score: int = Field(ge=0, le=100, description="Overall ATS compatibility score from 0 to 100")
    keyword_coverage_pct: float = Field(ge=0, le=100, description="Percentage of critical JD keywords present in resume")
    summary: str = Field(description="Clear assessment of how an ATS and recruiter will screen this resume against the JD")
    matched_keywords: List[str] = Field(default_factory=list, description="Exact or close JD keywords present in the resume")
    missing_keywords: List[str] = Field(default_factory=list, description="Important JD keywords absent from the resume")
    missing_skills: List[str] = Field(default_factory=list, description="Technical or domain skills required by JD but missing")
    formatting_findings: List[str] = Field(default_factory=list, description="ATS parseability and structural observations")
    recommendations: List[str] = Field(default_factory=list, description="Specific actions to boost ATS match truthfully")


class LLMResumeImprovementOutput(BaseModel):
    improved_content: str = Field(description="Polished, high-impact rewrite strictly preserving factual accuracy")
    alternative_version: str = Field(description="A second stylistic variation (e.g. concise/ATS-dense)")
    key_changes: List[str] = Field(default_factory=list, description="What was improved and why")
    impact_notes: str = Field(
        description="Notes on factual accuracy preserved and where the user can plug in real metrics if placeholders like [X%] were used"
    )


class SkillGapDetail(BaseModel):
    skill: str = Field(description="Skill or competency name")
    importance: Literal["Critical", "Important", "Nice-to-Have"] = Field(description="Importance for the target role")
    status: Literal["Matched", "Partial", "Missing"] = Field(description="Candidate's coverage level")
    guidance: str = Field(description="Evidence found or concrete step to bridge the gap")


class LLMJobMatchOutput(BaseModel):
    detected_role_title: str = Field(description="Role title extracted from the job description")
    compatibility_score: int = Field(ge=0, le=100, description="Overall role compatibility score 0-100")
    technical_fit_score: int = Field(ge=0, le=100, description="Technical skills alignment score 0-100")
    experience_fit_score: int = Field(ge=0, le=100, description="Experience seniority and domain alignment score 0-100")
    education_fit_score: int = Field(ge=0, le=100, description="Education and qualification alignment score 0-100")
    verdict: str = Field(description="Short match verdict e.g. Strong Match, Moderate Fit, Stretch Role")
    summary: str = Field(description="Detailed explanation of fit, strengths, and primary gaps")
    matching_skills: List[str] = Field(default_factory=list, description="Skills in resume matching the JD")
    missing_skills: List[str] = Field(default_factory=list, description="Skills required by JD missing from resume")
    skill_gap_details: List[SkillGapDetail] = Field(default_factory=list, description="Granular skill-by-skill breakdown")
    recommendations: List[str] = Field(default_factory=list, description="Tailored resume and positioning recommendations")


class GeneratedInterviewQuestion(BaseModel):
    category: Literal["Technical", "HR / Behavioral"] = Field(description="Question category")
    difficulty: Literal["Foundational", "Intermediate", "Advanced"] = Field(description="Question difficulty")
    question_text: str = Field(description="The interview question tailored to the resume and job description")
    rationale: str = Field(description="Why an interviewer would ask this candidate this question")
    suggested_answer: str = Field(
        description="Strong model answer (using STAR for behavioral or clear architecture/tradeoffs for technical) grounded in the candidate's background"
    )


class LLMInterviewGenerationOutput(BaseModel):
    questions: List[GeneratedInterviewQuestion] = Field(description="Generated interview questions")


class LLMAnswerEvaluationOutput(BaseModel):
    score: int = Field(ge=0, le=100, description="Answer quality score from 0 to 100")
    feedback: str = Field(description="Constructive, specific evaluation of the candidate's response")
    strengths: List[str] = Field(default_factory=list, description="What the candidate did well in their answer")
    improvements: List[str] = Field(default_factory=list, description="What was missing or could be articulated better")
    refined_suggested_answer: Optional[str] = Field(
        default=None,
        description="An upgraded version of the candidate's answer incorporating best practices",
    )


# ---- API Request & Response Schemas ----

class ConfigStatusResponse(BaseModel):
    status: str
    ai_configured: bool
    model: str
    base_url: str
    database_type: str
    max_upload_size_mb: int
    message: str


class ResumeCategoryScore(BaseModel):
    key: str
    label: str
    score: int
    weight_pct: int
    rationale: str


class ResumeRenameRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=250)


class ResumeSummaryResponse(BaseModel):
    id: int
    filename: str
    display_name: str
    file_type: str
    file_size_bytes: int
    word_count: int
    is_active: bool = False
    has_raw_file: bool = False
    analysis_status: Literal["analyzed", "not_analyzed"] = "not_analyzed"
    extracted_text_preview: str
    latest_score: Optional[int] = None
    latest_analysis_id: Optional[int] = None
    candidate_name: Optional[str] = None
    headline: Optional[str] = None
    created_at: datetime


class ResumeDetailResponse(ResumeSummaryResponse):
    extracted_text: str


class ResumeAnalysisResponse(BaseModel):
    id: int
    resume_id: int
    resume_filename: str
    candidate_name: Optional[str]
    headline: Optional[str]
    overall_score: int
    category_scores: List[ResumeCategoryScore] = Field(default_factory=list)
    summary: str
    skills: List[SkillCategory]
    education: List[EducationItem]
    experience: List[ExperienceItem]
    projects: List[ProjectItem]
    strengths: List[str]
    weaknesses: List[str]
    recommendations: List[str]
    model_used: str
    created_at: datetime


class ATSAnalysisResponse(BaseModel):
    id: int
    resume_id: int
    resume_filename: str
    job_title: str
    job_description_preview: str
    ats_score: int
    keyword_coverage_pct: float
    matched_keywords: List[str]
    missing_keywords: List[str]
    missing_skills: List[str]
    formatting_findings: List[str]
    recommendations: List[str]
    summary: str
    model_used: str
    created_at: datetime


class ImproveContentRequest(BaseModel):
    section_type: Literal["summary", "experience", "project"]
    content: str = Field(min_length=15, max_length=12000)
    target_role: Optional[str] = Field(default=None, max_length=255)
    job_context: Optional[str] = Field(default=None, max_length=8000)


class ResumeImprovementResponse(BaseModel):
    id: int
    section_type: str
    target_role: Optional[str]
    original_content: str
    improved_content: str
    alternative_version: Optional[str]
    key_changes: List[str]
    impact_notes: str
    model_used: str
    created_at: datetime


class JobMatchResponse(BaseModel):
    id: int
    resume_id: int
    resume_filename: str
    role_title: str
    company_name: Optional[str]
    compatibility_score: int
    technical_fit_score: int
    experience_fit_score: int
    education_fit_score: int
    verdict: str
    summary: str
    matching_skills: List[str]
    missing_skills: List[str]
    skill_gap_details: List[SkillGapDetail]
    recommendations: List[str]
    model_used: str
    created_at: datetime


class InterviewQuestionResponse(BaseModel):
    id: int
    question_order: int
    category: str
    difficulty: str
    question_text: str
    rationale: str
    suggested_answer: str
    user_answer: Optional[str] = None
    evaluation_score: Optional[int] = None
    evaluation_feedback: Optional[str] = None
    strengths: List[str] = Field(default_factory=list)
    improvements: List[str] = Field(default_factory=list)
    answered_at: Optional[datetime] = None


class InterviewSessionResponse(BaseModel):
    id: int
    resume_id: Optional[int]
    target_role: str
    company_name: Optional[str]
    category_focus: str
    total_questions: int
    answered_count: int
    average_score: Optional[float] = None
    model_used: str
    created_at: datetime
    questions: List[InterviewQuestionResponse] = Field(default_factory=list)


class SubmitAnswerRequest(BaseModel):
    user_answer: str = Field(min_length=10, max_length=10000)


SmartTrackerStatus = Literal[
    "Discovered",
    "Shortlisted",
    "Ready to Apply",
    "Applied",
    "Assessment",
    "Interview",
    "Rejected",
    "Offer Received",
    # Legacy aliases supported cleanly
    "Saved",
    "Interviewing",
    "Offer",
]


class JobApplicationCreateRequest(BaseModel):
    company_name: str = Field(min_length=1, max_length=255)
    role_title: str = Field(min_length=1, max_length=255)
    status: SmartTrackerStatus = "Shortlisted"
    platform: Optional[str] = Field(default="Manual", max_length=80)
    location: Optional[str] = Field(default=None, max_length=255)
    job_url: Optional[str] = Field(default=None, max_length=700)
    salary_range: Optional[str] = Field(default=None, max_length=120)
    applied_date: Optional[str] = Field(default=None, max_length=40)
    follow_up_date: Optional[str] = Field(default=None, max_length=40)
    interview_status: Optional[str] = Field(default="Not Scheduled", max_length=80)
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    resume_id: Optional[int] = None
    tailored_resume_id: Optional[int] = None
    resume_version_used: Optional[str] = Field(default=None, max_length=255)
    discovered_job_id: Optional[int] = None
    submission_mode: Optional[str] = Field(default=None, max_length=50)
    confirmation_id: Optional[str] = Field(default=None, max_length=180)
    notes: Optional[str] = Field(default=None, max_length=5000)


class JobApplicationUpdateRequest(BaseModel):
    company_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    role_title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    status: Optional[SmartTrackerStatus] = None
    platform: Optional[str] = Field(default=None, max_length=80)
    location: Optional[str] = Field(default=None, max_length=255)
    job_url: Optional[str] = Field(default=None, max_length=700)
    salary_range: Optional[str] = Field(default=None, max_length=120)
    applied_date: Optional[str] = Field(default=None, max_length=40)
    follow_up_date: Optional[str] = Field(default=None, max_length=40)
    interview_status: Optional[str] = Field(default=None, max_length=80)
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    resume_id: Optional[int] = None
    tailored_resume_id: Optional[int] = None
    resume_version_used: Optional[str] = Field(default=None, max_length=255)
    discovered_job_id: Optional[int] = None
    submission_mode: Optional[str] = Field(default=None, max_length=50)
    confirmation_id: Optional[str] = Field(default=None, max_length=180)
    notes: Optional[str] = Field(default=None, max_length=5000)


class JobApplicationResponse(BaseModel):
    id: int
    company_name: str
    role_title: str
    status: str
    platform: Optional[str] = "Manual"
    location: Optional[str]
    job_url: Optional[str]
    salary_range: Optional[str]
    applied_date: Optional[str]
    follow_up_date: Optional[str] = None
    interview_status: Optional[str] = "Not Scheduled"
    match_score: Optional[int]
    resume_id: Optional[int]
    tailored_resume_id: Optional[int] = None
    resume_version_used: Optional[str] = None
    discovered_job_id: Optional[int] = None
    submission_mode: Optional[str] = None
    confirmation_id: Optional[str] = None
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime


class ActivityItem(BaseModel):
    id: str
    module: Literal["resume", "ats", "improver", "job_match", "interview", "application"]
    title: str
    subtitle: str
    score: Optional[int] = None
    created_at: datetime


class InterviewProgressStats(BaseModel):
    total_sessions: int
    total_questions: int
    answered_questions: int
    completion_rate_pct: float
    avg_evaluation_score: Optional[float]


class DashboardOverviewResponse(BaseModel):
    total_resumes: int
    total_analyses: int
    avg_resume_score: Optional[float]
    total_ats_checks: int
    avg_ats_score: Optional[float]
    total_improvements: int
    total_job_matches: int
    avg_match_score: Optional[float]
    interview_progress: InterviewProgressStats
    total_applications: int
    applications_by_status: Dict[str, int]
    recent_analyses: List[ResumeAnalysisResponse]
    recent_activities: List[ActivityItem]
