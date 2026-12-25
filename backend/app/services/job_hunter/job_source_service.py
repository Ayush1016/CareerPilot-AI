from typing import Any, Dict, List, Optional, Tuple
import httpx
from app.config import Settings, get_settings
from app.schemas.job_hunter import JobSourceStatusItem
from app.services.intelligence.source_adapters import (
    AdapterFetchOutcome,
    DEFAULT_GREENHOUSE_BOARDS,
    SourceAdapterError,
    fetch_ashby_jobs,
    fetch_jooble_jobs,
    request_json_with_retry,
)
from app.services.job_hunter.job_normalization_service import (
    ALL_INDIA_TOKENS,
    location_matches_global_country,
    location_matches_india_city,
)
from app.services.job_hunter.taxonomy import (
    is_relevant_tech_role_title,
    is_unrelated_non_tech_title,
)

DEFAULT_INDIA_GREENHOUSE_BOARDS = [slug for slug, _ in DEFAULT_GREENHOUSE_BOARDS]

ADZUNA_COUNTRY_CODES = {
    "India": "in",
    "United States": "us",
    "United Kingdom": "gb",
    "Canada": "ca",
    "Germany": "de",
    "Singapore": "sg",
    "Australia": "au",
}

ADZUNA_CURRENCIES = {
    "in": "INR",
    "us": "USD",
    "gb": "GBP",
    "ca": "CAD",
    "de": "EUR",
    "sg": "SGD",
    "au": "AUD",
}


