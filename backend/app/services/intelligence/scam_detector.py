import re
from typing import Dict, List, Tuple

_SCAM_PATTERNS: List[Tuple[str, str, int]] = [
    (
        r"\b(registration\s+fee|training\s+fee|security\s+deposit|pay\s+to\s+apply|processing\s+fee|upfront\s+payment)\b",
        "Mentions upfront fee or payment requirement",
        40,
    ),
    (
        r"\b(whatsapp\s+only|telegram\s+only|contact\s+on\s+telegram|dm\s+on\s+whatsapp|t\.me/)\b",
        "Requests messaging solely via Telegram/WhatsApp",
        30,
    ),
    (
        r"\b(gmail\.com|yahoo\.com|hotmail\.com|outlook\.com)\b",
        "Lists personal webmail domain instead of corporate email",
        15,
    ),
    (
        r"\b(guaranteed\s+income|earn\s+\$?\d+\s*per\s*day|no\s+interview\s+needed|instant\s+offer|urgent\s+hiring\s+no\s+experience)\b",
        "Uses unrealistic hiring or guaranteed-income phrasing",
        30,
    ),
    (
        r"\b(wire\s+transfer|crypto\s+payment|gift\s+card|check\s+cashing)\b",
        "References suspicious payment mechanisms",
        45,
    ),
]

_CATEGORY_RULES: List[Tuple[str, List[str]]] = [
    ("AI / GenAI & ML", ["genai", "generative ai", "llm", "rag", "langchain", "langgraph", "machine learning", "ml engineer", "ai engineer", "nlp", "computer vision", "deep learning"]),
    ("Data Engineering & Analytics", ["data engineer", "data scientist", "data analyst", "analytics engineer", "etl", "spark", "airflow", "bi developer"]),
    ("Cloud / DevOps & SRE", ["devops", "sre", "site reliability", "cloud engineer", "kubernetes", "infrastructure", "platform engineer", "terraform"]),
    ("Security Engineering", ["security engineer", "appsec", "devsecops", "cybersecurity", "penetration"]),
    ("QA & Test Automation", ["qa ", "quality assurance", "sdet", "test automation", "automation engineer"]),
    ("Mobile Engineering", ["android", "ios", "flutter", "react native", "mobile developer", "mobile engineer"]),
    ("Frontend Engineering", ["frontend", "front-end", "front end", "react", "angular", "vue", "ui engineer"]),
    ("Full-Stack Engineering", ["full-stack", "full stack", "fullstack"]),
    ("Backend Engineering", ["backend", "back-end", "back end", "api engineer", "java", "python", "golang", "node.js", "spring boot", "fastapi", "django"]),
]


def assess_job_scam_risk(title: str, company: str, job_url: str, description: str) -> Dict[str, object]:
    """Deterministic scam-risk indicator check. Flags risk signals without making definitive legal claims."""
    combined = f"{title} {description}".lower()
    flags: List[str] = []
    score = 0

    for pattern, label, weight in _SCAM_PATTERNS:
        if re.search(pattern, combined, re.IGNORECASE):
            flags.append(label)
            score += weight

    if not company or company.strip().lower() in {"unknown", "unknown company", "n/a"}:
        flags.append("Missing or unverified company name")
        score += 15

    if not job_url or not job_url.startswith(("http://", "https://")):
        flags.append("Missing valid HTTPS job URL")
        score += 15

    if len((description or "").strip()) < 80:
        flags.append("Very short or vague job description")
        score += 10

    if score >= 45:
        level = "high"
    elif score >= 20:
        level = "medium"
    else:
        level = "low"

    return {"level": level, "score": min(100, score), "flags": flags}


def classify_job_category(title: str, description: str = "") -> str:
    """Deterministically categorize a technical job listing."""
    t_low = (title or "").lower()
    for category, keywords in _CATEGORY_RULES:
        if any(k in t_low for k in keywords):
            return category
    d_low = (description or "")[:500].lower()
    for category, keywords in _CATEGORY_RULES:
        if sum(1 for k in keywords if k in d_low) >= 2:
            return category
    return "Software Engineering"
