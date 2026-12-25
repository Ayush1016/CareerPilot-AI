from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    file_type: Mapped[str] = mapped_column(String(20), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_file_bytes: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    analyses: Mapped[List["ResumeAnalysis"]] = relationship(
        "ResumeAnalysis", back_populates="resume", cascade="all, delete-orphan"
    )
    ats_analyses: Mapped[List["ATSAnalysis"]] = relationship(
        "ATSAnalysis", back_populates="resume", cascade="all, delete-orphan"
    )
    job_matches: Mapped[List["JobMatch"]] = relationship(
        "JobMatch", back_populates="resume", cascade="all, delete-orphan"
    )
    profile: Mapped[Optional["ResumeProfile"]] = relationship(
        "ResumeProfile", back_populates="resume", uselist=False, cascade="all, delete-orphan"
    )
    job_evaluations: Mapped[List["DiscoveredJobEvaluation"]] = relationship(
        "DiscoveredJobEvaluation", back_populates="resume", cascade="all, delete-orphan"
    )
    tailored_versions: Mapped[List["TailoredResume"]] = relationship(
        "TailoredResume", back_populates="original_resume", cascade="all, delete-orphan"
    )


class ResumeProfile(Base):
    __tablename__ = "resume_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resume_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    candidate_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    years_of_experience: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    full_time_months: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    internship_months: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_verified_months: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overlap_months_deducted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verification_status: Mapped[str] = mapped_column(String(80), nullable=False, default="Not Verified")
    confidence_label: Mapped[str] = mapped_column(String(160), nullable=False, default="Unverified")
    experience_display: Mapped[str] = mapped_column(String(200), nullable=False, default="Experience not verified")
    employment_records_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    calculation_details_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    user_edited_experience: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    seniority_level: Mapped[str] = mapped_column(String(60), nullable=False, default="Entry-Level")
    education_level: Mapped[str] = mapped_column(String(80), nullable=False, default="Unspecified")
    technical_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    education_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    experience_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    projects_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    inferred_titles_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    resume: Mapped["Resume"] = relationship("Resume", back_populates="profile")


class ResumeAnalysis(Base):
    __tablename__ = "resume_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resume_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    headline: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    overall_score: Mapped[int] = mapped_column(Integer, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    education_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    experience_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    projects_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    strengths_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    weaknesses_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    recommendations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    category_scores_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    model_used: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    resume: Mapped["Resume"] = relationship("Resume", back_populates="analyses")


class ATSAnalysis(Base):
    __tablename__ = "ats_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resume_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_title: Mapped[str] = mapped_column(String(255), nullable=False, default="Target Role")
    job_description: Mapped[str] = mapped_column(Text, nullable=False)
    ats_score: Mapped[int] = mapped_column(Integer, nullable=False)
    keyword_coverage_pct: Mapped[float] = mapped_column(Float, nullable=False)
    matched_keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    missing_keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    missing_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    formatting_findings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    recommendations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    model_used: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    resume: Mapped["Resume"] = relationship("Resume", back_populates="ats_analyses")


class ResumeImprovement(Base):
    __tablename__ = "resume_improvements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    section_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_role: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    original_content: Mapped[str] = mapped_column(Text, nullable=False)
    improved_content: Mapped[str] = mapped_column(Text, nullable=False)
    alternative_version: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    key_changes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    impact_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    model_used: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class JobMatch(Base):
    __tablename__ = "job_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resume_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_title: Mapped[str] = mapped_column(String(255), nullable=False)
    company_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    job_description: Mapped[str] = mapped_column(Text, nullable=False)
    compatibility_score: Mapped[int] = mapped_column(Integer, nullable=False)
    technical_fit_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    experience_fit_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    education_fit_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verdict: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    matching_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    missing_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    skill_gap_details_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    recommendations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    model_used: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    resume: Mapped["Resume"] = relationship("Resume", back_populates="job_matches")


class InterviewSession(Base):
    __tablename__ = "interview_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resume_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    target_role: Mapped[str] = mapped_column(String(255), nullable=False)
    company_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    job_description: Mapped[str] = mapped_column(Text, nullable=False)
    category_focus: Mapped[str] = mapped_column(String(50), nullable=False, default="mixed")
    model_used: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    questions: Mapped[List["InterviewQuestion"]] = relationship(
        "InterviewQuestion",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="InterviewQuestion.question_order",
    )


class InterviewQuestion(Base):
    __tablename__ = "interview_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("interview_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(30), nullable=False, default="Intermediate")
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suggested_answer: Mapped[str] = mapped_column(Text, nullable=False)
    user_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evaluation_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    evaluation_feedback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    strengths_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    improvements_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    answered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    session: Mapped["InterviewSession"] = relationship("InterviewSession", back_populates="questions")


