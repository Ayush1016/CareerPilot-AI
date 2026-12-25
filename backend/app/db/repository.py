import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload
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


class CareerPilotRepository:
    """
    Clean data-access layer isolating database persistence from FastAPI endpoints.
    Uses standard SQLAlchemy 2.0 constructs compatible with both SQLite and PostgreSQL.
    """

    def __init__(self, db: Session):
        self.db = db

    # ---- Resumes ----
    def create_resume(
        self,
        filename: str,
        file_type: str,
        file_size_bytes: int,
        extracted_text: str,
        word_count: int,
        raw_file_bytes: Optional[bytes] = None,
    ) -> Resume:
        existing_any = self.db.scalar(select(func.count(Resume.id))) or 0
        resume = Resume(
            filename=filename,
            display_name=filename,
            file_type=file_type,
            file_size_bytes=file_size_bytes,
            extracted_text=extracted_text,
            word_count=word_count,
            is_active=1 if existing_any == 0 else 0,
            raw_file_bytes=raw_file_bytes,
        )
        self.db.add(resume)
        self.db.commit()
        self.db.refresh(resume)
        return resume

    def rename_resume(self, resume_id: int, new_name: str) -> Optional[Resume]:
        resume = self.get_resume(resume_id)
        if not resume:
            return None
        cleaned = new_name.strip()[:250]
        resume.display_name = cleaned
        resume.filename = cleaned
        self.db.commit()
        self.db.refresh(resume)
        return resume

    def set_active_resume(self, resume_id: int) -> Optional[Resume]:
        target = self.get_resume(resume_id)
        if not target:
            return None
        all_resumes = list(self.db.scalars(select(Resume)).all())
        for r in all_resumes:
            r.is_active = 1 if r.id == resume_id else 0
        self.db.commit()
        return self.get_resume(resume_id)

    def get_resume(self, resume_id: int) -> Optional[Resume]:
        stmt = (
            select(Resume)
            .options(joinedload(Resume.analyses))
            .where(Resume.id == resume_id)
        )
        return self.db.scalars(stmt).unique().first()

    def list_resumes(self, limit: int = 50) -> List[Resume]:
        stmt = (
            select(Resume)
            .options(joinedload(Resume.analyses))
            .order_by(desc(Resume.created_at))
            .limit(limit)
        )
        return list(self.db.scalars(stmt).unique().all())

    def delete_resume(self, resume_id: int) -> bool:
        resume = self.db.get(Resume, resume_id)
        if not resume:
            return False
        self.db.delete(resume)
        self.db.commit()
        return True

    # ---- Resume Analyses ----
    def create_resume_analysis(
        self,
        resume_id: int,
        data: Dict[str, Any],
        model_used: str,
    ) -> ResumeAnalysis:
        analysis = ResumeAnalysis(
            resume_id=resume_id,
            candidate_name=data.get("candidate_name"),
            headline=data.get("headline"),
            overall_score=int(data.get("overall_score", 0)),
            summary=data.get("summary", ""),
            skills_json=json.dumps(data.get("skills", [])),
            education_json=json.dumps(data.get("education", [])),
            experience_json=json.dumps(data.get("experience", [])),
            projects_json=json.dumps(data.get("projects", [])),
            strengths_json=json.dumps(data.get("strengths", [])),
            weaknesses_json=json.dumps(data.get("weaknesses", [])),
            recommendations_json=json.dumps(data.get("recommendations", [])),
            category_scores_json=json.dumps(data.get("category_scores", [])),
            model_used=model_used,
        )
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis

    def get_resume_analysis(self, analysis_id: int) -> Optional[ResumeAnalysis]:
        stmt = (
            select(ResumeAnalysis)
            .options(joinedload(ResumeAnalysis.resume))
            .where(ResumeAnalysis.id == analysis_id)
        )
        return self.db.scalars(stmt).first()

    def list_resume_analyses(self, limit: int = 30) -> List[ResumeAnalysis]:
        stmt = (
            select(ResumeAnalysis)
            .options(joinedload(ResumeAnalysis.resume))
            .order_by(desc(ResumeAnalysis.created_at))
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    # ---- ATS Analyses ----
    def create_ats_analysis(
        self,
        resume_id: int,
        job_title: str,
        job_description: str,
        data: Dict[str, Any],
        model_used: str,
    ) -> ATSAnalysis:
        ats = ATSAnalysis(
            resume_id=resume_id,
            job_title=job_title or data.get("detected_job_title") or "Target Role",
            job_description=job_description,
            ats_score=int(data.get("ats_score", 0)),
            keyword_coverage_pct=float(data.get("keyword_coverage_pct", 0.0)),
            matched_keywords_json=json.dumps(data.get("matched_keywords", [])),
            missing_keywords_json=json.dumps(data.get("missing_keywords", [])),
            missing_skills_json=json.dumps(data.get("missing_skills", [])),
            formatting_findings_json=json.dumps(data.get("formatting_findings", [])),
            recommendations_json=json.dumps(data.get("recommendations", [])),
            summary=data.get("summary", ""),
            model_used=model_used,
        )
        self.db.add(ats)
        self.db.commit()
        self.db.refresh(ats)
        return ats

    def list_ats_analyses(self, limit: int = 30) -> List[ATSAnalysis]:
        stmt = (
            select(ATSAnalysis)
            .options(joinedload(ATSAnalysis.resume))
            .order_by(desc(ATSAnalysis.created_at))
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def get_ats_analysis(self, ats_id: int) -> Optional[ATSAnalysis]:
        stmt = (
            select(ATSAnalysis)
            .options(joinedload(ATSAnalysis.resume))
            .where(ATSAnalysis.id == ats_id)
        )
        return self.db.scalars(stmt).first()

    # ---- Resume Improvements ----
    def create_improvement(
        self,
        section_type: str,
        target_role: Optional[str],
        original_content: str,
        data: Dict[str, Any],
        model_used: str,
    ) -> ResumeImprovement:
        imp = ResumeImprovement(
            section_type=section_type,
            target_role=target_role,
            original_content=original_content,
            improved_content=data.get("improved_content", ""),
            alternative_version=data.get("alternative_version"),
            key_changes_json=json.dumps(data.get("key_changes", [])),
            impact_notes=data.get("impact_notes", ""),
            model_used=model_used,
        )
        self.db.add(imp)
        self.db.commit()
        self.db.refresh(imp)
        return imp

    def list_improvements(self, limit: int = 30) -> List[ResumeImprovement]:
        stmt = select(ResumeImprovement).order_by(desc(ResumeImprovement.created_at)).limit(limit)
        return list(self.db.scalars(stmt).all())

    # ---- Job Matches ----
    def create_job_match(
        self,
        resume_id: int,
        role_title: str,
        company_name: Optional[str],
        job_description: str,
        data: Dict[str, Any],
        model_used: str,
    ) -> JobMatch:
        jm = JobMatch(
            resume_id=resume_id,
            role_title=role_title or data.get("detected_role_title") or "Target Position",
            company_name=company_name,
            job_description=job_description,
            compatibility_score=int(data.get("compatibility_score", 0)),
            technical_fit_score=int(data.get("technical_fit_score", 0)),
            experience_fit_score=int(data.get("experience_fit_score", 0)),
            education_fit_score=int(data.get("education_fit_score", 0)),
            verdict=data.get("verdict", "Evaluated"),
            summary=data.get("summary", ""),
            matching_skills_json=json.dumps(data.get("matching_skills", [])),
            missing_skills_json=json.dumps(data.get("missing_skills", [])),
            skill_gap_details_json=json.dumps(data.get("skill_gap_details", [])),
            recommendations_json=json.dumps(data.get("recommendations", [])),
            model_used=model_used,
        )
        self.db.add(jm)
        self.db.commit()
        self.db.refresh(jm)
        return jm

    def list_job_matches(self, limit: int = 30) -> List[JobMatch]:
        stmt = (
            select(JobMatch)
            .options(joinedload(JobMatch.resume))
            .order_by(desc(JobMatch.created_at))
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def get_job_match(self, match_id: int) -> Optional[JobMatch]:
        stmt = (
            select(JobMatch)
            .options(joinedload(JobMatch.resume))
            .where(JobMatch.id == match_id)
        )
        return self.db.scalars(stmt).first()

    # ---- Interview Sessions & Questions ----
    def create_interview_session(
        self,
        resume_id: Optional[int],
        target_role: str,
        company_name: Optional[str],
        job_description: str,
        category_focus: str,
        questions_data: List[Dict[str, Any]],
        model_used: str,
    ) -> InterviewSession:
        session = InterviewSession(
            resume_id=resume_id,
            target_role=target_role,
            company_name=company_name,
            job_description=job_description,
            category_focus=category_focus,
            model_used=model_used,
        )
        self.db.add(session)
        self.db.flush()

        for idx, q in enumerate(questions_data, start=1):
            question = InterviewQuestion(
                session_id=session.id,
                question_order=idx,
                category=q.get("category", "Technical"),
                difficulty=q.get("difficulty", "Intermediate"),
                question_text=q.get("question_text", ""),
                rationale=q.get("rationale", ""),
                suggested_answer=q.get("suggested_answer", ""),
            )
            self.db.add(question)

        self.db.commit()
        return self.get_interview_session(session.id)  # type: ignore[return-value]

    def get_interview_session(self, session_id: int) -> Optional[InterviewSession]:
        stmt = (
            select(InterviewSession)
            .options(joinedload(InterviewSession.questions))
            .where(InterviewSession.id == session_id)
        )
        return self.db.scalars(stmt).unique().first()

    def list_interview_sessions(self, limit: int = 30) -> List[InterviewSession]:
        stmt = (
            select(InterviewSession)
            .options(joinedload(InterviewSession.questions))
            .order_by(desc(InterviewSession.created_at))
            .limit(limit)
        )
        return list(self.db.scalars(stmt).unique().all())

    def get_interview_question(self, question_id: int) -> Optional[InterviewQuestion]:
        stmt = (
            select(InterviewQuestion)
            .options(joinedload(InterviewQuestion.session))
            .where(InterviewQuestion.id == question_id)
        )
        return self.db.scalars(stmt).first()

    def save_answer_evaluation(
        self,
        question_id: int,
        user_answer: str,
        evaluation: Dict[str, Any],
    ) -> Optional[InterviewQuestion]:
        question = self.db.get(InterviewQuestion, question_id)
        if not question:
            return None
        question.user_answer = user_answer
        question.evaluation_score = int(evaluation.get("score", 0))
        question.evaluation_feedback = evaluation.get("feedback", "")
        question.strengths_json = json.dumps(evaluation.get("strengths", []))
        question.improvements_json = json.dumps(evaluation.get("improvements", []))
        if evaluation.get("refined_suggested_answer"):
            question.suggested_answer = evaluation["refined_suggested_answer"]
        question.answered_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(question)
        return question

    # ---- Job Applications Tracker ----
    def create_application(self, payload: Dict[str, Any]) -> JobApplication:
        app_entry = JobApplication(
            company_name=payload["company_name"],
            role_title=payload["role_title"],
            status=payload.get("status", "Shortlisted"),
            platform=payload.get("platform") or "Manual",
            location=payload.get("location"),
            job_url=payload.get("job_url"),
            salary_range=payload.get("salary_range"),
            applied_date=payload.get("applied_date"),
            follow_up_date=payload.get("follow_up_date"),
            interview_status=payload.get("interview_status") or "Not Scheduled",
            match_score=payload.get("match_score"),
            resume_id=payload.get("resume_id"),
            tailored_resume_id=payload.get("tailored_resume_id"),
            resume_version_used=payload.get("resume_version_used"),
            discovered_job_id=payload.get("discovered_job_id"),
            submission_mode=payload.get("submission_mode"),
            confirmation_id=payload.get("confirmation_id"),
            notes=payload.get("notes"),
        )
        self.db.add(app_entry)
        self.db.commit()
        self.db.refresh(app_entry)
        return app_entry

    def list_applications(self, status: Optional[str] = None) -> List[JobApplication]:
        stmt = select(JobApplication).order_by(desc(JobApplication.updated_at))
        if status and status.lower() != "all":
            stmt = stmt.where(JobApplication.status == status)
        return list(self.db.scalars(stmt).all())

    def update_application(self, app_id: int, payload: Dict[str, Any]) -> Optional[JobApplication]:
        app_entry = self.db.get(JobApplication, app_id)
        if not app_entry:
            return None
        for key, value in payload.items():
            if hasattr(app_entry, key):
                setattr(app_entry, key, value)
        app_entry.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(app_entry)
        return app_entry

    def delete_application(self, app_id: int) -> bool:
        app_entry = self.db.get(JobApplication, app_id)
        if not app_entry:
            return False
        self.db.delete(app_entry)
        self.db.commit()
        return True

    # ---- Dashboard Aggregations ----
    def get_dashboard_metrics(self) -> Dict[str, Any]:
        total_resumes = self.db.scalar(select(func.count(Resume.id))) or 0
        total_analyses = self.db.scalar(select(func.count(ResumeAnalysis.id))) or 0
        avg_resume_score = self.db.scalar(select(func.avg(ResumeAnalysis.overall_score)))
        total_ats_checks = self.db.scalar(select(func.count(ATSAnalysis.id))) or 0
        avg_ats_score = self.db.scalar(select(func.avg(ATSAnalysis.ats_score)))
        total_improvements = self.db.scalar(select(func.count(ResumeImprovement.id))) or 0
        total_job_matches = self.db.scalar(select(func.count(JobMatch.id))) or 0
        avg_match_score = self.db.scalar(select(func.avg(JobMatch.compatibility_score)))

        total_interview_sessions = self.db.scalar(select(func.count(InterviewSession.id))) or 0
        total_questions = self.db.scalar(select(func.count(InterviewQuestion.id))) or 0
        answered_questions = (
            self.db.scalar(
                select(func.count(InterviewQuestion.id)).where(
                    InterviewQuestion.user_answer.is_not(None)
                )
            )
            or 0
        )
        avg_interview_score = self.db.scalar(
            select(func.avg(InterviewQuestion.evaluation_score)).where(
                InterviewQuestion.evaluation_score.is_not(None)
            )
        )

        total_applications = self.db.scalar(select(func.count(JobApplication.id))) or 0
        app_status_rows = self.db.execute(
            select(JobApplication.status, func.count(JobApplication.id)).group_by(JobApplication.status)
        ).all()
        applications_by_status = {row[0]: row[1] for row in app_status_rows}

        return {
            "total_resumes": total_resumes,
            "total_analyses": total_analyses,
            "avg_resume_score": round(float(avg_resume_score), 1) if avg_resume_score is not None else None,
            "total_ats_checks": total_ats_checks,
            "avg_ats_score": round(float(avg_ats_score), 1) if avg_ats_score is not None else None,
            "total_improvements": total_improvements,
            "total_job_matches": total_job_matches,
            "avg_match_score": round(float(avg_match_score), 1) if avg_match_score is not None else None,
            "interview_progress": {
                "total_sessions": total_interview_sessions,
                "total_questions": total_questions,
                "answered_questions": answered_questions,
                "completion_rate_pct": round((answered_questions / total_questions) * 100, 1)
                if total_questions > 0
                else 0.0,
                "avg_evaluation_score": round(float(avg_interview_score), 1)
                if avg_interview_score is not None
                else None,
            },
            "total_applications": total_applications,
            "applications_by_status": applications_by_status,
        }
