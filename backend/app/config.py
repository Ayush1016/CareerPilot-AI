import os
from pathlib import Path
from typing import List
from dotenv import load_dotenv
from pydantic import BaseModel

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE_PATH = BACKEND_DIR / ".env"


class Settings(BaseModel):
    openrouter_api_key: str = ""
    openrouter_model: str = "openai/gpt-4o-mini"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    app_site_url: str = "http://localhost:5174"
    app_title: str = "CareerPilot AI"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'careerpilot.db').as_posix()}"
    max_upload_size_mb: int = 10
    cors_origins: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Optional Legitimate / Partner Job Platform Integrations
    adzuna_app_id: str = ""
    adzuna_api_key: str = ""
    adzuna_country: str = "in"
    linkedin_partner_client_id: str = ""
    linkedin_partner_access_token: str = ""
    naukri_client_id: str = ""
    naukri_api_key: str = ""
    greenhouse_boards: List[str] = []
    lever_sites: List[str] = []
    ashby_boards: List[str] = []
    jooble_api_key: str = ""
    job_refresh_interval_hours: int = 6
    job_scheduler_enabled: bool = False
    job_expiry_days: int = 30
    rate_limit_per_minute: int = 240

    # Optional Authorized Application Submission Endpoint (Mode B)
    authorized_apply_api_url: str = ""
    authorized_apply_api_token: str = ""

    @property
    def is_ai_configured(self) -> bool:
        key = (self.openrouter_api_key or "").strip()
        if not key:
            return False
        placeholders = {"your_api_key_here", "your-openrouter-api-key", "sk-or-v1-xxx", "changeme"}
        return key.lower() not in placeholders

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


def _split_csv(raw: str) -> List[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def get_settings() -> Settings:
    """Load settings dynamically so updates to backend/.env take effect immediately without overriding explicit env vars."""
    if ENV_FILE_PATH.exists():
        load_dotenv(ENV_FILE_PATH, override=False)

    raw_origins = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = _split_csv(raw_origins)

    default_db = f"sqlite:///{(BACKEND_DIR / 'careerpilot.db').as_posix()}"
    db_url = os.getenv("DATABASE_URL", default_db).strip() or default_db
    if db_url == "sqlite:///./careerpilot.db":
        db_url = default_db

    try:
        max_mb = int(os.getenv("MAX_UPLOAD_SIZE_MB", "10"))
    except ValueError:
        max_mb = 10

    return Settings(
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
        openrouter_model=os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini").strip() or "openai/gpt-4o-mini",
        openrouter_base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").strip()
        or "https://openrouter.ai/api/v1",
        app_site_url=os.getenv("APP_SITE_URL", "http://localhost:5174").strip(),
        app_title=os.getenv("APP_TITLE", "CareerPilot AI").strip(),
        database_url=db_url,
        max_upload_size_mb=max_mb,
        cors_origins=origins,
        adzuna_app_id=os.getenv("ADZUNA_APP_ID", "").strip(),
        adzuna_api_key=os.getenv("ADZUNA_API_KEY", "").strip(),
        adzuna_country=os.getenv("ADZUNA_COUNTRY", "in").strip() or "in",
        linkedin_partner_client_id=os.getenv("LINKEDIN_PARTNER_CLIENT_ID", "").strip(),
        linkedin_partner_access_token=os.getenv("LINKEDIN_PARTNER_ACCESS_TOKEN", "").strip(),
        naukri_client_id=os.getenv("NAUKRI_CLIENT_ID", "").strip(),
        naukri_api_key=os.getenv("NAUKRI_API_KEY", "").strip(),
        greenhouse_boards=_split_csv(os.getenv("GREENHOUSE_BOARDS", "")),
        lever_sites=_split_csv(os.getenv("LEVER_SITES", "")),
        ashby_boards=_split_csv(os.getenv("ASHBY_BOARDS", "")),
        jooble_api_key=os.getenv("JOOBLE_API_KEY", "").strip(),
        job_refresh_interval_hours=max(1, int(os.getenv("JOB_REFRESH_INTERVAL_HOURS", "6") or "6")),
        job_scheduler_enabled=os.getenv("JOB_SCHEDULER_ENABLED", "false").strip().lower() in {"1", "true", "yes"},
        job_expiry_days=max(3, int(os.getenv("JOB_EXPIRY_DAYS", "30") or "30")),
        rate_limit_per_minute=max(30, int(os.getenv("RATE_LIMIT_PER_MINUTE", "240") or "240")),
        authorized_apply_api_url=os.getenv("AUTHORIZED_APPLY_API_URL", "").strip(),
        authorized_apply_api_token=os.getenv("AUTHORIZED_APPLY_API_TOKEN", "").strip(),
    )