# ---- Autonomous AI Job Hunter Models ----

class DiscoveredJob(Base):
    __tablename__ = "discovered_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dedup_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    canonical_url: Mapped[str] = mapped_column(String(700), nullable=False, index=True)
    job_url: Mapped[str] = mapped_column(String(700), nullable=False)
    platform: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    external_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)

    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(255), nullable=False, default="Unspecified")
    country: Mapped[str] = mapped_column(String(80), nullable=False, default="Global")
    region_scope: Mapped[str] = mapped_column(String(40), nullable=False, default="global", index=True)
    work_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="On-site")
    employment_type: Mapped[str] = mapped_column(String(60), nullable=False, default="Full-time")

    experience_min_years: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    experience_max_years: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    salary_text: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)

    description: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    job_category: Mapped[str] = mapped_column(String(80), nullable=False, default="Software Engineering")
    job_status: Mapped[str] = mapped_column(String(30), nullable=False, default="active", index=True)
    scam_risk_level: Mapped[str] = mapped_column(String(20), nullable=False, default="low")
    scam_risk_flags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    posted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    last_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_saved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    evaluations: Mapped[List["DiscoveredJobEvaluation"]] = relationship(
        "DiscoveredJobEvaluation", back_populates="job", cascade="all, delete-orphan"
    )
    tailored_resumes: Mapped[List["TailoredResume"]] = relationship(
        "TailoredResume", back_populates="job", cascade="all, delete-orphan"
    )
    application_packages: Mapped[List["ApplicationPreparationPackage"]] = relationship(
        "ApplicationPreparationPackage", back_populates="job", cascade="all, delete-orphan"
    )
    source_attributions: Mapped[List["JobSourceAttribution"]] = relationship(
        "JobSourceAttribution", back_populates="job", cascade="all, delete-orphan"
    )


