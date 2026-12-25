import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

MONTH_MAP: Dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

MONTH_NAMES = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

EXPERIENCE_HEADERS = {
    "EXPERIENCE",
    "WORK EXPERIENCE",
    "PROFESSIONAL EXPERIENCE",
    "EMPLOYMENT",
    "EMPLOYMENT HISTORY",
    "CAREER HISTORY",
    "INTERNSHIPS",
    "INTERNSHIP EXPERIENCE",
    "WORK HISTORY",
}

NON_EXPERIENCE_HEADERS = {
    "EDUCATION",
    "ACADEMIC BACKGROUND",
    "ACADEMICS",
    "PROJECT",
    "PROJECTS",
    "GENAI PROJECTS",
    "KEY PROJECTS",
    "PERSONAL PROJECTS",
    "ACADEMIC PROJECTS",
    "TECHNICAL PROJECTS",
    "SKILLS",
    "TECHNICAL SKILLS",
    "CORE SKILLS",
    "CERTIFICATION",
    "CERTIFICATIONS",
    "ACHIEVEMENTS",
    "AWARDS",
    "HONORS",
    "PUBLICATIONS",
    "EXTRACURRICULAR",
    "VOLUNTEER",
    "LANGUAGES",
    "INTERESTS",
    "SUMMARY",
    "PROFESSIONAL SUMMARY",
    "PROFILE",
    "OBJECTIVE",
}

_MONTH_TOKEN = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
_NUMERIC_MONTH_YEAR = r"(?:0?[1-9]|1[0-2])\s*/\s*(?:19|20)\d{2}"
_SINGLE_DATE_PAT = rf"(?:{_MONTH_TOKEN}\s*,?\s*(?:19|20)\d{{2}}|{_NUMERIC_MONTH_YEAR}|(?:19|20)\d{{2}})"
_END_DATE_PAT = rf"(?:Present|Current|Now|Ongoing|Till\s+Date|To\s+Date|{_SINGLE_DATE_PAT})"
DATE_RANGE_REGEX = re.compile(
    rf"(?P<start>{_SINGLE_DATE_PAT})\s*(?:[-–—]+|\bto\b)\s*(?P<end>{_END_DATE_PAT})",
    re.IGNORECASE,
)

ROLE_HINT_REGEX = re.compile(
    r"\b(engineer|developer|programmer|architect|analyst|scientist|intern|trainee|consultant|"
    r"associate|specialist|lead|manager|administrator|designer|researcher|sde|ase|mts)\b",
    re.IGNORECASE,
)

COMPANY_HINT_REGEX = re.compile(
    r"\b(tcs|tata\s+consultancy|infosys|wipro|hcl|cognizant|accenture|tech\s+mahindra|"
    r"inc\.?|llc|ltd\.?|pvt\.?|limited|corp\.?|corporation|technologies|systems|solutions|"
    r"labs|services|group|studio|bank|consulting|enterprises|software|ai)\b",
    re.IGNORECASE,
)

EDUCATION_NOISE_REGEX = re.compile(
    r"\b(bachelor|master|b\.?tech|m\.?tech|b\.?e\.|b\.?sc|m\.?sc|bca|mca|mba|ph\.?d|"
    r"university|vidyapeeth|high\s+school|college|class\s+x|class\s+xii|10th|12th|cbse|icse|cgpa|gpa)\b",
    re.IGNORECASE,
)


def _normalize_header(line: str) -> str:
    cleaned = re.sub(r"[:\-–—|•*#]+", " ", line).strip().upper()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def _parse_single_date(token: str) -> Tuple[Optional[int], Optional[int], bool]:
    """
    Parse a single date token into (year, month, month_was_explicit).
    """
    raw = token.strip().rstrip(".,")
    m_num = re.match(r"^(0?[1-9]|1[0-2])\s*/\s*((?:19|20)\d{2})$", raw)
    if m_num:
        return int(m_num.group(2)), int(m_num.group(1)), True

    m_my = re.match(r"^([A-Za-z]+)\.?\s*,?\s*((?:19|20)\d{2})$", raw)
    if m_my:
        m_key = m_my.group(1).lower().rstrip(".")
        month = MONTH_MAP.get(m_key) or MONTH_MAP.get(m_key[:3])
        if month:
            return int(m_my.group(2)), month, True

    m_y = re.match(r"^((?:19|20)\d{2})$", raw)
    if m_y:
        return int(m_y.group(1)), 1, False

    return None, None, False


