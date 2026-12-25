import math
import re
from typing import Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session
from app.db.models import DiscoveredJob, JobApplication, Resume

_STOP = {
    "the", "and", "for", "with", "that", "this", "from", "your", "have", "are", "you",
    "our", "can", "all", "has", "not", "but", "they", "their", "what", "who", "about",
    "into", "more", "other", "than", "then", "how", "why", "should", "would", "could",
    "which", "when", "where", "was", "were", "will", "been", "being", "also", "just",
}


def _tokenize(text: str) -> List[str]:
    return [
        t
        for t in re.findall(r"[a-zA-Z0-9+#.\-]{2,}", (text or "").lower())
        if t not in _STOP
    ]


class CareerRAGService:
    """
    Lightweight, 100% local RAG retriever over the user's resumes, discovered/saved jobs,
    and tracked applications. Uses BM25-inspired TF-IDF token overlap with zero external
    vector database requirements.
    """

    def __init__(self, db: Session):
        self.db = db

    def retrieve_context(
        self,
        query: str,
        resume_id: Optional[int] = None,
        top_k: int = 6,
    ) -> List[Dict[str, str]]:
        q_tokens = set(_tokenize(query))
        docs: List[Dict[str, str]] = []

        # Resumes (prioritize active/selected resume)
        resume_stmt = select(Resume).order_by(desc(Resume.is_active), desc(Resume.created_at))
        if resume_id is not None:
            resumes = [r for r in self.db.scalars(resume_stmt).all() if r.id == resume_id]
        else:
            resumes = list(self.db.scalars(resume_stmt).all())[:3]

        for r in resumes:
            name = r.display_name or r.filename
            # Chunk resume into readable sections (~700 chars each)
            text = r.extracted_text or ""
            for idx in range(0, min(len(text), 4200), 700):
                chunk = text[idx : idx + 700].strip()
                if chunk:
                    docs.append(
                        {
                            "source_type": "resume",
                            "source_label": f"Resume: {name}",
                            "content": chunk,
                        }
                    )

        # Saved / recent discovered jobs
        job_stmt = (
            select(DiscoveredJob)
            .where(DiscoveredJob.job_status == "active")
            .order_by(desc(DiscoveredJob.is_saved), desc(DiscoveredJob.posted_at))
            .limit(20)
        )
        for j in self.db.scalars(job_stmt).all():
            snippet = f"{j.title} at {j.company_name} ({j.location}, {j.work_mode}). Salary: {j.salary_text or 'Not disclosed'}. {(j.description or '')[:550]}"
            docs.append(
                {
                    "source_type": "job",
                    "source_label": f"Job: {j.title} @ {j.company_name}",
                    "content": snippet,
                }
            )

        # Tracked applications
        for a in self.db.scalars(select(JobApplication).order_by(desc(JobApplication.updated_at)).limit(12)).all():
            snippet = (
                f"Application to {a.role_title} at {a.company_name}. "
                f"Status: {a.status}, Interview: {a.interview_status or 'Not Scheduled'}, "
                f"Match: {a.match_score or 'N/A'}%, Notes: {a.notes or 'None'}."
            )
            docs.append(
                {
                    "source_type": "application",
                    "source_label": f"Application: {a.role_title} @ {a.company_name}",
                    "content": snippet,
                }
            )

        if not docs:
            return []

        if not q_tokens:
            return docs[:top_k]

        # Score documents by weighted token overlap + document frequency dampening
        df: Dict[str, int] = {}
        tokenized_docs = []
        for d in docs:
            toks = _tokenize(d["source_label"] + " " + d["content"])
            tokenized_docs.append(toks)
            for t in set(toks):
                df[t] = df.get(t, 0) + 1

        n_docs = len(docs)
        scored = []
        for d, toks in zip(docs, tokenized_docs):
            tok_counts: Dict[str, int] = {}
            for t in toks:
                tok_counts[t] = tok_counts.get(t, 0) + 1
            score = 0.0
            for qt in q_tokens:
                if qt in tok_counts:
                    idf = math.log(1.0 + (n_docs / (1.0 + df.get(qt, 0))))
                    score += (1.0 + math.log(tok_counts[qt])) * idf
            # Slight priority for resume chunks when answering career questions
            if d["source_type"] == "resume":
                score += 0.25
            scored.append((score, d))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item[1] for item in scored[:top_k]]
