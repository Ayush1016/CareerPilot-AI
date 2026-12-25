import html
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from app.services.job_hunter.currency_service import currency_service

INDIA_CITY_ALIASES: Dict[str, List[str]] = {
    "Delhi NCR": ["delhi", "new delhi", "ncr", "noida", "greater noida", "gurgaon", "gurugram", "faridabad", "ghaziabad"],
    "Noida": ["noida", "greater noida", "delhi ncr", "ncr"],
    "Greater Noida": ["greater noida", "noida", "delhi ncr"],
    "Gurgaon": ["gurgaon", "gurugram", "delhi ncr", "ncr"],
    "Bangalore": ["bangalore", "bengaluru"],
    "Mumbai": ["mumbai", "navi mumbai", "thane"],
    "Hyderabad": ["hyderabad", "secunderabad"],
    "Pune": ["pune"],
    "Chennai": ["chennai", "madras"],
}

ALL_INDIA_TOKENS = [
    "india", "bengaluru", "bangalore", "noida", "greater noida", "gurgaon",
    "gurugram", "delhi", "new delhi", "ncr", "mumbai", "navi mumbai",
    "hyderabad", "pune", "chennai", "kolkata", "ahmedabad", "kochi",
    "jaipur", "chandigarh", "mohali", "indore", "coimbatore",
]

GLOBAL_COUNTRY_ALIASES: Dict[str, List[str]] = {
    "United States": ["usa", "united states", "u.s.", "us ", "new york", "san francisco", "seattle", "austin", "boston", "chicago", "california", "texas"],
    "United Kingdom": ["uk", "united kingdom", "london", "manchester", "edinburgh", "england", "britain"],
    "Canada": ["canada", "toronto", "vancouver", "montreal", "ottawa", "calgary"],
    "Germany": ["germany", "berlin", "munich", "münchen", "hamburg", "frankfurt"],
    "UAE": ["uae", "united arab emirates", "dubai", "abu dhabi"],
    "Singapore": ["singapore"],
    "Australia": ["australia", "sydney", "melbourne", "brisbane"],
}


def classify_location_region(location: str) -> Tuple[str, str]:
    """
    Returns (country, region_scope) where region_scope is 'india', 'worldwide_remote', or 'global'.
    """
    low = (location or "").lower()
    if any(re.search(r"\b" + re.escape(tok) + r"\b", low) for tok in ALL_INDIA_TOKENS):
        return "India", "india"

    for country_name, aliases in GLOBAL_COUNTRY_ALIASES.items():
        if any(a in low for a in aliases):
            return country_name, "global"

    if any(w in low for w in ["worldwide", "anywhere", "global", "apac"]):
        if not any(excl in low for excl in ["usa only", "us only", "europe only", "uk only"]):
            return "Worldwide", "worldwide_remote"

    if "europe" in low or "emea" in low:
        return "Europe", "global"

    return "Global", "global"


def location_matches_india_city(location: str, work_mode: str, city: Optional[str]) -> bool:
    low_loc = (location or "").lower()
    country, scope = classify_location_region(location)

    if not city or city in {"All India", "All", ""}:
        return scope in {"india", "worldwide_remote"}

    if city == "Remote India":
        return work_mode == "Remote" and scope in {"india", "worldwide_remote"}

    aliases = INDIA_CITY_ALIASES.get(city, [city.lower()])
    return any(re.search(r"\b" + re.escape(a) + r"\b", low_loc) for a in aliases)


def location_matches_global_country(
    location: str, country_filter: Optional[str], city_filter: Optional[str]
) -> bool:
    low_loc = (location or "").lower()
    detected_country, scope = classify_location_region(location)

    if city_filter and city_filter.strip() and city_filter not in {"All", "All Cities"}:
        if city_filter.strip().lower() not in low_loc:
            return False

    if not country_filter or country_filter in {"All Global", "All", ""}:
        # Exclude strictly domestic India-only listings when user explicitly asks for Global mode
        return scope in {"global", "worldwide_remote"} or ";" in location

    if country_filter == "Worldwide Remote":
        return scope == "worldwide_remote" or "worldwide" in low_loc or "anywhere" in low_loc

    if country_filter == "Other Countries":
        known = set(GLOBAL_COUNTRY_ALIASES.keys()) | {"India"}
        return detected_country not in known

    aliases = GLOBAL_COUNTRY_ALIASES.get(country_filter, [country_filter.lower()])
    return detected_country == country_filter or any(a in low_loc for a in aliases)