class JobSourceAttribution(Base):
    __tablename__ = "job_source_attributions"
    __table_args__ = (UniqueConstraint("job_id", "platform", name="uq_job_source_platform"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("discovered_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(String(700), nullable=False, default="")
    external_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    job: Mapped["DiscoveredJob"] = relationship("DiscoveredJob", back_populates="source_attributions")


class CompanyBoard(Base):
    __tablename__ = "company_boards"
    __table_args__ = (UniqueConstraint("provider", "board_slug", name="uq_board_provider_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    board_slug: Mapped[str] = mapped_column(String(120), nullable=False)
    company_name: Mapped[str] = mapped_column(String(180), nullable=False)
    enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class SchedulerState(Base):
    __tablename__ = "scheduler_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    interval_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_running: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active_run_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class DiscoveredJobEvaluation(Base):
    __tablename__ = "discovered_job_evaluations"
    __table_args__ = (UniqueConstraint("resume_id", "job_id", name="uq_eval_resume_job"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resume_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("discovered_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )

    overall_match_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    skills_match_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    experience_compatibility_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    education_compatibility_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    responsibilities_match_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    keyword_coverage_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    weight_breakdown_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    matching_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    missing_mandatory_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    missing_preferred_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    experience_comparison: Mapped[str] = mapped_column(Text, nullable=False, default="")
    location_compatibility: Mapped[str] = mapped_column(String(200), nullable=False, default="Compatible")
    salary_compatibility: Mapped[str] = mapped_column(String(200), nullable=False, default="Not specified")
    score_reasons_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    responsibilities_comparison: Mapped[str] = mapped_column(Text, nullable=False, default="")
    relevant_projects_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    suitability_explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recommended_improvements_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    # 3-Category Missing Keyword Intelligence
    existing_keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    missing_keywords_intel_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    recommended_keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    scoring_method: Mapped[str] = mapped_column(String(80), nullable=False, default="Weighted Engine")
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    resume: Mapped["Resume"] = relationship("Resume", back_populates="job_evaluations")
    job: Mapped["DiscoveredJob"] = relationship("DiscoveredJob", back_populates="evaluations")


class TailoredResume(Base):
    __tablename__ = "tailored_resumes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    original_resume_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("discovered_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_label: Mapped[str] = mapped_column(String(255), nullable=False)
    candidate_name: Mapped[str] = mapped_column(String(255), nullable=False, default="Candidate")
    contact_line: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    target_headline: Mapped[str] = mapped_column(String(255), nullable=False, default="")

    tailored_summary: Mapped[str] = mapped_column(Text, nullable=False)
    highlighted_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    tailored_experience_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    tailored_projects_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    education_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    cover_letter: Mapped[str] = mapped_column(Text, nullable=False, default="")

    keyword_coverage_before: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    keyword_coverage_after: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    keywords_added_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    change_log_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    model_used: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    original_resume: Mapped["Resume"] = relationship("Resume", back_populates="tailored_versions")
    job: Mapped["DiscoveredJob"] = relationship("DiscoveredJob", back_populates="tailored_resumes")


class ApplicationPreparationPackage(Base):
    __tablename__ = "application_packages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("discovered_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resume_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tailored_resume_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("tailored_resumes.id", ondelete="SET NULL"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String(40), nullable=False, default="assisted")
    cover_letter: Mapped[str] = mapped_column(Text, nullable=False, default="")
    screening_answers_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    autofill_fields_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    authorized_api_eligible: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eligibility_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    user_authorized: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    authorized_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    submission_status: Mapped[str] = mapped_column(String(50), nullable=False, default="Prepared")
    confirmation_id: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    confirmation_receipt_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    job: Mapped["DiscoveredJob"] = relationship("DiscoveredJob", back_populates="application_packages")


class JobApplication(Base):
    __tablename__ = "job_applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role_title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="Discovered")
    platform: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, default="Manual")
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    job_url: Mapped[Optional[str]] = mapped_column(String(700), nullable=True)
    salary_range: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    applied_date: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    follow_up_date: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    interview_status: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, default="Not Scheduled")
    match_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    resume_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    tailored_resume_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("tailored_resumes.id", ondelete="SET NULL"), nullable=True
    )
    resume_version_used: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    discovered_job_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("discovered_jobs.id", ondelete="SET NULL"), nullable=True
    )
    submission_mode: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    confirmation_id: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# ---- Phase 1, 2, 8 & 10: Source Health, Ingestion Runs, Notifications & Audit Logs ----

class SourceHealth(Base):
    __tablename__ = "source_health"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source_id: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    credential_status: Mapped[str] = mapped_column(String(50), nullable=False, default="configured")
    status_detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    refresh_interval_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    jobs_fetched_last_run: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_jobs_last_run: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_jobs_last_run: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_last_run: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expired_last_run: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rate_limit_status: Mapped[str] = mapped_column(String(40), nullable=False, default="ok")
    requests_used_today: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    requests_reset_date: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    total_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    trigger_type: Mapped[str] = mapped_column(String(40), nullable=False, default="manual")
    search_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="india")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sources_queried_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    total_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_jobs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_jobs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expired_marked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="completed")
    errors_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dedup_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    link_workspace: Mapped[str] = mapped_column(String(60), nullable=False, default="dashboard")
    is_read: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email_digest_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    digest_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    frequency: Mapped[str] = mapped_column(String(40), nullable=False, default="daily")
    min_match_alert_score: Mapped[int] = mapped_column(Integer, nullable=False, default=70)
    quiet_hours_start: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, default="22:00")
    quiet_hours_end: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, default="07:00")
    expiry_alerts_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    followup_reminders_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    interview_reminders_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
