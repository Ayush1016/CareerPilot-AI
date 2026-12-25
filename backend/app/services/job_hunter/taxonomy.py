import re
from typing import Dict, List, Set, Tuple

# Canonical Skill -> Regex aliases for accurate word-boundary detection
SKILL_ALIASES: Dict[str, List[str]] = {
    "Python": [r"python"],
    "TypeScript": [r"typescript", r"\bts\b"],
    "JavaScript": [r"javascript", r"\bjs\b", r"ecmascript"],
    "Java": [r"\bjava\b"],
    "C++": [r"c\+\+"],
    "C#": [r"c#", r"\.net\b", r"dotnet"],
    "Go": [r"\bgolang\b", r"\bgo\b(?=\s+(?:developer|engineer|programming|backend|microservices))"],
    "Rust": [r"\brust\b"],
    "SQL": [r"\bsql\b"],
    "FastAPI": [r"fastapi", r"fast\s*api"],
    "Django": [r"django"],
    "Flask": [r"flask"],
    "Node.js": [r"node\.?js", r"\bnode\b"],
    "Express.js": [r"express\.?js"],
    "Spring Boot": [r"spring\s*boot", r"\bspring\b"],
    "JDBC": [r"\bjdbc\b", r"hibernate", r"\bjpa\b"],
    "Maven": [r"\bmaven\b", r"\bgradle\b"],
    "Socket.IO": [r"socket\.?io"],
    "React": [r"react\.?js", r"\breact\b"],
    "Next.js": [r"next\.?js"],
    "Vue.js": [r"vue\.?js", r"\bvue\b"],
    "Angular": [r"angular"],
    "HTML5": [r"html5?", r"\bhtml\b"],
    "CSS3": [r"css3?", r"modern\s+css"],
    "Tailwind CSS": [r"tailwind(?:\s*css)?"],
    "Redux": [r"redux"],
    "Vite": [r"\bvite\b"],
    "REST APIs": [r"rest(?:ful)?\s+apis?", r"\brest\b"],
    "GraphQL": [r"graphql"],
    "gRPC": [r"\bgrpc\b"],
    "WebSockets": [r"websockets?"],
    "Microservices": [r"microservices?"],
    "System Design": [r"system\s+design", r"distributed\s+systems?"],
    "PostgreSQL": [r"postgresql", r"postgres"],
    "MySQL": [r"mysql"],
    "SQLite": [r"sqlite3?"],
    "MongoDB": [r"mongodb", r"\bmongo\b"],
    "Redis": [r"\bredis\b"],
    "Elasticsearch": [r"elasticsearch", r"opensearch"],
    "Vector Databases": [r"vector\s+(?:db|databases?)", r"pinecone", r"weaviate", r"qdrant", r"pgvector", r"chromadb", r"faiss"],
    "SQLAlchemy": [r"sqlalchemy"],
    "Pydantic": [r"pydantic"],
    "LangChain": [r"langchain"],
    "LangGraph": [r"langgraph"],
    "MCP (Model Context Protocol)": [r"model\s+context\s+protocol", r"\bmcp\b"],
    "Agentic Workflows": [r"agentic\s+workflows?", r"multi[\-\s]agent", r"tool[\-\s]calling"],
    "LlamaIndex": [r"llamaindex"],
    "Generative AI": [r"gen(?:erative)?\s*ai", r"llms?", r"large\s+language\s+models?"],
    "RAG": [r"\brag\b", r"retrieval[\s\-]+augmented\s+generation"],
    "Prompt Engineering": [r"prompt\s+engineering", r"structured\s+outputs?"],
    "OpenAI / OpenRouter": [r"openai", r"openrouter"],
    "Amazon Bedrock": [r"amazon\s+bedrock", r"\bbedrock\b"],
    "Machine Learning": [r"machine\s+learning", r"\bml\b"],
    "Deep Learning": [r"deep\s+learning"],
    "PyTorch": [r"pytorch"],
    "TensorFlow": [r"tensorflow"],
    "Scikit-Learn": [r"scikit[\s\-]?learn", r"sklearn"],
    "NLP": [r"\bnlp\b", r"natural\s+language\s+processing"],
    "Pandas": [r"pandas"],
    "NumPy": [r"numpy"],
    "Data Pipelines": [r"etl", r"data\s+pipelines?", r"airflow", r"kafka", r"spark"],
    "AWS": [r"\baws\b", r"amazon\s+web\s+services", r"\bec2\b", r"\bs3\b", r"lambda"],
    "Azure": [r"\bazure\b"],
    "GCP": [r"\bgcp\b", r"google\s+cloud"],
    "Docker": [r"docker", r"containers?"],
    "Kubernetes": [r"kubernetes", r"\bk8s\b"],
    "Terraform": [r"terraform", r"infrastructure\s+as\s+code"],
    "CI/CD": [r"ci\s*/\s*cd", r"github\s+actions", r"gitlab\s+ci", r"jenkins"],
    "Linux": [r"\blinux\b", r"unix"],
    "Git": [r"\bgit\b", r"github", r"gitlab"],
    "Pytest": [r"pytest", r"unit\s+testing"],
    "Vitest / Jest": [r"vitest", r"\bjest\b", r"playwright", r"cypress"],
    "Agile / Scrum": [r"\bagile\b", r"\bscrum\b"],
    "OAuth / JWT": [r"oauth2?", r"\bjwt\b", r"authentication"],
}