class JobNormalizationService:
    """
    Normalizes raw job listings into canonical records with region classification,
    accurate INR/Global currency normalization, and distinct posted vs. discovered dates.
    """

    def strip_html_to_text(self, raw_html: str) -> str:
        if not raw_html:
            return ""
        text = re.sub(r"<br\s*/?>", "\n", raw_html, flags=re.IGNORECASE)
        text = re.sub(r"</(?:p|div|li|h[1-6]|tr|section)>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"<li[^>]*>", "• ", text, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", " ", text)
        text = html.unescape(text)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def detect_platform_from_url(self, job_url: str, default_platform: str = "Manual") -> str:
        if default_platform and default_platform.lower() not in {"manual", "auto", ""}:
            return default_platform
        host = (urlparse(job_url).netloc or "").lower()
        if "linkedin.com" in host:
            return "LinkedIn"
        if "naukri.com" in host:
            return "Naukri"
        if "greenhouse.io" in host:
            return "Greenhouse"
        if "lever.co" in host:
            return "Lever"
        if "remotive.com" in host:
            return "Remotive"
        if "arbeitnow.com" in host:
            return "Arbeitnow"
        if "themuse.com" in host:
            return "The Muse"
        if "adzuna." in host:
            return "Adzuna"
        if "indeed." in host:
            return "Indeed"
        if "wellfound.com" in host or "angel.co" in host:
            return "Wellfound"
        return default_platform or "Manual"

    def infer_work_mode(self, location: str, description: str, remote_hint: Optional[bool] = None) -> str:
        if remote_hint is True:
            return "Remote"
        low_loc = (location or "").lower()
        if "hybrid" in low_loc:
            return "Hybrid"
        if any(tok in low_loc for tok in ["remote", "work from home", "anywhere", "worldwide", "wfh"]):
            return "Remote"
        desc_head = (description or "")[:500].lower()
        if "hybrid" in desc_head:
            return "Hybrid"
        if "100% remote" in desc_head or "fully remote" in desc_head:
            return "Remote"
        return "On-site"

    def normalize_employment_type(self, raw_type: Optional[str]) -> str:
        val = (raw_type or "").lower().replace("_", " ").replace("-", " ")
        if "contract" in val or "freelance" in val:
            return "Contract"
        if "part time" in val or "part" in val:
            return "Part-time"
        if "intern" in val:
            return "Internship"
        return "Full-time"

    def extract_experience_range(self, description: str) -> Tuple[Optional[float], Optional[float]]:
        m_range = re.search(
            r"\b(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\+?\s*years?(?:\s+of)?\s+(?:relevant\s+|professional\s+|industry\s+|software\s+|hands[\-\s]on\s+)?experience",
            description,
            re.IGNORECASE,
        )
        if m_range:
            low, high = float(m_range.group(1)), float(m_range.group(2))
            if low <= high <= 30:
                return low, high

        m_min = re.search(
            r"(?:at\s+least\s+|minimum\s+(?:of\s+)?|min\.?\s+)?\b(\d{1,2})\+?\s*years?(?:\s+of)?\s+(?:relevant\s+|professional\s+|hands[\-\s]on\s+|software\s+|engineering\s+)?experience",
            description,
            re.IGNORECASE,
        )
        if m_min:
            low = float(m_min.group(1))
            if low <= 25:
                return low, None

        return None, None

    def parse_posted_datetime(self, raw_date: Any) -> Optional[datetime]:
        if raw_date is None or raw_date == "":
            return None
        if isinstance(raw_date, datetime):
            return raw_date if raw_date.tzinfo else raw_date.replace(tzinfo=timezone.utc)
        if isinstance(raw_date, (int, float)):
            ts = float(raw_date)
            if ts > 1e12:
                ts /= 1000.0
            try:
                return datetime.fromtimestamp(ts, tz=timezone.utc)
            except Exception:
                return None
        if isinstance(raw_date, str):
            val = raw_date.strip()
            if not val:
                return None
            if val.isdigit():
                return self.parse_posted_datetime(int(val))
            iso_candidate = val.replace("Z", "+00:00")
            try:
                dt = datetime.fromisoformat(iso_candidate)
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            except ValueError:
                for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                    try:
                        return datetime.strptime(val[:19], fmt).replace(tzinfo=timezone.utc)
                    except ValueError:
                        continue
        return None

    def normalize(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        now_utc = datetime.now(timezone.utc)
        description = self.strip_html_to_text(str(raw.get("description") or ""))
        title = str(raw.get("title") or "Software Engineer").strip()[:255]
        company_name = str(raw.get("company_name") or "Unknown Company").strip()[:255]
        location = str(raw.get("location") or "Unspecified").strip()[:255]
        job_url = str(raw.get("job_url") or "").strip()[:700]
        platform = self.detect_platform_from_url(job_url, str(raw.get("platform") or "Manual"))

        country, region_scope = classify_location_region(location)
        if platform == "Naukri":
            country, region_scope = "India", "india"

        work_mode = raw.get("work_mode")
        if work_mode not in {"Remote", "Hybrid", "On-site"}:
            work_mode = self.infer_work_mode(location, description, raw.get("remote_hint"))

        employment_type = self.normalize_employment_type(raw.get("employment_type"))

        exp_min = raw.get("experience_min_years")
        exp_max = raw.get("experience_max_years")
        if exp_min is None and exp_max is None:
            exp_min, exp_max = self.extract_experience_range(description)

        default_cur = "INR" if region_scope == "india" else "USD"
        sal_min, sal_max, sal_cur, sal_text = currency_service.parse_and_normalize_salary(
            raw_salary=raw.get("salary_text"),
            salary_min=raw.get("salary_min"),
            salary_max=raw.get("salary_max"),
            currency=raw.get("salary_currency"),
            default_currency=default_cur,
        )

        posted_at = self.parse_posted_datetime(raw.get("posted_at"))

        return {
            "job_url": job_url,
            "platform": platform,
            "external_id": str(raw["external_id"])[:160] if raw.get("external_id") else None,
            "title": title,
            "company_name": company_name,
            "location": location,
            "country": country,
            "region_scope": region_scope,
            "work_mode": work_mode,
            "employment_type": employment_type,
            "experience_min_years": exp_min,
            "experience_max_years": exp_max,
            "salary_min": sal_min,
            "salary_max": sal_max,
            "salary_currency": sal_cur,
            "salary_text": sal_text,
            "description": description,
            "posted_at": posted_at,
            "discovered_at": now_utc,
        }
