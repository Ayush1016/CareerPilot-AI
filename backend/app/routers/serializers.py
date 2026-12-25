import json
from typing import Any, List
from app.db.models import (
    ATSAnalysis,
    InterviewQuestion,
    InterviewSession,
    JobApplication,
    JobMatch,
    Resume,
    ResumeAnalysis,
    ResumeImprovement,
)
from app.schemas.models import (
    ATSAnalysisResponse,
    InterviewQuestionResponse,
    InterviewSessionResponse,
    JobApplicationResponse,
    JobMatchResponse,
    ResumeAnalysisResponse,
    ResumeDetailResponse,
    ResumeImprovementResponse,
    ResumeSummaryResponse,
)


def _loads_list(raw: str | None) -> List[Any]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except Exception:
        return []


def serialize_resume_summary(resume: Resume) -> ResumeSummaryResponse:
    latest = None
    if resume.analyses:
        # Strictly filter to analyses belonging to this exact resume.id
        own_analyses = [a for a in resume.analyses if a.resume_id == resume.id]
        if own_analyses:
            latest = sorted(own_analyses, key=lambda a: a.created_at, reverse=True)[0]
    preview = resume.extracted_text[:260] + ("..." if len(resume.extracted_text) > 260 else "")
    disp_name = resume.display_name or resume.filename
    return ResumeSummaryResponse(
        id=resume.id,
        filename=resume.filename,
        display_name=disp_name,
        file_type=resume.file_type,
        file_size_bytes=resume.file_size_bytes,
        word_count=resume.word_count,
        is_active=bool(resume.is_active),
        has_raw_file=bool(resume.raw_file_bytes),
        analysis_status="analyzed" if latest is not None else "not_analyzed",
        extracted_text_preview=preview,
        latest_score=latest.overall_score if latest is not None else None,
        latest_analysis_id=latest.id if latest is not None else None,
        candidate_name=latest.candidate_name if latest else None,
        headline=latest.headline if latest else None,
        created_at=resume.created_at,
    )


def serialize_resume_detail(resume: Resume) -> ResumeDetailResponse:
    summary = serialize_resume_summary(resume)
    return ResumeDetailResponse(
        **summary.model_dump(),
        extracted_text=resume.extracted_text,
    )


def serialize_resume_analysis(analysis: ResumeAnalysis) -> ResumeAnalysisResponse:
    filename = (
        (analysis.resume.display_name or analysis.resume.filename)
        if analysis.resume
        else f"Resume #{analysis.resume_id}"
    )
    cat_scores = _loads_list(getattr(analysis, "category_scores_json", "[]"))
    if not cat_scores and analysis.resume and analysis.resume.extracted_text:
        from app.services.resume_scoring_service import resume_scoring_service
        cat_scores = resume_scoring_service.score_resume(analysis.resume.extracted_text)["category_scores"]

    return ResumeAnalysisResponse(
        id=analysis.id,
        resume_id=analysis.resume_id,
        resume_filename=filename,
        candidate_name=analysis.candidate_name,
        headline=analysis.headline,
        overall_score=analysis.overall_score,
        category_scores=cat_scores,
        summary=analysis.summary,
        skills=_loads_list(analysis.skills_json),
        education=_loads_list(analysis.education_json),
        experience=_loads_list(analysis.experience_json),
        projects=_loads_list(analysis.projects_json),
        strengths=_loads_list(analysis.strengths_json),
        weaknesses=_loads_list(analysis.weaknesses_json),
        recommendations=_loads_list(analysis.recommendations_json),
        model_used=analysis.model_used,
        created_at=analysis.created_at,
    )


def serialize_ats_analysis(ats: ATSAnalysis) -> ATSAnalysisResponse:
    filename = ats.resume.filename if ats.resume else f"Resume #{ats.resume_id}"
    preview = ats.job_description[:240] + ("..." if len(ats.job_description) > 240 else "")
    return ATSAnalysisResponse(
        id=ats.id,
        resume_id=ats.resume_id,
        resume_filename=filename,
        job_title=ats.job_title,
        job_description_preview=preview,
        ats_score=ats.ats_score,
        keyword_coverage_pct=round(ats.keyword_coverage_pct, 1),
        matched_keywords=_loads_list(ats.matched_keywords_json),
        missing_keywords=_loads_list(ats.missing_keywords_json),
        missing_skills=_loads_list(ats.missing_skills_json),
        formatting_findings=_loads_list(ats.formatting_findings_json),
        recommendations=_loads_list(ats.recommendations_json),
        summary=ats.summary,
        model_used=ats.model_used,
        created_at=ats.created_at,
    )