# Legitimate adjacent terminology map (Category C: Recommended Keywords):
# Maps a target JD keyword -> set of supporting skills that prove the candidate legitimately knows the concept.
LEGITIMATE_ADJACENT_KEYWORDS: Dict[str, Tuple[Set[str], str]] = {
    "REST APIs": (
        {"FastAPI", "Django", "Flask", "Express.js", "Spring Boot"},
        "Your backend web framework experience directly involves building HTTP/REST endpoints.",
    ),
    "Prompt Engineering": (
        {"LangChain", "Generative AI", "OpenAI / OpenRouter", "RAG"},
        "Your LLM/GenAI pipeline work legitimately encompasses prompt and structured-output design.",
    ),
    "Generative AI": (
        {"LangChain", "LlamaIndex", "RAG", "OpenAI / OpenRouter"},
        "Your hands-on LLM orchestration stack directly demonstrates Generative AI engineering.",
    ),
    "Microservices": (
        {"FastAPI", "Docker", "Kubernetes", "gRPC"},
        "Your modular service architecture experience supports highlighting service-oriented design if applicable.",
    ),
    "SQL": (
        {"PostgreSQL", "MySQL", "SQLite", "SQLAlchemy"},
        "Your relational database work inherently uses SQL querying and schema design.",
    ),
    "JavaScript": (
        {"TypeScript", "React", "Next.js", "Node.js", "Vue.js"},
        "Your TypeScript/modern frontend work inherently demonstrates JavaScript proficiency.",
    ),
    "HTML5": (
        {"React", "Next.js", "Vue.js", "Angular"},
        "Your web frontend component development directly utilizes semantic HTML.",
    ),
    "CSS3": (
        {"React", "Tailwind CSS", "Next.js", "Vue.js"},
        "Your UI component styling directly involves modern CSS layout and design.",
    ),
    "Pytest": (
        {"Python", "FastAPI", "Django"},
        "If you wrote automated tests for your Python services, explicitly list your test runner (e.g. Pytest).",
    ),
    "Git": (
        {"Python", "TypeScript", "React", "FastAPI", "Java", "CI/CD"},
        "Standard version control used across software engineering projects—safe to list explicitly if used.",
    ),
}

# Role archetypes mapped to indicator skills
ROLE_ARCHETYPES: List[Tuple[str, Set[str], int]] = [
    ("AI / GenAI Engineer", {"LangChain", "LangGraph", "Generative AI", "RAG", "MCP (Model Context Protocol)", "Agentic Workflows", "Amazon Bedrock"}, 2),
    ("Backend Python Engineer", {"Python", "FastAPI", "Django", "Flask", "PostgreSQL", "SQLAlchemy", "REST APIs"}, 3),
    ("Java Backend Developer", {"Java", "Spring Boot", "JDBC", "Maven", "MySQL", "REST APIs"}, 3),
    ("Full-Stack Software Engineer", {"React", "TypeScript", "JavaScript", "Python", "FastAPI", "Node.js", "Spring Boot"}, 3),
    ("Frontend React Engineer", {"React", "TypeScript", "JavaScript", "Next.js", "CSS3", "Tailwind CSS"}, 3),
    ("Machine Learning Engineer", {"Machine Learning", "PyTorch", "TensorFlow", "Scikit-Learn", "NLP"}, 2),
    ("Data Engineer", {"Python", "SQL", "Data Pipelines", "Pandas", "PostgreSQL"}, 4),
    ("Cloud / DevOps Engineer", {"AWS", "Docker", "Kubernetes", "Terraform", "CI/CD"}, 3),
]

# Titles belonging to non-engineering / non-technical categories that must be filtered or penalized
UNRELATED_JOB_TITLE_REGEX = re.compile(
    r"\b(freelance\s+writer|copywriter|content\s+writer|content\s+reviewer|ghostwriter|editor|journalist|"
    r"account\s+executive|account\s+development|sales\s+representative|inside\s+sales|sales\s+development|"
    r"business\s+development|bdr|sdr|customer\s+service|customer\s+support|customer\s+success|"
    r"patient\s+care|call\s+center|office\s+assistant|executive\s+assistant|virtual\s+assistant|"
    r"receptionist|recruiter|talent\s+acquisition|hr\s+generalist|people\s+operations|"
    r"collections|credit\s+and\s+collections|accountant|bookkeeper|payroll|tax\s+specialist|"
    r"legal\s+counsel|paralegal|nurse|caregiver|social\s+media\s+manager|onboarding\s+operations|"
    r"produktspezialist|marketing\s+coordinator|brand\s+ambassador)\b",
    re.IGNORECASE,
)

TECH_ROLE_TITLE_REGEX = re.compile(
    r"\b(engineer|developer|software|backend|frontend|full[\-\s]?stack|ai|genai|ml|machine\s+learning|"
    r"data\s+scientist|data\s+engineer|devops|sre|cloud|platform|architect|python|java|react|typescript|"
    r"golang|rust|node|security\s+engineer|qa\s+engineer|sdet|programmer|technical\s+lead)\b",
    re.IGNORECASE,
)


def is_unrelated_non_tech_title(title: str) -> bool:
    if UNRELATED_JOB_TITLE_REGEX.search(title or ""):
        return True
    return False


def is_relevant_tech_role_title(title: str) -> bool:
    if not title or is_unrelated_non_tech_title(title):
        return False
    return bool(TECH_ROLE_TITLE_REGEX.search(title))


def extract_canonical_skills(text: str) -> List[str]:
    lower = text.lower()
    found: List[str] = []
    for canonical, patterns in SKILL_ALIASES.items():
        for pat in patterns:
            if re.search(r"(?<![a-z0-9])" + pat + r"(?![a-z0-9])", lower):
                found.append(canonical)
                break
    return found
