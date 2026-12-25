import json
import re
from typing import Any, Dict, List, Optional, Tuple, Type, TypeVar
from fastapi import HTTPException, status
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel
from app.config import Settings, get_settings
from app.schemas.models import (
    LLMAnswerEvaluationOutput,
    LLMATSAnalysisOutput,
    LLMInterviewGenerationOutput,
    LLMJobMatchOutput,
    LLMResumeAnalysisOutput,
    LLMResumeImprovementOutput,
)
from app.schemas.job_hunter import (
    LLMApplicationAnswersOutput,
    LLMTailoredResumeOutput,
)

T = TypeVar("T", bound=BaseModel)


class AIConfigurationError(HTTPException):
    def __init__(self) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error_code": "API_KEY_MISSING",
                "message": (
                    "OpenRouter API key is not configured. Add OPENROUTER_API_KEY to "
                    "backend/.env (see backend/.env.example) to enable live AI features."
                ),
            },
        )


class AIServiceError(HTTPException):
    def __init__(self, message: str, status_code: int = status.HTTP_502_BAD_GATEWAY) -> None:
        super().__init__(
            status_code=status_code,
            detail={
                "error_code": "AI_PROVIDER_ERROR",
                "message": message,
            },
        )


_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "will", "have", "are",
    "you", "our", "can", "all", "has", "not", "but", "they", "their", "what", "who",
    "about", "into", "more", "other", "than", "then", "them", "these", "some", "such",
    "only", "over", "also", "work", "working", "team", "role", "ability", "experience",
    "years", "year", "strong", "using", "used", "must", "plus", "preferred", "required",
    "including", "across", "within", "well", "good", "high", "new", "build", "building",
}


def compute_lexical_keyword_signals(resume_text: str, jd_text: str) -> Dict[str, Any]:
    """
    Extract deterministic lexical term statistics between a resume and job description
    to ground the LLM's semantic ATS evaluation in real document tokens.
    """
    token_pattern = r"\b[a-zA-Z][a-zA-Z0-9+#.\-]{1,28}\b"
    jd_tokens = [t.strip(".-") for t in re.findall(token_pattern, jd_text)]
    resume_lower = resume_text.lower()

    freq: Dict[str, int] = {}
    display_form: Dict[str, str] = {}
    for tok in jd_tokens:
        low = tok.lower()
        if len(low) < 2 or low in _STOPWORDS:
            continue
        freq[low] = freq.get(low, 0) + 1
        if low not in display_form:
            display_form[low] = tok

    ranked_terms = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:45]
    present = []
    absent = []
    for low, _count in ranked_terms:
        pattern = r"(?<![a-z0-9])" + re.escape(low) + r"(?![a-z0-9])"
        if re.search(pattern, resume_lower):
            present.append(display_form[low])
        else:
            absent.append(display_form[low])

    total = len(present) + len(absent)
    lexical_overlap = round((len(present) / total) * 100, 1) if total > 0 else 0.0
    return {
        "top_jd_terms_present": present[:25],
        "top_jd_terms_absent": absent[:25],
        "raw_lexical_overlap_pct": lexical_overlap,
    }


def _extract_json_block(raw_text: str) -> str:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


