from fastapi import APIRouter
from app.config import ENV_FILE_PATH, get_settings
from app.schemas.models import ConfigStatusResponse

router = APIRouter(prefix="/api", tags=["System"])


@router.get("/health")
def health_check():
    return {"status": "healthy", "service": "CareerPilot AI Backend"}


@router.get("/config/status", response_model=ConfigStatusResponse)
def get_config_status():
    settings = get_settings()
    db_type = "SQLite" if settings.database_url.startswith("sqlite") else "PostgreSQL / External SQL"

    if settings.is_ai_configured:
        msg = f"OpenRouter AI is configured and active using model '{settings.openrouter_model}'."
    else:
        msg = (
            f"OPENROUTER_API_KEY is missing. Set OPENROUTER_API_KEY in '{ENV_FILE_PATH.name}' "
            "(inside the backend folder) to enable AI analysis, rewriting, matching, and interview coaching."
        )

    return ConfigStatusResponse(
        status="ok",
        ai_configured=settings.is_ai_configured,
        model=settings.openrouter_model,
        base_url=settings.openrouter_base_url,
        database_type=db_type,
        max_upload_size_mb=settings.max_upload_size_mb,
        message=msg,
    )