def serialize_improvement(imp: ResumeImprovement) -> ResumeImprovementResponse:
    return ResumeImprovementResponse(
        id=imp.id,
        section_type=imp.section_type,
        target_role=imp.target_role,
        original_content=imp.original_content,
        improved_content=imp.improved_content,
        alternative_version=imp.alternative_version,
        key_changes=_loads_list(imp.key_changes_json),
        impact_notes=imp.impact_notes,
        model_used=imp.model_used,
        created_at=imp.created_at,
    )


def serialize_job_match(jm: JobMatch) -> JobMatchResponse:
    filename = jm.resume.filename if jm.resume else f"Resume #{jm.resume_id}"
    return JobMatchResponse(
        id=jm.id,
        resume_id=jm.resume_id,
        resume_filename=filename,
        role_title=jm.role_title,
        company_name=jm.company_name,
        compatibility_score=jm.compatibility_score,
        technical_fit_score=jm.technical_fit_score,
        experience_fit_score=jm.experience_fit_score,
        education_fit_score=jm.education_fit_score,
        verdict=jm.verdict,
        summary=jm.summary,
        matching_skills=_loads_list(jm.matching_skills_json),
        missing_skills=_loads_list(jm.missing_skills_json),
        skill_gap_details=_loads_list(jm.skill_gap_details_json),
        recommendations=_loads_list(jm.recommendations_json),
        model_used=jm.model_used,
        created_at=jm.created_at,
    )


def serialize_interview_question(q: InterviewQuestion) -> InterviewQuestionResponse:
    return InterviewQuestionResponse(
        id=q.id,
        question_order=q.question_order,
        category=q.category,
        difficulty=q.difficulty,
        question_text=q.question_text,
        rationale=q.rationale,
        suggested_answer=q.suggested_answer,
        user_answer=q.user_answer,
        evaluation_score=q.evaluation_score,
        evaluation_feedback=q.evaluation_feedback,
        strengths=_loads_list(q.strengths_json),
        improvements=_loads_list(q.improvements_json),
        answered_at=q.answered_at,
    )


def serialize_interview_session(session: InterviewSession) -> InterviewSessionResponse:
    questions = [serialize_interview_question(q) for q in session.questions]
    scored = [q.evaluation_score for q in questions if q.evaluation_score is not None]
    answered = [q for q in questions if q.user_answer is not None]
    avg_score = round(sum(scored) / len(scored), 1) if scored else None
    return InterviewSessionResponse(
        id=session.id,
        resume_id=session.resume_id,
        target_role=session.target_role,
        company_name=session.company_name,
        category_focus=session.category_focus,
        total_questions=len(questions),
        answered_count=len(answered),
        average_score=avg_score,
        model_used=session.model_used,
        created_at=session.created_at,
        questions=questions,
    )


def serialize_application(app_entry: JobApplication) -> JobApplicationResponse:
    return JobApplicationResponse(
        id=app_entry.id,
        company_name=app_entry.company_name,
        role_title=app_entry.role_title,
        status=app_entry.status,
        platform=app_entry.platform or "Manual",
        location=app_entry.location,
        job_url=app_entry.job_url,
        salary_range=app_entry.salary_range,
        applied_date=app_entry.applied_date,
        follow_up_date=app_entry.follow_up_date,
        interview_status=app_entry.interview_status or "Not Scheduled",
        match_score=app_entry.match_score,
        resume_id=app_entry.resume_id,
        tailored_resume_id=app_entry.tailored_resume_id,
        resume_version_used=app_entry.resume_version_used,
        discovered_job_id=app_entry.discovered_job_id,
        submission_mode=app_entry.submission_mode,
        confirmation_id=app_entry.confirmation_id,
        notes=app_entry.notes,
        created_at=app_entry.created_at,
        updated_at=app_entry.updated_at,
    )