class JobSourceService:
    """
    Region-aware, relevance-filtered multi-source job integration service.
    Supports Mode A (India Jobs — default) and Mode B (Global Jobs), routing
    backend queries by region, tracking per-source outcomes/retries/rate limits,
    and rejecting unrelated non-engineering categories.
    """

    def get_sources_status(
        self,
        company_boards: Optional[Dict[str, List[str]]] = None,
    ) -> List[JobSourceStatusItem]:
        settings = get_settings()
        active_gh = (
            company_boards.get("greenhouse", [])
            if company_boards is not None
            else list(dict.fromkeys(DEFAULT_INDIA_GREENHOUSE_BOARDS + settings.greenhouse_boards))
        )
        active_lev = (
            company_boards.get("lever", [])
            if company_boards is not None
            else settings.lever_sites
        )
        active_ash = (
            company_boards.get("ashby", [])
            if company_boards is not None
            else settings.ashby_boards
        )

        return [
            JobSourceStatusItem(
                id="greenhouse",
                name="Greenhouse Tech Engineering Boards (India & Global)",
                category="Public ATS Feed",
                connected=bool(active_gh),
                supports_auto_apply=bool(settings.authorized_apply_api_url),
                required_credentials=[],
                status_message=f"Active public ATS JSON API polling {len(active_gh)} configurable engineering board(s).",
            ),
            JobSourceStatusItem(
                id="themuse",
                name="The Muse Engineering Jobs API (India & Global)",
                category="Public Live Feed",
                connected=True,
                supports_auto_apply=False,
                required_credentials=[],
                status_message="Active public REST API supporting Indian city and international country filters.",
            ),
            JobSourceStatusItem(
                id="remotive",
                name="Remotive Software & AI Jobs API",
                category="Public Live Feed",
                connected=True,
                supports_auto_apply=False,
                required_credentials=[],
                status_message="Active public REST API restricted strictly to Software/AI/Data roles (filtered for India/Worldwide eligibility in India mode).",
            ),
            JobSourceStatusItem(
                id="arbeitnow",
                name="Arbeitnow Global Engineering Feed",
                category="Public Live Feed",
                connected=True,
                supports_auto_apply=False,
                required_credentials=[],
                status_message="Active public REST API used for Global/European engineering searches.",
            ),
            JobSourceStatusItem(
                id="lever",
                name="Lever Public Postings API",
                category="Public ATS Feed",
                connected=bool(active_lev),
                supports_auto_apply=bool(settings.authorized_apply_api_url),
                required_credentials=["Optional company board slugs in Settings or LEVER_SITES"],
                status_message=(
                    f"Polling {len(active_lev)} configurable Lever board(s)."
                    if active_lev
                    else "Add Lever company board slugs in Settings → Company Career Boards (or LEVER_SITES in backend/.env)."
                ),
            ),
            JobSourceStatusItem(
                id="ashby",
                name="Ashby Public Job Boards",
                category="Public ATS Feed",
                connected=bool(active_ash),
                supports_auto_apply=False,
                required_credentials=["Optional company board slugs in Settings or ASHBY_BOARDS"],
                status_message=(
                    f"Active public Ashby ATS feed polling {len(active_ash)} configurable board(s)."
                    if active_ash
                    else "Add Ashby company board slugs in Settings → Company Career Boards (or ASHBY_BOARDS in backend/.env)."
                ),
            ),
            JobSourceStatusItem(
                id="jooble",
                name="Jooble Licensed Jobs API",
                category="Authorized Partner API",
                connected=bool(settings.jooble_api_key),
                supports_auto_apply=False,
                required_credentials=["JOOBLE_API_KEY"],
                status_message=(
                    "Configured via Jooble REST API key (country-specific with pagination)."
                    if settings.jooble_api_key
                    else "Missing credentials: set JOOBLE_API_KEY in backend/.env to enable Jooble search."
                ),
            ),
            JobSourceStatusItem(
                id="adzuna",
                name="Adzuna Licensed Jobs API (India & 15+ Countries)",
                category="Authorized Partner API",
                connected=bool(settings.adzuna_app_id and settings.adzuna_api_key),
                supports_auto_apply=False,
                required_credentials=["ADZUNA_APP_ID", "ADZUNA_API_KEY"],
                status_message=(
                    "Configured for India & Global salary-indexed search with pagination."
                    if (settings.adzuna_app_id and settings.adzuna_api_key)
                    else "Missing credentials: set ADZUNA_APP_ID & ADZUNA_API_KEY in backend/.env."
                ),
            ),
            # Priority B — India-focused platforms (no unauthorized scraping)
            JobSourceStatusItem(
                id="naukri",
                name="Naukri Partner Feed Integration (India)",
                category="Authorized Partner API",
                connected=bool(settings.naukri_client_id and settings.naukri_api_key),
                supports_auto_apply=False,
                required_credentials=["NAUKRI_CLIENT_ID", "NAUKRI_API_KEY"],
                status_message=(
                    "Configured via Naukri Partner API."
                    if (settings.naukri_client_id and settings.naukri_api_key)
                    else "Requires Naukri Enterprise/Partner API approval (no scraping). Import any Naukri URL via '+ Add Job URL'."
                ),
            ),
            JobSourceStatusItem(
                id="foundit",
                name="Foundit / Monster India (Partner API)",
                category="Authorized Partner API",
                connected=False,
                supports_auto_apply=False,
                required_credentials=["Enterprise Partner Agreement"],
                status_message="No public self-serve API; requires partner agreement (no scraping). Import URLs manually.",
            ),
            JobSourceStatusItem(
                id="internshala",
                name="Internshala (No Public API)",
                category="Authorized Partner API",
                connected=False,
                supports_auto_apply=False,
                required_credentials=["Official Partner Integration"],
                status_message="No public REST API for third-party aggregation (no scraping). Import URLs manually.",
            ),
            JobSourceStatusItem(
                id="shine",
                name="Shine.com (Partner Feed)",
                category="Authorized Partner API",
                connected=False,
                supports_auto_apply=False,
                required_credentials=["Enterprise Feed Agreement"],
                status_message="No public self-serve API; requires licensed partner feed (no scraping). Import URLs manually.",
            ),
            JobSourceStatusItem(
                id="apna",
                name="Apna (No Public API)",
                category="Authorized Partner API",
                connected=False,
                supports_auto_apply=False,
                required_credentials=["Official Partner Integration"],
                status_message="No public job search API available (no scraping). Import URLs manually.",
            ),
            JobSourceStatusItem(
                id="unstop",
                name="Unstop (No Public API)",
                category="Authorized Partner API",
                connected=False,
                supports_auto_apply=False,
                required_credentials=["Official Partner Integration"],
                status_message="No public REST API for job discovery (no scraping). Import URLs manually.",
            ),
            JobSourceStatusItem(
                id="linkedin",
                name="LinkedIn Jobs Partner Integration",
                category="Authorized Partner API",
                connected=bool(
                    settings.linkedin_partner_client_id and settings.linkedin_partner_access_token
                ),
                supports_auto_apply=False,
                required_credentials=["LINKEDIN_PARTNER_CLIENT_ID", "LINKEDIN_PARTNER_ACCESS_TOKEN"],
                status_message=(
                    "Configured via LinkedIn Partner token."
                    if (settings.linkedin_partner_client_id and settings.linkedin_partner_access_token)
                    else "Requires LinkedIn Talent Solutions Partner credentials (no scraping). Import any LinkedIn URL via '+ Add Job URL'."
                ),
            ),
            JobSourceStatusItem(
                id="manual",
                name="Direct Job URL Importer (Naukri / LinkedIn / Career Portals)",
                category="Manual Import",
                connected=True,
                supports_auto_apply=False,
                required_credentials=[],
                status_message="Always active for importing any India or Global job URL and full JD.",
            ),
        ]

    async def fetch_from_sources(
        self,
        search_titles: List[str],
        resume_skills: List[str],
        search_mode: str = "india",
        country: Optional[str] = None,
        city: Optional[str] = None,
        location_hint: Optional[str] = None,
        requested_sources: Optional[List[str]] = None,
        max_per_source: int = 15,
        company_boards: Optional[Dict[str, List[str]]] = None,
    ) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
        raw_jobs, queried, warnings, _outcomes = await self.fetch_from_sources_detailed(
            search_titles=search_titles,
            resume_skills=resume_skills,
            search_mode=search_mode,
            country=country,
            city=city,
            location_hint=location_hint,
            requested_sources=requested_sources,
            max_per_source=max_per_source,
            company_boards=company_boards,
        )
        return raw_jobs, queried, warnings

    async def fetch_from_sources_detailed(
        self,
        search_titles: List[str],
        resume_skills: List[str],
        search_mode: str = "india",
        country: Optional[str] = None,
        city: Optional[str] = None,
        location_hint: Optional[str] = None,
        requested_sources: Optional[List[str]] = None,
        max_per_source: int = 15,
        company_boards: Optional[Dict[str, List[str]]] = None,
    ) -> Tuple[List[Dict[str, Any]], List[str], List[str], List[AdapterFetchOutcome]]:
        """
        Route backend search requests genuinely according to `search_mode` ('india' vs 'global'),
        selected country/city, and candidate technical profile. Returns structured per-source outcomes
        so partial failures never stop other sources and health metrics are exact.
        """
        settings = get_settings()
        mode = "global" if (search_mode or "").lower() == "global" else "india"
        selected = {s.lower() for s in (requested_sources or []) if s}

        def _want(src_id: str) -> bool:
            return not selected or src_id in selected

        raw_jobs: List[Dict[str, Any]] = []
        queried: List[str] = []
        warnings: List[str] = []
        outcomes: List[AdapterFetchOutcome] = []

        primary_query = search_titles[0] if search_titles else "Software Engineer"
        keywords_lower = {
            k.lower()
            for k in (search_titles + resume_skills[:14])
            if k and len(k.strip()) >= 2
        }

        gh_boards = (
            company_boards.get("greenhouse", [])
            if company_boards is not None
            else list(dict.fromkeys(DEFAULT_INDIA_GREENHOUSE_BOARDS + settings.greenhouse_boards))
        )
        lever_boards = (
            company_boards.get("lever", [])
            if company_boards is not None
            else settings.lever_sites
        )
        ashby_boards = (
            company_boards.get("ashby", [])
            if company_boards is not None
            else settings.ashby_boards
        )

        def _record_error(source_id: str, name: str, exc: Exception) -> None:
            if isinstance(exc, SourceAdapterError):
                outcomes.append(
                    AdapterFetchOutcome(
                        source_id=source_id,
                        name=name,
                        status=exc.status,
                        credential_status=exc.status,
                        rate_limit_status=exc.rate_limit_status,
                        error=str(exc),
                        status_detail=str(exc),
                    )
                )
            else:
                outcomes.append(
                    AdapterFetchOutcome(
                        source_id=source_id,
                        name=name,
                        status="temporarily_unavailable",
                        credential_status="temporarily_unavailable",
                        error=str(exc),
                        status_detail=str(exc),
                    )
                )
            warnings.append(f"{name} feed error: {exc}")

        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            # 1. Public Greenhouse Engineering Boards
            if _want("greenhouse") and gh_boards:
                queried.append("Greenhouse")
                try:
                    gh_jobs, reqs = await self._fetch_greenhouse_regional(
                        client=client,
                        boards=gh_boards,
                        keywords_lower=keywords_lower,
                        mode=mode,
                        country=country,
                        city=city,
                        limit=max_per_source * 2,
                    )
                    raw_jobs.extend(gh_jobs)
                    outcomes.append(
                        AdapterFetchOutcome(
                            source_id="greenhouse",
                            name="Greenhouse",
                            jobs=gh_jobs,
                            requests_made=reqs,
                            status_detail=f"Polled {len(gh_boards[:10])} board(s); fetched {len(gh_jobs)} matching role(s).",
                        )
                    )
                except Exception as exc:
                    _record_error("greenhouse", "Greenhouse", exc)

            # 2. The Muse Public API
            if _want("themuse"):
                queried.append("The Muse")
                try:
                    muse_jobs, reqs = await self._fetch_themuse_regional(
                        client=client,
                        keywords_lower=keywords_lower,
                        mode=mode,
                        country=country,
                        city=city,
                        limit=max_per_source,
                    )
                    raw_jobs.extend(muse_jobs)
                    outcomes.append(
                        AdapterFetchOutcome(
                            source_id="themuse",
                            name="The Muse",
                            jobs=muse_jobs,
                            requests_made=reqs,
                            status_detail=f"Fetched {len(muse_jobs)} matching engineering role(s).",
                        )
                    )
                except Exception as exc:
                    _record_error("themuse", "The Muse", exc)

            # 3. Remotive Tech API
            if _want("remotive") and (mode == "global" or city in {None, "", "All India", "Remote India"}):
                queried.append("Remotive")
                try:
                    rem_jobs, reqs = await self._fetch_remotive_tech(
                        client=client,
                        keywords_lower=keywords_lower,
                        mode=mode,
                        country=country,
                        limit=max_per_source,
                    )
                    raw_jobs.extend(rem_jobs)
                    outcomes.append(
                        AdapterFetchOutcome(
                            source_id="remotive",
                            name="Remotive",
                            jobs=rem_jobs,
                            requests_made=reqs,
                            status_detail=f"Fetched {len(rem_jobs)} remote tech role(s).",
                        )
                    )
                except Exception as exc:
                    _record_error("remotive", "Remotive", exc)

            # 4. Arbeitnow (Global / Europe tech roles)
            if mode == "global" and _want("arbeitnow"):
                queried.append("Arbeitnow")
                try:
                    arb_jobs, reqs = await self._fetch_arbeitnow_tech(
                        client=client,
                        keywords_lower=keywords_lower,
                        country=country,
                        limit=max_per_source,
                    )
                    raw_jobs.extend(arb_jobs)
                    outcomes.append(
                        AdapterFetchOutcome(
                            source_id="arbeitnow",
                            name="Arbeitnow",
                            jobs=arb_jobs,
                            requests_made=reqs,
                            status_detail=f"Fetched {len(arb_jobs)} global engineering role(s).",
                        )
                    )
                except Exception as exc:
                    _record_error("arbeitnow", "Arbeitnow", exc)

            # 5. Lever Public Boards
            if _want("lever") and lever_boards:
                queried.append("Lever")
                try:
                    lev_jobs, reqs = await self._fetch_lever_regional(
                        client=client,
                        sites=lever_boards,
                        keywords_lower=keywords_lower,
                        mode=mode,
                        country=country,
                        city=city,
                        limit=max_per_source,
                    )
                    raw_jobs.extend(lev_jobs)
                    outcomes.append(
                        AdapterFetchOutcome(
                            source_id="lever",
                            name="Lever",
                            jobs=lev_jobs,
                            requests_made=reqs,
                            status_detail=f"Polled {len(lever_boards[:10])} Lever board(s); fetched {len(lev_jobs)} role(s).",
                        )
                    )
                except Exception as exc:
                    _record_error("lever", "Lever", exc)

            # 6. Ashby Public ATS Boards
            if _want("ashby") and ashby_boards:
                queried.append("Ashby")
                try:
                    ash_jobs, reqs = await fetch_ashby_jobs(
                        client=client,
                        boards=ashby_boards,
                        keywords_lower=keywords_lower,
                        mode=mode,
                        country=country,
                        city=city,
                        limit=max_per_source,
                    )
                    raw_jobs.extend(ash_jobs)
                    outcomes.append(
                        AdapterFetchOutcome(
                            source_id="ashby",
                            name="Ashby",
                            jobs=ash_jobs,
                            requests_made=reqs,
                            status_detail=f"Polled {len(ashby_boards[:10])} Ashby board(s); fetched {len(ash_jobs)} role(s).",
                        )
                    )
                except Exception as exc:
                    _record_error("ashby", "Ashby", exc)

            # 7. Jooble Licensed API
            if _want("jooble") and settings.jooble_api_key:
                queried.append("Jooble")
                j_loc = (
                    city if (mode == "india" and city and city not in {"All India", "Remote India"})
                    else ("India" if mode == "india" else (country or "Remote"))
                )
                try:
                    j_jobs, reqs = await fetch_jooble_jobs(
                        client=client,
                        api_key=settings.jooble_api_key,
                        query=primary_query,
                        location=j_loc,
                        limit=max_per_source,
                    )
                    raw_jobs.extend(j_jobs)
                    outcomes.append(
                        AdapterFetchOutcome(
                            source_id="jooble",
                            name="Jooble",
                            jobs=j_jobs,
                            requests_made=reqs,
                            status_detail=f"Fetched {len(j_jobs)} role(s) for '{j_loc}'.",
                        )
                    )
                except Exception as exc:
                    _record_error("jooble", "Jooble", exc)

            # 8. Adzuna Licensed API
            if _want("adzuna") and settings.adzuna_app_id and settings.adzuna_api_key:
                queried.append("Adzuna")
                adz_cc = (
                    "in"
                    if mode == "india"
                    else ADZUNA_COUNTRY_CODES.get(country or "United States", "us")
                )
                where_param = (
                    city
                    if (mode == "india" and city and city not in {"All India", "Remote India"})
                    else location_hint
                )
                try:
                    adz_jobs, reqs = await self._fetch_adzuna(
                        client, settings, adz_cc, primary_query, where_param, max_per_source
                    )
                    raw_jobs.extend(adz_jobs)
                    outcomes.append(
                        AdapterFetchOutcome(
                            source_id="adzuna",
                            name="Adzuna",
                            jobs=adz_jobs,
                            requests_made=reqs,
                            status_detail=f"Fetched {len(adz_jobs)} role(s) in market '{adz_cc.upper()}'.",
                        )
                    )
                except Exception as exc:
                    _record_error("adzuna", "Adzuna", exc)

        return raw_jobs, queried, warnings, outcomes

    async def _fetch_greenhouse_regional(
        self,
        client: httpx.AsyncClient,
        boards: List[str],
        keywords_lower: set[str],
        mode: str,
        country: Optional[str],
        city: Optional[str],
        limit: int,
    ) -> Tuple[List[Dict[str, Any]], int]:
        candidates: List[Tuple[int, str, Dict[str, Any]]] = []
        requests_made = 0

        for slug in boards[:10]:
            try:
                data, reqs = await request_json_with_retry(
                    client,
                    "GET",
                    f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
                    max_retries=1,
                )
                requests_made += reqs
            except SourceAdapterError as exc:
                if exc.status in ("access_denied", "rate_limited"):
                    raise
                requests_made += 1
                continue

            if not isinstance(data, dict):
                continue
            jobs = data.get("jobs") or []
            for j in jobs:
                if not isinstance(j, dict):
                    continue
                title = j.get("title") or ""
                if not is_relevant_tech_role_title(title):
                    continue

                loc_name = (j.get("location") or {}).get("name") or "Unspecified"
                is_remote = "remote" in loc_name.lower()
                work_mode = "Remote" if is_remote else "On-site"

                if mode == "india":
                    if not any(tok in loc_name.lower() for tok in ALL_INDIA_TOKENS):
                        continue
                    if city and city not in {"All India", ""}:
                        if not location_matches_india_city(loc_name, work_mode, city):
                            continue
                else:
                    if not location_matches_global_country(loc_name, country, city):
                        continue

                title_low = title.lower()
                hits = sum(2 for kw in keywords_lower if kw in title_low)
                candidates.append((hits, slug, j))

        candidates.sort(key=lambda item: item[0], reverse=True)
        selected = candidates[:limit]

        results: List[Dict[str, Any]] = []
        for _hits, slug, j in selected:
            jid = j.get("id")
            full_desc = j.get("title") or ""
            try:
                detail_data, reqs = await request_json_with_retry(
                    client,
                    "GET",
                    f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{jid}",
                    max_retries=1,
                )
                requests_made += reqs
                if isinstance(detail_data, dict):
                    full_desc = detail_data.get("content") or full_desc
            except Exception:
                requests_made += 1

            loc_name = (j.get("location") or {}).get("name") or "Unspecified"
            results.append(
                {
                    "external_id": f"{slug}-{jid}",
                    "title": j.get("title"),
                    "company_name": slug.replace("-", " ").title(),
                    "location": loc_name,
                    "employment_type": "Full-time",
                    "description": full_desc,
                    "job_url": j.get("absolute_url") or "",
                    "platform": "Greenhouse",
                    "posted_at": j.get("updated_at"),
                }
            )
        return results, requests_made

    async def _fetch_themuse_regional(
        self,
        client: httpx.AsyncClient,
        keywords_lower: set[str],
        mode: str,
        country: Optional[str],
        city: Optional[str],
        limit: int,
    ) -> Tuple[List[Dict[str, Any]], int]:
        params: List[Tuple[str, Any]] = [("category", "Software Engineering"), ("page", 1)]

        if mode == "india":
            city_to_muse = {
                "Bangalore": ["Bengaluru, India", "Bangalore, India"],
                "Hyderabad": ["Hyderabad, India"],
                "Mumbai": ["Mumbai, India"],
                "Pune": ["Pune, India"],
                "Chennai": ["Chennai, India"],
                "Noida": ["Noida, India", "New Delhi, India"],
                "Greater Noida": ["Noida, India", "New Delhi, India"],
                "Gurgaon": ["Gurgaon, India", "Gurugram, India"],
                "Delhi NCR": ["New Delhi, India", "Noida, India", "Gurgaon, India"],
            }
            if city and city in city_to_muse:
                for loc_val in city_to_muse[city]:
                    params.append(("location", loc_val))
            else:
                for loc_val in [
                    "Bengaluru, India",
                    "Hyderabad, India",
                    "Pune, India",
                    "Mumbai, India",
                    "Chennai, India",
                    "New Delhi, India",
                    "Gurgaon, India",
                    "Noida, India",
                ]:
                    params.append(("location", loc_val))

        data, requests_made = await request_json_with_retry(
            client, "GET", "https://www.themuse.com/api/public/jobs", params=params
        )
        if not isinstance(data, dict):
            return [], requests_made
        items = data.get("results") or []

        scored: List[Tuple[int, str, Dict[str, Any]]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = item.get("name") or ""
            if not is_relevant_tech_role_title(title):
                continue
            locs = [loc.get("name", "") for loc in (item.get("locations") or []) if loc.get("name")]
            loc_str = ", ".join(locs) if locs else "Unspecified"

            if mode == "india":
                if not any(tok in loc_str.lower() for tok in ALL_INDIA_TOKENS):
                    continue
            else:
                if not location_matches_global_country(loc_str, country, city):
                    continue

            haystack = f"{title} {item.get('contents', '')[:800]}".lower()
            hits = sum(1 for kw in keywords_lower if kw in haystack)
            scored.append((hits, loc_str, item))

        scored.sort(key=lambda t: t[0], reverse=True)
        results: List[Dict[str, Any]] = []
        for _hits, loc_str, item in scored[:limit]:
            company = (item.get("company") or {}).get("name") or "Company"
            refs = item.get("refs") or {}
            results.append(
                {
                    "external_id": str(item.get("id", "")),
                    "title": item.get("name"),
                    "company_name": company,
                    "location": loc_str,
                    "employment_type": "Full-time",
                    "description": item.get("contents") or "",
                    "job_url": refs.get("landing_page") or "",
                    "platform": "The Muse",
                    "posted_at": item.get("publication_date"),
                }
            )
        return results, requests_made

    async def _fetch_remotive_tech(
        self,
        client: httpx.AsyncClient,
        keywords_lower: set[str],
        mode: str,
        country: Optional[str],
        limit: int,
    ) -> Tuple[List[Dict[str, Any]], int]:
        allowed_remotive_categories = {
            "software development",
            "data analysis",
            "ai / ml",
            "devops / sysadmin",
            "qa",
        }
        data, requests_made = await request_json_with_retry(
            client,
            "GET",
            "https://remotive.com/api/remote-jobs",
            params={"category": "software-dev", "limit": 45},
        )
        if not isinstance(data, dict):
            return [], requests_made
        items = data.get("jobs") or []

        scored: List[Tuple[int, Dict[str, Any]]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            cat = str(item.get("category") or "").lower()
            title = str(item.get("title") or "")
            if cat and cat not in allowed_remotive_categories:
                continue
            if not is_relevant_tech_role_title(title):
                continue

            req_loc = str(item.get("candidate_required_location") or "Worldwide")
            low_loc = req_loc.lower()

            if mode == "india":
                india_eligible = any(
                    tok in low_loc for tok in ["india", "worldwide", "anywhere", "apac"]
                ) and not any(
                    excl in low_loc for excl in ["usa only", "us only", "europe only", "uk only"]
                )
                if not india_eligible:
                    continue
            else:
                if not location_matches_global_country(req_loc, country, None):
                    continue

            haystack = f"{title} {' '.join(item.get('tags') or [])} {item.get('description', '')[:700]}".lower()
            hits = sum(2 if kw in title.lower() else 1 for kw in keywords_lower if kw in haystack)
            scored.append((hits, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        results: List[Dict[str, Any]] = []
        for _hits, item in scored[:limit]:
            req_loc = str(item.get("candidate_required_location") or "Worldwide")
            display_loc = (
                "Remote (India Eligible)"
                if (mode == "india" and "india" not in req_loc.lower())
                else req_loc
            )
            results.append(
                {
                    "external_id": str(item.get("id", "")),
                    "title": item.get("title"),
                    "company_name": item.get("company_name"),
                    "location": display_loc,
                    "work_mode": "Remote",
                    "employment_type": item.get("job_type") or "Full-time",
                    "salary_text": item.get("salary") or None,
                    "description": item.get("description") or "",
                    "job_url": item.get("url") or "",
                    "platform": "Remotive",
                    "posted_at": item.get("publication_date"),
                }
            )
        return results, requests_made

    async def _fetch_arbeitnow_tech(
        self,
        client: httpx.AsyncClient,
        keywords_lower: set[str],
        country: Optional[str],
        limit: int,
    ) -> Tuple[List[Dict[str, Any]], int]:
        data, requests_made = await request_json_with_retry(
            client, "GET", "https://www.arbeitnow.com/api/job-board-api"
        )
        if not isinstance(data, dict):
            return [], requests_made
        items = data.get("data") or []
        scored: List[Tuple[int, Dict[str, Any]]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "")
            if not is_relevant_tech_role_title(title) or is_unrelated_non_tech_title(title):
                continue
            loc = item.get("location") or ("Remote" if item.get("remote") else "Germany")
            if not location_matches_global_country(loc, country, None):
                continue
            haystack = f"{title} {' '.join(item.get('tags') or [])}".lower()
            hits = sum(1 for kw in keywords_lower if kw in haystack)
            scored.append((hits, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        results: List[Dict[str, Any]] = []
        for _hits, item in scored[:limit]:
            results.append(
                {
                    "external_id": str(item.get("slug", "")),
                    "title": item.get("title"),
                    "company_name": item.get("company_name"),
                    "location": item.get("location") or ("Remote" if item.get("remote") else "Germany"),
                    "remote_hint": bool(item.get("remote")),
                    "employment_type": ", ".join(item.get("job_types") or ["Full-time"]),
                    "description": item.get("description") or "",
                    "job_url": item.get("url") or "",
                    "platform": "Arbeitnow",
                    "posted_at": item.get("created_at"),
                }
            )
        return results, requests_made

    async def _fetch_lever_regional(
        self,
        client: httpx.AsyncClient,
        sites: List[str],
        keywords_lower: set[str],
        mode: str,
        country: Optional[str],
        city: Optional[str],
        limit: int,
    ) -> Tuple[List[Dict[str, Any]], int]:
        results: List[Dict[str, Any]] = []
        requests_made = 0
        for site in sites[:10]:
            try:
                postings, reqs = await request_json_with_retry(
                    client,
                    "GET",
                    f"https://api.lever.co/v0/postings/{site}",
                    params={"mode": "json"},
                    max_retries=1,
                )
                requests_made += reqs
            except SourceAdapterError as exc:
                if exc.status in ("access_denied", "rate_limited"):
                    raise
                requests_made += 1
                continue

            if not isinstance(postings, list):
                continue
            for p in postings:
                if not isinstance(p, dict):
                    continue
                title = str(p.get("text") or "")
                if not is_relevant_tech_role_title(title):
                    continue
                cats = p.get("categories") or {}
                loc = cats.get("location") or "Unspecified"
                wm = "Remote" if "remote" in loc.lower() else "On-site"
                if mode == "india" and not location_matches_india_city(loc, wm, city):
                    continue
                if mode == "global" and not location_matches_global_country(loc, country, city):
                    continue
                if any(kw in title.lower() for kw in keywords_lower) or "engineer" in title.lower():
                    results.append(
                        {
                            "external_id": str(p.get("id", "")),
                            "title": title,
                            "company_name": site.replace("-", " ").title(),
                            "location": loc,
                            "employment_type": cats.get("commitment") or "Full-time",
                            "description": p.get("descriptionPlain") or p.get("description") or "",
                            "job_url": p.get("hostedUrl") or "",
                            "platform": "Lever",
                            "posted_at": p.get("createdAt"),
                        }
                    )
                if len(results) >= limit:
                    return results[:limit], requests_made
        return results[:limit], requests_made

    async def _fetch_adzuna(
        self,
        client: httpx.AsyncClient,
        settings: Settings,
        country_code: str,
        query: str,
        where_param: Optional[str],
        limit: int,
        max_pages: int = 2,
    ) -> Tuple[List[Dict[str, Any]], int]:
        results: List[Dict[str, Any]] = []
        requests_made = 0
        currency = ADZUNA_CURRENCIES.get(country_code, "USD")

        for page in range(1, max_pages + 1):
            remaining = max(1, limit - len(results))
            params: Dict[str, Any] = {
                "app_id": settings.adzuna_app_id,
                "app_key": settings.adzuna_api_key,
                "results_per_page": min(remaining, 25),
                "what": query,
                "content-type": "application/json",
            }
            if where_param:
                params["where"] = where_param
            url = f"https://api.adzuna.com/v1/api/jobs/{country_code}/search/{page}"
            data, reqs = await request_json_with_retry(client, "GET", url, params=params, max_retries=1)
            requests_made += reqs
            if not isinstance(data, dict):
                break
            items = data.get("results") or []
            if not items:
                break
            for item in items:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title") or "")
                if is_unrelated_non_tech_title(title):
                    continue
                results.append(
                    {
                        "external_id": str(item.get("id", "")),
                        "title": title,
                        "company_name": (item.get("company") or {}).get("display_name") or "Company",
                        "location": (item.get("location") or {}).get("display_name") or "Unspecified",
                        "employment_type": item.get("contract_time") or "Full-time",
                        "salary_min": item.get("salary_min"),
                        "salary_max": item.get("salary_max"),
                        "salary_currency": currency,
                        "description": item.get("description") or "",
                        "job_url": item.get("redirect_url") or "",
                        "platform": "Adzuna",
                        "posted_at": item.get("created"),
                    }
                )
                if len(results) >= limit:
                    return results, requests_made
            if len(items) < params["results_per_page"]:
                break
        return results, requests_made
