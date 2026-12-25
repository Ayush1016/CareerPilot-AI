"""Regression tests for the data-correctness bugs fixed in the redesign pass."""
from datetime import datetime, timezone

import pytest

from app.services.job_hunter.currency_service import CurrencyExchangeService
from app.services.job_hunter.experience_engine import experience_engine
from app.services.job_hunter.job_normalization_service import (
    classify_location_region,
    location_matches_global_country,
    location_matches_india_city,
)
from app.services.job_hunter.taxonomy import is_relevant_tech_role_title, is_unrelated_non_tech_title
from app.services.resume_scoring_service import resume_scoring_service

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)

TWO_YEAR = """JANE DOE
Pune, India | jane@example.com

EXPERIENCE
Software Engineer | Acme Technologies
Jan 2023 - Dec 2024
- Built backend services using Python and FastAPI.

EDUCATION
B.Tech Computer Science, Some University
2017 - 2021
"""

FIVE_YEAR = """JOHN ROE
Bangalore, India | john@example.com

EXPERIENCE
Senior Engineer | Globex Systems
Jan 2021 - Present
- Designed scalable architectures with Java and Spring Boot.

EDUCATION
B.E. Computer Science
2012 - 2016
"""

NO_DATES = """ALEX
EXPERIENCE
Software Developer | Initech Solutions
- Built internal tools in Java.
- Maintained SQL reports.

EDUCATION
B.Tech 2016 - 2020
"""

OVERLAP = """SAM
EXPERIENCE
Backend Engineer | Alpha Systems
Jan 2022 - Dec 2023
- Built APIs.
Freelance Developer | Self Employed
Jun 2022 - Jun 2023
- Built websites.

EDUCATION
B.Tech 2017 - 2021
"""

FRESHER = """PRIYA
PROFESSIONAL SUMMARY
Backend developer with scalable architectures and 4 years of academic projects.
EDUCATION
Bachelor of Engineering 2021 - 2025
PROJECT
Chat App | Node.js
"""


def calc(text):
    return experience_engine.extract_and_calculate(text, now_dt=NOW)


def test_two_year_resume_is_two_years():
    r = calc(TWO_YEAR)
    assert r["full_time_months"] == 24
    assert r["verification_status"] == "Verified"


def test_five_year_resume_with_current_job():
    r = calc(FIVE_YEAR)
    # Jan 2021 .. Dec 2026 inclusive = 72 months; must be far below the old inflated 9 yrs
    assert 60 <= r["full_time_months"] <= 72
    assert r["total_verified_years"] < 7


def test_missing_dates_not_invented():
    r = calc(NO_DATES)
    assert r["total_verified_months"] == 0
    assert r["verification_status"] == "Experience Not Verified"
    assert r["experience_display"] == "Experience not verified"


def test_overlap_not_double_counted():
    r = calc(OVERLAP)
    assert r["total_verified_months"] == 24  # freelance fully inside the full-time span
    assert r["overlap_months_deducted"] > 0


def test_graduation_and_word_architect_not_counted():
    r = calc(FRESHER)
    assert r["total_verified_months"] == 0
    assert r["seniority_band"] != "5+ Yrs Verified"


def test_internship_separated_from_full_time():
    text = (
        "EXPERIENCE\nSoftware Intern | Foo Labs\nJun 2023 - Aug 2023\n- Built things.\n"
        "EDUCATION\nB.Tech 2019 - 2023\n"
    )
    r = calc(text)
    assert r["full_time_months"] == 0
    assert r["internship_months"] > 0


def test_user_edited_records_recalculate():
    recs = [
        {"company": "A", "designation": "Dev", "employment_type": "Full-time",
         "start_date": "2022-01", "end_date": "2024-01", "is_current": False}
    ]
    r = experience_engine.recalculate_from_records(recs, user_edited=True, now_dt=NOW)
    assert r["full_time_months"] == 24
    assert r["verification_status"] == "User Verified"


def test_different_resumes_get_different_scores_and_identical_are_stable():
    s1 = resume_scoring_service.score_resume(TWO_YEAR)["overall_score"]
    s2 = resume_scoring_service.score_resume(FRESHER)["overall_score"]
    s3 = resume_scoring_service.score_resume(FIVE_YEAR)["overall_score"]
    assert len({s1, s2, s3}) > 1
    assert s1 == resume_scoring_service.score_resume(TWO_YEAR)["overall_score"]
    assert s1 != 85 or s2 != 85 or s3 != 85
    cats = resume_scoring_service.score_resume(TWO_YEAR)["category_scores"]
    assert len(cats) == 8
    assert sum(c["weight_pct"] for c in cats) == 100


def test_unrelated_titles_rejected():
    assert is_unrelated_non_tech_title("Freelance Writer")
    assert is_unrelated_non_tech_title("Account Executive, Commercial")
    assert not is_relevant_tech_role_title("Freelance Writer")
    assert is_relevant_tech_role_title("Senior Backend Engineer")


def test_region_classification_and_filters():
    assert classify_location_region("Bengaluru, India")[1] == "india"
    assert classify_location_region("USA")[0] == "United States"
    assert location_matches_india_city("Noida, India", "On-site", "Noida")
    assert not location_matches_india_city("London, UK", "On-site", "All India")
    assert location_matches_global_country("London, UK", "United Kingdom", None)
    assert not location_matches_global_country("Pune, India", "All Global", None)


def test_inr_salary_lpa_and_monthly():
    svc = CurrencyExchangeService()
    lo, hi, cur, label = svc.parse_and_normalize_salary("₹10-15 LPA", default_currency="INR")
    assert (lo, hi, cur) == (1_000_000.0, 1_500_000.0, "INR")
    assert "LPA" in label
    lo, _, cur, _ = svc.parse_and_normalize_salary("₹50,000/month", default_currency="INR")
    assert lo == 600_000.0 and cur == "INR"


def test_usd_salary_converts_with_real_rate_and_date(monkeypatch):
    svc = CurrencyExchangeService()
    svc._rates_per_usd = {"USD": 1.0, "INR": 90.0}
    svc._rate_date = "2026-12-18"
    svc._provider = "TestProvider"
    svc._fetched_at = 10**12  # treat cache as fresh
    info = svc.build_salary_display(75000, None, "USD", "$75,000", search_mode="global")
    assert info["display_primary"].startswith("$75,000")
    assert info["inr_equivalent_lpa"] == "₹67.5 LPA"
    assert info["fx_date"] == "2026-12-18"


def test_no_rate_means_no_conversion(monkeypatch):
    import httpx

    def _fail_get(*_args, **_kwargs):
        raise httpx.ConnectError("offline test")

    monkeypatch.setattr(httpx, "get", _fail_get)
    svc = CurrencyExchangeService()
    svc._rates_per_usd = {}
    svc._fetched_at = 0.0
    info = svc.build_salary_display(75000, None, "USD", "$75,000", search_mode="global")
    assert info["inr_equivalent_lpa"] is None and info["fx_date"] is None