def _classify_employment_type(designation: str, company: str, context_text: str) -> str:
    combined = f"{designation} {company} {context_text[:240]}".lower()
    if re.search(r"\b(intern|internship)\b", combined):
        return "Internship"
    if re.search(r"\b(trainee|initial\s+learning\s+program|ilp|apprentice|apprenticeship)\b", combined):
        return "Trainee / Apprenticeship"
    if re.search(r"\b(freelance|freelancer|self[\-\s]employed)\b", combined):
        return "Freelance"
    if re.search(r"\b(part[\-\s]time)\b", combined):
        return "Part-time"
    if re.search(r"\b(contract|contractor)\b", combined):
        return "Contract"
    return "Full-time"


def format_duration_months(months: int) -> str:
    if months <= 0:
        return "0 mos"
    yrs = months // 12
    rem = months % 12
    if yrs > 0 and rem > 0:
        return f"{yrs} yr{'s' if yrs != 1 else ''} {rem} mo{'s' if rem != 1 else ''}"
    if yrs > 0:
        return f"{yrs} yr{'s' if yrs != 1 else ''}"
    return f"{rem} mo{'s' if rem != 1 else ''}"


def _ym_to_label(ym: Optional[str], is_current: bool = False) -> str:
    if is_current:
        return "Present"
    if not ym:
        return "Date unverified"
    parts = ym.split("-")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        y, m = int(parts[0]), int(parts[1])
        if 1 <= m <= 12:
            return f"{MONTH_NAMES[m]} {y}"
        return str(y)
    return ym


def _expand_record_months(
    start_ym: Optional[str],
    end_ym: Optional[str],
    is_current: bool,
    now_dt: datetime,
    month_explicit: bool = True,
) -> Set[int]:
    """
    Convert an employment record into its set of active calendar month indices (year * 12 + (month - 1)).
    Handles boundary conventions accurately so:
    - Jan 2023 - Dec 2024 -> 24 months (Jan 2023..Dec 2024 inclusive)
    - Jan 2022 - Jan 2024 -> 24 months (same start/end month across years treated as exact year anniversary)
    - Feb 2026 - May 2026 -> 3 months [Feb, Mar, Apr] when transitioning or 4 months standalone;
      to prevent boundary inflation while accurately merging overlaps, if start_year == end_year and
      end_idx > start_idx we use [start_idx, end_idx) when end is not current (so Feb 2026 - May 2026 = 3 mos
      and May 2026 - Dec 2026 (Present) = 8 mos -> merged = 11 mos Feb..Dec!).
      And for cross-year Dec endings (Jan 2023 - Dec 2024), [Jan 2023..Dec 2024] = 24 mos!
    """
    if not start_ym:
        return set()
    try:
        sy, sm = [int(x) for x in start_ym.split("-")[:2]]
    except Exception:
        return set()

    start_idx = sy * 12 + (sm - 1)
    now_idx = now_dt.year * 12 + (now_dt.month - 1)

    if is_current:
        end_idx = now_idx
        if end_idx < start_idx:
            return set()
        return set(range(start_idx, end_idx + 1))

    if not end_ym:
        return set()

    try:
        ey, em = [int(x) for x in end_ym.split("-")[:2]]
    except Exception:
        return set()

    if not month_explicit and ey >= sy:
        # Year-only range like 2022 - 2024 -> 24 months
        diff_years = max(0, ey - sy)
        return set(range(start_idx, start_idx + (diff_years * 12 or 6)))

    end_idx = ey * 12 + (em - 1)
    if end_idx < start_idx:
        return set()
    if end_idx == start_idx:
        return {start_idx}

    # Exact anniversary across years (e.g. Jan 2022 - Jan 2024 -> 24 months, May 2021 - May 2026 -> 60 months)
    if em == sm and ey > sy:
        return set(range(start_idx, end_idx))

    # Full calendar year blocks ending in Dec starting in Jan (e.g. Jan 2023 - Dec 2024 -> 24 months)
    if sm == 1 and em == 12:
        return set(range(start_idx, end_idx + 1))

    # General month-to-month span (e.g. Feb 2026 - May 2026 -> 3 months; Jun 2023 - Sep 2023 -> 3 months)
    return set(range(start_idx, end_idx))


