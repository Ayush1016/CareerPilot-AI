from typing import Generator
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from app.config import get_settings


class Base(DeclarativeBase):
    pass


_settings = get_settings()
_raw_db_url = _settings.database_url
if _raw_db_url.startswith("postgres://"):
    _raw_db_url = _raw_db_url.replace("postgres://", "postgresql+psycopg://", 1)
elif _raw_db_url.startswith("postgresql://") and "+psycopg" not in _raw_db_url:
    _raw_db_url = _raw_db_url.replace("postgresql://", "postgresql+psycopg://", 1)

_is_sqlite = _raw_db_url.startswith("sqlite")

connect_args = {"check_same_thread": False} if _is_sqlite else {}
engine = create_engine(
    _raw_db_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _upgrade_existing_sqlite_columns() -> None:
    """Safely add newly introduced columns to existing SQLite tables if upgrading in-place."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    migrations = {
        "resumes": {
            "display_name": "VARCHAR(255)",
            "is_active": "INTEGER DEFAULT 0",
            "raw_file_bytes": "BLOB",
        },
        "resume_profiles": {
            "full_time_months": "INTEGER DEFAULT 0",
            "internship_months": "INTEGER DEFAULT 0",
            "total_verified_months": "INTEGER DEFAULT 0",
            "overlap_months_deducted": "INTEGER DEFAULT 0",
            "verification_status": "VARCHAR(80) DEFAULT 'Not Verified'",
            "confidence_label": "VARCHAR(160) DEFAULT 'Unverified'",
            "experience_display": "VARCHAR(200) DEFAULT 'Experience not verified'",
            "employment_records_json": "TEXT DEFAULT '[]'",
            "calculation_details_json": "TEXT DEFAULT '[]'",
            "user_edited_experience": "INTEGER DEFAULT 0",
        },
        "resume_analyses": {
            "category_scores_json": "TEXT DEFAULT '[]'",
        },
        "discovered_jobs": {
            "country": "VARCHAR(80) DEFAULT 'Global'",
            "region_scope": "VARCHAR(40) DEFAULT 'global'",
            "content_hash": "VARCHAR(64)",
            "job_category": "VARCHAR(80) DEFAULT 'Software Engineering'",
            "job_status": "VARCHAR(30) DEFAULT 'active'",
            "scam_risk_level": "VARCHAR(20) DEFAULT 'low'",
            "scam_risk_flags_json": "TEXT DEFAULT '[]'",
            "last_updated_at": "DATETIME",
            "last_verified_at": "DATETIME",
        },
        "discovered_job_evaluations": {
            "location_compatibility": "VARCHAR(200) DEFAULT 'Compatible'",
            "salary_compatibility": "VARCHAR(200) DEFAULT 'Not specified'",
            "score_reasons_json": "TEXT DEFAULT '[]'",
        },
        "job_applications": {
            "platform": "VARCHAR(80) DEFAULT 'Manual'",
            "follow_up_date": "VARCHAR(40)",
            "interview_status": "VARCHAR(80) DEFAULT 'Not Scheduled'",
            "tailored_resume_id": "INTEGER",
            "resume_version_used": "VARCHAR(255)",
            "discovered_job_id": "INTEGER",
            "submission_mode": "VARCHAR(50)",
            "confirmation_id": "VARCHAR(180)",
        },
        "source_health": {
            "credential_status": "VARCHAR(50) DEFAULT 'configured'",
            "status_detail": "TEXT",
            "new_jobs_last_run": "INTEGER DEFAULT 0",
            "updated_jobs_last_run": "INTEGER DEFAULT 0",
            "duplicates_last_run": "INTEGER DEFAULT 0",
            "expired_last_run": "INTEGER DEFAULT 0",
            "rate_limit_status": "VARCHAR(40) DEFAULT 'ok'",
            "requests_used_today": "INTEGER DEFAULT 0",
            "requests_reset_date": "VARCHAR(20)",
        },
    }

    with engine.begin() as conn:
        for table_name, cols in migrations.items():
            if table_name not in tables:
                continue
            existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, col_ddl in cols.items():
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl}"))


def init_db() -> None:
    """Create database tables if they do not exist and ensure columns are current."""
    from app.db import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    if _is_sqlite:
        _upgrade_existing_sqlite_columns()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
