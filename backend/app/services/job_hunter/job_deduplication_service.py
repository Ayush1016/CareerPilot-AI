import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app.db.models import DiscoveredJob, JobSourceAttribution

_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "ref", "refid", "trk", "trackingid", "source", "fbclid", "gclid",
}


class JobDeduplicationService:
    """
    Prevents duplicate job listings across discovery runs and platforms using:
    1. Canonical URL normalization (stripping tracking query parameters)
    2. Deterministic content fingerprint on (company, role title, location)
    3. Multi-source attribution tracking so merged duplicates preserve every provider
    4. Content hash comparison to detect genuine updates vs unchanged re-sightings
    """

    def canonicalize_url(self, url: str) -> str:
        raw = (url or "").strip()
        if not raw:
            return ""
        parsed = urlparse(raw)
        scheme = (parsed.scheme or "https").lower()
        netloc = parsed.netloc.lower()
        path = parsed.path.rstrip("/")
        filtered_qs = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=False)
            if k.lower() not in _TRACKING_PARAMS
        ]
        filtered_qs.sort()
        query = urlencode(filtered_qs)
        return urlunparse((scheme, netloc, path, "", query, ""))[:700]

    def _slug(self, value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", (value or "").lower())

    def compute_dedup_hash(self, normalized_job: Dict[str, Any]) -> str:
        company_slug = self._slug(normalized_job.get("company_name", ""))
        title_slug = self._slug(normalized_job.get("title", ""))
        loc_slug = self._slug(normalized_job.get("location", ""))
        fingerprint = f"{company_slug}|{title_slug}|{loc_slug}"
        if not company_slug or not title_slug:
            fingerprint = self.canonicalize_url(normalized_job.get("job_url", ""))
        return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()

    def compute_content_hash(self, normalized_job: Dict[str, Any]) -> str:
        parts = [
            str(normalized_job.get("title") or "").strip().lower(),
            str(normalized_job.get("description") or "").strip()[:4000].lower(),
            str(normalized_job.get("salary_text") or "").strip().lower(),
            str(normalized_job.get("work_mode") or "").strip().lower(),
            str(normalized_job.get("employment_type") or "").strip().lower(),
        ]
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()

    def find_existing(self, db: Session, canonical_url: str, dedup_hash: str) -> Optional[DiscoveredJob]:
        conditions = [DiscoveredJob.dedup_hash == dedup_hash]
        if canonical_url:
            conditions.append(func.lower(DiscoveredJob.canonical_url) == canonical_url.lower())
        stmt = select(DiscoveredJob).where(or_(*conditions))
        return db.scalars(stmt).first()

    def upsert_source_attribution(
        self,
        db: Session,
        job_id: int,
        platform: str,
        source_url: str,
        external_id: Optional[str] = None,
    ) -> JobSourceAttribution:
        now = datetime.now(timezone.utc)
        plat = (platform or "Unknown").strip()[:80]
        existing = db.scalars(
            select(JobSourceAttribution).where(
                JobSourceAttribution.job_id == job_id,
                func.lower(JobSourceAttribution.platform) == plat.lower(),
            )
        ).first()
        if existing:
            existing.last_seen_at = now
            if source_url and not existing.source_url:
                existing.source_url = source_url[:700]
            if external_id and not existing.external_id:
                existing.external_id = external_id[:160]
            return existing
        row = JobSourceAttribution(
            job_id=job_id,
            platform=plat,
            source_url=(source_url or "")[:700],
            external_id=external_id[:160] if external_id else None,
            first_seen_at=now,
            last_seen_at=now,
        )
        db.add(row)
        return row
