import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from app.config import get_settings
from app.db.database import init_db
from app.routers import (
    applications,
    ats,
    dashboard,
    improver,
    intelligence,
    interview,
    job_hunter,
    job_match,
    resumes,
    system,
)
from app.services.intelligence.scheduler_service import scheduler_manager


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    scheduler_manager.start()
    try:
        yield
    finally:
        scheduler_manager.stop()


settings = get_settings()

app = FastAPI(
    title="CareerPilot AI API",
    description="AI-Powered Resume Analysis, ATS Screening, Content Improvement, Job Discovery & Matching, Career Intelligence, Interview Prep, Notifications, and Application Tracking.",
    version="2.0.0",
    lifespan=lifespan,
)

# Simple in-memory sliding-window rate limiter protecting local API endpoints
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path in {"/api/health", "/docs", "/openapi.json"}:
        return await call_next(request)
    limit = get_settings().rate_limit_per_minute
    client_ip = request.client.host if request.client else "local"
    now = time.monotonic()
    bucket = _rate_buckets[client_ip]
    while bucket and (now - bucket[0]) > 60.0:
        bucket.popleft()
    if len(bucket) >= limit:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Please wait a moment and try again."},
        )
    bucket.append(now)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(system.router)
app.include_router(dashboard.router)
app.include_router(resumes.router)
app.include_router(ats.router)
app.include_router(improver.router)
app.include_router(job_match.router)
app.include_router(job_hunter.router)
app.include_router(intelligence.router)
app.include_router(interview.router)
app.include_router(applications.router)

# Serve built React SPA when bundled into backend/static (e.g. AWS Lambda HTTPS single-origin deploy)
_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if _STATIC_DIR.is_dir():
    _assets_dir = _STATIC_DIR / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path in {"docs", "openapi.json", "redoc"}:
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        candidate = _STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_STATIC_DIR / "index.html"))