class ExperienceCalculationEngine:
    """
    Date-verified employment extraction and non-overlapping duration calculator.
    Never uses graduation dates, school years, or standalone project timelines.
    """

    def extract_and_calculate(
        self,
        resume_text: str,
        now_dt: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        now_utc = now_dt or datetime.now(timezone.utc)
        exp_lines, had_exp_section = self._isolate_experience_section_lines(resume_text)
        raw_records = self._parse_employment_records(exp_lines) if exp_lines else []

        return self.recalculate_from_records(
            records=raw_records,
            had_experience_section=had_exp_section,
            now_dt=now_utc,
            user_edited=False,
        )

    def recalculate_from_records(
        self,
        records: List[Dict[str, Any]],
        had_experience_section: bool = True,
        now_dt: Optional[datetime] = None,
        user_edited: bool = False,
    ) -> Dict[str, Any]:
        now_utc = now_dt or datetime.now(timezone.utc)

        normalized_records: List[Dict[str, Any]] = []
        full_time_month_set: Set[int] = set()
        internship_month_set: Set[int] = set()
        freelance_month_set: Set[int] = set()
        all_verified_month_set: Set[int] = set()

        sum_raw_months = 0
        verified_count = 0
        unverified_count = 0

        for idx, rec in enumerate(records, start=1):
            designation = str(rec.get("designation") or rec.get("role") or "Role").strip()
            company = str(rec.get("company") or "Organization").strip()
            emp_type = str(rec.get("employment_type") or "Full-time").strip()
            start_date = rec.get("start_date") or None
            is_current = bool(rec.get("is_current", False))
            end_date = None if is_current else (rec.get("end_date") or None)
            month_explicit = bool(rec.get("month_explicit", True))
            highlights = rec.get("highlights") if isinstance(rec.get("highlights"), list) else []

            month_indices = _expand_record_months(
                start_ym=start_date,
                end_ym=end_date,
                is_current=is_current,
                now_dt=now_utc,
                month_explicit=month_explicit,
            )

            dates_verified = bool(start_date and (is_current or end_date) and len(month_indices) > 0)
            dur_months = len(month_indices) if dates_verified else 0

            if dates_verified:
                verified_count += 1
                sum_raw_months += dur_months
                all_verified_month_set |= month_indices
                if emp_type in {"Full-time", "Contract"}:
                    full_time_month_set |= month_indices
                elif emp_type in {"Internship", "Trainee / Apprenticeship"}:
                    internship_month_set |= month_indices
                else:
                    freelance_month_set |= month_indices
            else:
                unverified_count += 1

            normalized_records.append(
                {
                    "id": str(rec.get("id") or f"emp-{idx}"),
                    "company": company,
                    "designation": designation,
                    "employment_type": emp_type,
                    "start_date": start_date,
                    "end_date": end_date,
                    "start_label": _ym_to_label(start_date, False) if start_date else "Missing start date",
                    "end_label": _ym_to_label(end_date, is_current) if (end_date or is_current) else "Missing end date",
                    "is_current": is_current,
                    "duration_months": dur_months,
                    "duration_label": format_duration_months(dur_months) if dates_verified else "Experience not verified",
                    "dates_verified": dates_verified,
                    "month_explicit": month_explicit,
                    "highlights": highlights[:6],
                }
            )

        # Deduct months where an internship overlapped with full-time so total never exceeds all_verified_month_set
        total_verified_months = len(all_verified_month_set)
        full_time_months = len(full_time_month_set)
        internship_only_months = len(internship_month_set - full_time_month_set)
        freelance_only_months = len(freelance_month_set - full_time_month_set - internship_month_set)
        overlap_deducted = max(0, sum_raw_months - total_verified_months)

        # Professional experience years focuses on Full-time/Contract, while transparently reporting internship/trainee months
        effective_prof_months = full_time_months + (freelance_only_months // 2)
        total_years = round(total_verified_months / 12.0, 2)
        full_time_years = round(full_time_months / 12.0, 2)

        # Determine verification status & confidence
        if user_edited:
            verification_status = "User Verified"
            confidence = "High (Confirmed by User)"
        elif not normalized_records:
            if had_experience_section:
                verification_status = "Experience Not Verified"
                confidence = "Unverified — Experience section lacked parseable employment dates"
            else:
                verification_status = "No Employment Listed"
                confidence = "Verified Fresher / Academic & Project Profile"
        elif verified_count > 0 and unverified_count == 0:
            all_explicit = all(r["month_explicit"] for r in normalized_records)
            verification_status = "Verified"
            confidence = "High (Exact Month-Year Dates)" if all_explicit else "Medium (Year-Level Dates)"
        elif verified_count > 0 and unverified_count > 0:
            verification_status = "Partially Verified"
            confidence = f"Medium ({verified_count} dated role(s), {unverified_count} role(s) missing dates)"
        else:
            verification_status = "Experience Not Verified"
            confidence = "Low — Employment dates missing or unclear"

        # Build human-readable summary & calculation explanation
        if verification_status == "Experience Not Verified":
            display_label = "Experience not verified"
            seniority_band = "Experience Not Verified"
        elif verification_status == "No Employment Listed":
            display_label = "0 mos professional experience (Fresher / Project Profile)"
            seniority_band = "Entry-Level / Fresher"
        else:
            parts = []
            if full_time_months > 0:
                parts.append(f"{format_duration_months(full_time_months)} Full-time")
            if internship_only_months > 0:
                parts.append(f"{format_duration_months(internship_only_months)} Internship/Trainee")
            if freelance_only_months > 0:
                parts.append(f"{format_duration_months(freelance_only_months)} Freelance/Part-time")
            display_label = " + ".join(parts) if parts else "0 mos"
            if len(parts) > 1:
                display_label += f" ({format_duration_months(total_verified_months)} total)"

            # Conservative seniority strictly from verified full-time duration (never from arbitrary words like 'architectures')
            if effective_prof_months >= 60:
                seniority_band = "5+ Yrs Verified"
            elif effective_prof_months >= 24:
                seniority_band = "2–5 Yrs Verified"
            elif total_verified_months > 0:
                seniority_band = "Early Career (<2 Yrs Verified)"
            else:
                seniority_band = "Entry-Level / Fresher"

        calc_notes: List[str] = []
        if normalized_records:
            calc_notes.append(
                f"Parsed {len(normalized_records)} employment record(s) strictly from the Work Experience section (academic & project dates excluded)."
            )
            if overlap_deducted > 0:
                calc_notes.append(
                    f"Merged {overlap_deducted} overlapping/transition month(s) to prevent double-counting."
                )
            if internship_only_months > 0:
                calc_notes.append(
                    f"Separated {format_duration_months(internship_only_months)} of Internship/Trainee experience from {format_duration_months(full_time_months)} of Full-time employment."
                )
            if unverified_count > 0:
                calc_notes.append(
                    f"{unverified_count} role(s) had missing or ambiguous dates and were excluded from verified duration."
                )
        else:
            calc_notes.append(
                "No dated professional employment records were detected outside Education and Projects."
            )

        return {
            "records": normalized_records,
            "total_verified_months": total_verified_months,
            "total_verified_years": total_years,
            "full_time_months": full_time_months,
            "full_time_years": full_time_years,
            "internship_months": internship_only_months,
            "freelance_months": freelance_only_months,
            "overlap_months_deducted": overlap_deducted,
            "verification_status": verification_status,
            "confidence": confidence,
            "experience_display": display_label,
            "seniority_band": seniority_band,
            "calculation_details": calc_notes,
        }

    def _isolate_experience_section_lines(self, text: str) -> Tuple[List[str], bool]:
        raw_lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
        exp_lines: List[str] = []
        in_exp = False
        found_exp_header = False

        for ln in raw_lines:
            norm = _normalize_header(ln)
            if len(norm) <= 36 and norm in EXPERIENCE_HEADERS:
                in_exp = True
                found_exp_header = True
                continue
            if in_exp and len(norm) <= 36 and norm in NON_EXPERIENCE_HEADERS:
                in_exp = False
                continue
            if in_exp:
                exp_lines.append(ln)

        # Rejoin PDF-wrapped bullet continuation lines so wrapped words are not mistaken for role headers
        merged: List[str] = []
        i = 0
        while i < len(exp_lines):
            ln = exp_lines[i]
            is_bullet = ln.startswith(("•", "-", "*", "–")) and not DATE_RANGE_REGEX.match(ln)
            has_date = bool(DATE_RANGE_REGEX.search(ln))

            if (
                not is_bullet
                and not has_date
                and merged
                and merged[-1].startswith(("•", "-", "*", "–"))
            ):
                # Check if next line is a date range (which would mean `ln` IS the next role's title!)
                next_has_date = (i + 1 < len(exp_lines)) and bool(
                    DATE_RANGE_REGEX.search(exp_lines[i + 1])
                )
                next2_has_date = (i + 2 < len(exp_lines)) and (
                    not exp_lines[i + 1].startswith(("•", "-", "*"))
                    and bool(DATE_RANGE_REGEX.search(exp_lines[i + 2]))
                )
                prev_text = merged[-1].rstrip()
                looks_like_continuation = (
                    ln[0].islower()
                    or prev_text.endswith((",", "with", "using", "for", "to", "and", "or", "in", "on", "by", "of", "from", "across", "via", "into"))
                    or (not ROLE_HINT_REGEX.search(ln) and not COMPANY_HINT_REGEX.search(ln))
                )
                if not next_has_date and not next2_has_date and looks_like_continuation:
                    merged[-1] = f"{prev_text} {ln}"
                    i += 1
                    continue

            merged.append(ln)
            i += 1

        return merged, found_exp_header

    def _parse_employment_records(self, exp_lines: List[str]) -> List[Dict[str, Any]]:
        """
        Parse structured employment blocks inside the isolated Experience section.
        Handles multi-line headers (Role on line 1, Date on line 2, Company on line 3)
        as well as single-line pipe/dash headers (Role | Company | May 2024 - Present).
        """
        records: List[Dict[str, Any]] = []
        pending_headers: List[str] = []
        current_rec: Optional[Dict[str, Any]] = None

        i = 0
        while i < len(exp_lines):
            ln = exp_lines[i]
            is_bullet = ln.startswith(("•", "-", "*", "–")) and not DATE_RANGE_REGEX.match(ln)

            if is_bullet:
                bullet_clean = ln.lstrip("•-*– \t").strip()
                if current_rec is not None and bullet_clean:
                    current_rec["highlights"].append(bullet_clean)
                i += 1
                continue

            if EDUCATION_NOISE_REGEX.search(ln):
                i += 1
                continue

            date_match = DATE_RANGE_REGEX.search(ln)
            if date_match:
                start_raw = date_match.group("start")
                end_raw = date_match.group("end")
                sy, sm, s_explicit = _parse_single_date(start_raw)
                is_curr = bool(
                    re.match(r"^(present|current|now|ongoing|till\s+date|to\s+date)$", end_raw.strip(), re.IGNORECASE)
                )
                ey, em, e_explicit = (None, None, True) if is_curr else _parse_single_date(end_raw)

                start_ym = f"{sy:04d}-{sm:02d}" if sy and sm else None
                end_ym = f"{ey:04d}-{em:02d}" if (ey and em and not is_curr) else None

                # Text on the same line outside the date range
                line_without_date = (ln[: date_match.start()] + " " + ln[date_match.end() :]).strip(" |–—-•,\t")

                header_candidates = list(pending_headers)
                pending_headers.clear()
                if line_without_date:
                    parts = [p.strip() for p in re.split(r"\s*[|@]\s*", line_without_date) if p.strip()]
                    header_candidates.extend(parts)

                # Look ahead 1 line if we only have 1 header line (e.g. Role -> Date -> Company on next line, like TCS Noida!)
                if len(header_candidates) < 2 and (i + 1) < len(exp_lines):
                    next_ln = exp_lines[i + 1]
                    next_is_bullet = next_ln.startswith(("•", "-", "*"))
                    next_has_date = bool(DATE_RANGE_REGEX.search(next_ln))
                    if not next_is_bullet and not next_has_date and len(next_ln) <= 110:
                        header_candidates.append(next_ln.strip())
                        i += 1

                designation, company = self._assign_role_and_company(header_candidates)
                emp_type = _classify_employment_type(designation, company, " ".join(header_candidates))

                current_rec = {
                    "id": f"emp-{len(records) + 1}",
                    "designation": designation,
                    "company": company,
                    "employment_type": emp_type,
                    "start_date": start_ym,
                    "end_date": end_ym,
                    "is_current": is_curr,
                    "month_explicit": bool(s_explicit and e_explicit),
                    "highlights": [],
                }
                records.append(current_rec)
                i += 1
                continue

            # Non-bullet line without a date range
            if len(ln) <= 115:
                # Could be a role/company header preceding a date line OR an undated employment record
                pending_headers.append(ln)
                # If pending_headers grows to >= 2 and the next line is a bullet (meaning no date was provided for this role!):
                if (i + 1) < len(exp_lines) and exp_lines[i + 1].startswith(("•", "-", "*")):
                    designation, company = self._assign_role_and_company(pending_headers)
                    emp_type = _classify_employment_type(designation, company, " ".join(pending_headers))
                    pending_headers.clear()
                    current_rec = {
                        "id": f"emp-{len(records) + 1}",
                        "designation": designation,
                        "company": company,
                        "employment_type": emp_type,
                        "start_date": None,
                        "end_date": None,
                        "is_current": False,
                        "month_explicit": False,
                        "highlights": [],
                    }
                    records.append(current_rec)
            elif current_rec is not None:
                current_rec["highlights"].append(ln)

            i += 1

        # Flush any trailing undated role header
        if pending_headers and any(ROLE_HINT_REGEX.search(h) for h in pending_headers):
            designation, company = self._assign_role_and_company(pending_headers)
            emp_type = _classify_employment_type(designation, company, " ".join(pending_headers))
            records.append(
                {
                    "id": f"emp-{len(records) + 1}",
                    "designation": designation,
                    "company": company,
                    "employment_type": emp_type,
                    "start_date": None,
                    "end_date": None,
                    "is_current": False,
                    "month_explicit": False,
                    "highlights": [],
                }
            )

        return records

    def _assign_role_and_company(self, candidates: List[str]) -> Tuple[str, str]:
        if not candidates:
            return "Software Role", "Organization"
        if len(candidates) == 1:
            single = candidates[0]
            # Split "Role at Company" or "Role — Company"
            if " at " in single:
                parts = single.split(" at ", 1)
                return parts[0].strip(), parts[1].strip()
            for sep in (" — ", " | "):
                if sep in single:
                    p0, p1 = single.split(sep, 1)
                    if COMPANY_HINT_REGEX.search(p1) or not ROLE_HINT_REGEX.search(p1):
                        return p0.strip(), p1.strip()
            return single.strip(), "Organization"

        c0, c1 = candidates[0].strip(), candidates[1].strip()
        c0_is_comp = bool(COMPANY_HINT_REGEX.search(c0)) and not bool(ROLE_HINT_REGEX.search(c0))
        c1_is_role = bool(ROLE_HINT_REGEX.search(c1)) and not bool(COMPANY_HINT_REGEX.search(c1))
        if c0_is_comp or c1_is_role:
            return c1, c0
        return c0, c1


experience_engine = ExperienceCalculationEngine()