class CareerPilotAIService:
    """Orchestrates structured LLM calls through OpenRouter using LangChain."""

    def _get_client(self, temperature: float = 0.2) -> Tuple[ChatOpenAI, Settings]:
        settings = get_settings()
        if not settings.is_ai_configured:
            raise AIConfigurationError()

        llm = ChatOpenAI(
            model=settings.openrouter_model,
            api_key=settings.openrouter_api_key,  # type: ignore[arg-type]
            base_url=settings.openrouter_base_url,
            temperature=temperature,
            max_retries=2,
            timeout=90,
            default_headers={
                "HTTP-Referer": settings.app_site_url,
                "X-Title": settings.app_title,
            },
        )
        return llm, settings

    async def _invoke_structured(
        self,
        schema_cls: Type[T],
        system_prompt: str,
        user_prompt: str,
        variables: Dict[str, Any],
        temperature: float = 0.2,
    ) -> Tuple[T, str]:
        llm, settings = self._get_client(temperature=temperature)
        parser = PydanticOutputParser(pydantic_object=schema_cls)

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    system_prompt
                    + "\n\nCRITICAL OUTPUT FORMAT REQUIREMENT:\n"
                    "Return ONLY a valid JSON object matching the schema below. "
                    "Do not include commentary outside the JSON.\n{format_instructions}",
                ),
                ("human", user_prompt),
            ]
        )

        chain = prompt | llm
        invoke_vars = {**variables, "format_instructions": parser.get_format_instructions()}

        try:
            ai_msg = await chain.ainvoke(invoke_vars)
        except AIConfigurationError:
            raise
        except Exception as exc:
            err_str = str(exc)
            if "401" in err_str or "Unauthorized" in err_str or "invalid_api_key" in err_str.lower():
                raise AIServiceError(
                    "OpenRouter rejected the API key (401 Unauthorized). Check OPENROUTER_API_KEY in backend/.env.",
                    status_code=status.HTTP_401_UNAUTHORIZED,
                ) from exc
            raise AIServiceError(f"OpenRouter request failed: {err_str}") from exc

        raw_content = ai_msg.content if isinstance(ai_msg.content, str) else json.dumps(ai_msg.content)

        try:
            parsed = parser.parse(raw_content)
            return parsed, settings.openrouter_model
        except Exception:
            try:
                extracted = _extract_json_block(raw_content)
                parsed_dict = json.loads(extracted)
                return schema_cls.model_validate(parsed_dict), settings.openrouter_model
            except Exception as parse_exc:
                raise AIServiceError(
                    f"Failed to parse structured AI response from model '{settings.openrouter_model}': {parse_exc}"
                ) from parse_exc

    async def analyze_resume(self, resume_text: str) -> Tuple[Dict[str, Any], str]:
        from app.services.resume_scoring_service import resume_scoring_service

        deterministic_score = resume_scoring_service.score_resume(resume_text)

        system_prompt = (
            "You are a Principal Technical Recruiter and Executive Resume Strategist. "
            "Thoroughly analyze the provided resume text. Extract skills (grouped logically), education, "
            "work experience, and projects strictly from what appears in the resume—never invent credentials, "
            "companies, or skills not present in the document. Provide specific, evidence-backed strengths, "
            "weaknesses, and actionable improvement recommendations."
        )
        user_prompt = "Analyze the following resume:\n\n--- RESUME START ---\n{resume_text}\n--- RESUME END ---"
        result, model_used = await self._invoke_structured(
            LLMResumeAnalysisOutput,
            system_prompt,
            user_prompt,
            {"resume_text": resume_text[:28000]},
            temperature=0.15,
        )
        payload = result.model_dump()
        # Authoritative, reproducible 8-category content-derived score (eliminates modal 85/100 LLM bias)
        payload["overall_score"] = deterministic_score["overall_score"]
        payload["category_scores"] = deterministic_score["category_scores"]
        return payload, model_used

    async def analyze_ats(
        self, resume_text: str, job_description: str, job_title: Optional[str] = None
    ) -> Tuple[Dict[str, Any], str]:
        lexical_signals = compute_lexical_keyword_signals(resume_text, job_description)
        system_prompt = (
            "You are an Applicant Tracking System (ATS) Parsing & Ranking Specialist. "
            "Compare the candidate's resume against the target job description. "
            "Evaluate exact keyword presence, domain skill coverage, seniority alignment, and ATS parseability. "
            "Never fabricate matched keywords that do not appear in the resume. Provide concrete, honest recommendations."
        )
        user_prompt = (
            "Target Job Title Hint: {job_title}\n\n"
            "Lexical Pre-Scan Reference:\n"
            "- High-frequency JD terms detected in resume: {present_terms}\n"
            "- High-frequency JD terms not found verbatim: {absent_terms}\n\n"
            "--- JOB DESCRIPTION ---\n{job_description}\n\n"
            "--- CANDIDATE RESUME ---\n{resume_text}"
        )
        result, model_used = await self._invoke_structured(
            LLMATSAnalysisOutput,
            system_prompt,
            user_prompt,
            {
                "job_title": job_title or "Infer from job description",
                "present_terms": ", ".join(lexical_signals["top_jd_terms_present"]) or "None",
                "absent_terms": ", ".join(lexical_signals["top_jd_terms_absent"]) or "None",
                "job_description": job_description[:18000],
                "resume_text": resume_text[:24000],
            },
            temperature=0.15,
        )
        return result.model_dump(), model_used

    async def improve_resume_section(
        self,
        section_type: str,
        content: str,
        target_role: Optional[str] = None,
        job_context: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], str]:
        section_guidelines = {
            "summary": (
                "Rewrite this Professional Summary into a compelling, concise 3-4 line executive summary "
                "highlighting core expertise, domain focus, and value proposition."
            ),
            "experience": (
                "Rewrite these Work Experience bullet points using strong action verbs and clear "
                "Action -> Context -> Result phrasing."
            ),
            "project": (
                "Rewrite this Project Description to clearly highlight problem solved, architecture/tech stack used, "
                "and technical outcomes."
            ),
        }
        guideline = section_guidelines.get(section_type, section_guidelines["experience"])

        system_prompt = (
            "You are an Expert Resume Writer. "
            f"{guideline}\n"
            "STRICT FACTUAL ACCURACY RULE: Never invent fake statistics, employers, degrees, or technologies "
            "not stated in the user's input. If adding quantification would strengthen a bullet where no numbers "
            "were given, insert an explicit bracketed placeholder like '[X%]' or '[N+]' and mention it in impact_notes "
            "so the user can fill in their real figure."
        )
        user_prompt = (
            "Section Type: {section_type}\n"
            "Target Role: {target_role}\n"
            "Optional Job Description Context: {job_context}\n\n"
            "--- ORIGINAL CONTENT ---\n{content}"
        )
        result, model_used = await self._invoke_structured(
            LLMResumeImprovementOutput,
            system_prompt,
            user_prompt,
            {
                "section_type": section_type,
                "target_role": target_role or "General Career Advancement",
                "job_context": (job_context or "Not provided")[:8000],
                "content": content[:12000],
            },
            temperature=0.35,
        )
        return result.model_dump(), model_used

    async def match_job(
        self,
        resume_text: str,
        job_description: str,
        role_title: Optional[str] = None,
        company_name: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], str]:
        system_prompt = (
            "You are a Senior Hiring Manager and Career Strategist. "
            "Perform an in-depth compatibility and skill-gap evaluation comparing the candidate's resume "
            "to the target job description. Score overall compatibility, technical fit, experience fit, and "
            "education fit objectively (0-100). Break down matching vs. missing skills with evidence and actionable "
            "upskilling or resume-positioning steps."
        )
        user_prompt = (
            "Role Title: {role_title}\n"
            "Company: {company_name}\n\n"
            "--- JOB DESCRIPTION ---\n{job_description}\n\n"
            "--- CANDIDATE RESUME ---\n{resume_text}"
        )
        result, model_used = await self._invoke_structured(
            LLMJobMatchOutput,
            system_prompt,
            user_prompt,
            {
                "role_title": role_title or "Infer from Job Description",
                "company_name": company_name or "Not specified",
                "job_description": job_description[:18000],
                "resume_text": resume_text[:24000],
            },
            temperature=0.2,
        )
        return result.model_dump(), model_used

    async def generate_interview_questions(
        self,
        resume_text: str,
        job_description: str,
        target_role: str,
        category_focus: str = "mixed",
        question_count: int = 6,
    ) -> Tuple[List[Dict[str, Any]], str]:
        focus_instructions = {
            "technical": "Generate strictly Technical questions (system design, stack depth, debugging, architecture).",
            "hr": "Generate strictly HR / Behavioral questions (STAR leadership, conflict resolution, ownership, adaptability).",
            "mixed": "Generate a balanced mix of Technical questions and HR / Behavioral questions.",
        }
        focus_rule = focus_instructions.get(category_focus, focus_instructions["mixed"])

        system_prompt = (
            "You are a Staff Interviewer conducting a structured interview loop. "
            f"{focus_rule} Generate exactly {question_count} high-signal questions tailored specifically to "
            "the intersection of the candidate's resume and the target job description. "
            "For each question, include a clear rationale and a strong suggested answer grounded in the candidate's actual background."
        )
        user_prompt = (
            "Target Role: {target_role}\n"
            "Question Count: {question_count}\n\n"
            "--- JOB DESCRIPTION ---\n{job_description}\n\n"
            "--- CANDIDATE RESUME ---\n{resume_text}"
        )
        result, model_used = await self._invoke_structured(
            LLMInterviewGenerationOutput,
            system_prompt,
            user_prompt,
            {
                "target_role": target_role,
                "question_count": question_count,
                "job_description": job_description[:16000],
                "resume_text": resume_text[:20000],
            },
            temperature=0.4,
        )
        return [q.model_dump() for q in result.questions], model_used

    async def evaluate_interview_answer(
        self,
        target_role: str,
        category: str,
        question_text: str,
        suggested_answer: str,
        user_answer: str,
    ) -> Tuple[Dict[str, Any], str]:
        system_prompt = (
            "You are an Objective Interview Coach. Evaluate the candidate's submitted answer to the interview question. "
            "Score honestly from 0 to 100 based on relevance, technical accuracy or STAR structure, specificity, and clarity. "
            "Provide encouraging yet rigorous feedback, key strengths, specific improvements, and a refined model answer."
        )
        user_prompt = (
            "Target Role: {target_role}\n"
            "Category: {category}\n"
            "Interview Question: {question_text}\n"
            "Reference Benchmark Answer: {suggested_answer}\n\n"
            "--- CANDIDATE SUBMITTED ANSWER ---\n{user_answer}"
        )
        result, model_used = await self._invoke_structured(
            LLMAnswerEvaluationOutput,
            system_prompt,
            user_prompt,
            {
                "target_role": target_role,
                "category": category,
                "question_text": question_text,
                "suggested_answer": suggested_answer,
                "user_answer": user_answer[:10000],
            },
            temperature=0.2,
        )
        return result.model_dump(), model_used

    async def generate_tailored_resume(
        self,
        resume_text: str,
        job_title: str,
        company_name: str,
        job_description: str,
        existing_keywords: List[str],
        recommended_keywords: List[str],
    ) -> Tuple[Dict[str, Any], str]:
        system_prompt = (
            "You are an Executive Technical Resume Architect. Tailor the candidate's resume specifically "
            "for the target job description while STRICTLY preserving 100% factual accuracy. "
            "RULES:\n"
            "1. Never invent employers, job titles, dates, degrees, certifications, or technologies the candidate has not used.\n"
            "2. Rewrite the professional summary, experience bullet points, and project descriptions to highlight relevant "
            "accomplishments and legitimately surface supported keywords.\n"
            "3. Where quantification could strengthen a bullet without numbers in the original, use explicit placeholders like '[X%]' or '[N+]'.\n"
            "4. Write a compelling, tailored 3-paragraph cover letter addressed to the hiring team."
        )
        user_prompt = (
            "Target Role: {job_title}\n"
            "Target Company: {company_name}\n"
            "Existing Matched Keywords: {existing_keywords}\n"
            "Legitimate Recommended Keywords to Surface Truthfully: {recommended_keywords}\n\n"
            "--- TARGET JOB DESCRIPTION ---\n{job_description}\n\n"
            "--- ORIGINAL CANDIDATE RESUME (SOURCE OF TRUTH) ---\n{resume_text}"
        )
        result, model_used = await self._invoke_structured(
            LLMTailoredResumeOutput,
            system_prompt,
            user_prompt,
            {
                "job_title": job_title,
                "company_name": company_name,
                "existing_keywords": ", ".join(existing_keywords[:25]) or "None",
                "recommended_keywords": ", ".join(recommended_keywords[:15]) or "None",
                "job_description": job_description[:16000],
                "resume_text": resume_text[:24000],
            },
            temperature=0.25,
        )
        return result.model_dump(), model_used

    async def generate_application_answers(
        self,
        resume_text: str,
        job_title: str,
        company_name: str,
        job_description: str,
    ) -> Tuple[Dict[str, Any], str]:
        system_prompt = (
            "You are a Senior Career Coach helping a candidate prepare truthful, high-conviction application "
            "responses for an employer job portal. Ground every answer strictly in the candidate's actual resume "
            "and align directly with the target job description. Never fabricate experience."
        )
        user_prompt = (
            "Target Role: {job_title}\n"
            "Company: {company_name}\n\n"
            "--- JOB DESCRIPTION ---\n{job_description}\n\n"
            "--- CANDIDATE RESUME ---\n{resume_text}"
        )
        result, model_used = await self._invoke_structured(
            LLMApplicationAnswersOutput,
            system_prompt,
            user_prompt,
            {
                "job_title": job_title,
                "company_name": company_name,
                "job_description": job_description[:15000],
                "resume_text": resume_text[:20000],
            },
            temperature=0.3,
        )
        return result.model_dump(), model_used

    async def chat_career_assistant(
        self,
        question: str,
        context_chunks: List[Dict[str, str]],
    ) -> Tuple[str, str]:
        system_prompt = (
            "You are CareerPilot AI, a concise, practical career advisor. "
            "Answer the user's question grounded ONLY in the retrieved context excerpts below "
            "(their resume, discovered jobs, and applications). Never invent experience, salaries, "
            "or job listings not present in the context. Cite the source labels when referencing specifics."
        )
        ctx_text = "\n\n".join(
            f"[{i+1}] {c['source_label']}\n{c['content']}" for i, c in enumerate(context_chunks)
        ) or "No stored resume or job context yet."
        llm, settings = self._get_client(temperature=0.25)
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system_prompt + "\n\nRETRIEVED CONTEXT:\n{context}"),
                ("human", "{question}"),
            ]
        )
        try:
            msg = await (prompt | llm).ainvoke({"context": ctx_text[:18000], "question": question[:4000]})
        except AIConfigurationError:
            raise
        except Exception as exc:
            raise AIServiceError(f"OpenRouter request failed: {exc}") from exc
        answer = msg.content if isinstance(msg.content, str) else json.dumps(msg.content)
        return answer.strip(), settings.openrouter_model

    async def generate_recruiter_outreach(
        self,
        resume_text: str,
        job_title: str,
        company_name: str,
        job_description: str,
        tone: str = "concise",
    ) -> Tuple[str, str]:
        system_prompt = (
            "You write truthful, high-response recruiter outreach messages (LinkedIn note / short email). "
            "Keep it grounded strictly in the candidate's actual resume and the target role. "
            "Never fabricate achievements or years of experience."
        )
        llm, settings = self._get_client(temperature=0.35)
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system_prompt),
                (
                    "human",
                    "Tone: {tone}\nRole: {job_title}\nCompany: {company_name}\n\n"
                    "JOB DESCRIPTION:\n{jd}\n\nRESUME:\n{resume}",
                ),
            ]
        )
        try:
            msg = await (prompt | llm).ainvoke(
                {
                    "tone": tone,
                    "job_title": job_title,
                    "company_name": company_name,
                    "jd": job_description[:8000],
                    "resume": resume_text[:12000],
                }
            )
        except AIConfigurationError:
            raise
        except Exception as exc:
            raise AIServiceError(f"OpenRouter request failed: {exc}") from exc
        out = msg.content if isinstance(msg.content, str) else json.dumps(msg.content)
        return out.strip(), settings.openrouter_model


ai_service = CareerPilotAIService()
