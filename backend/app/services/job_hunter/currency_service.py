import re
import time
from typing import Any, Dict, Optional, Tuple
import httpx

CURRENCY_SYMBOLS: Dict[str, str] = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CAD": "CA$",
    "AUD": "A$",
    "SGD": "S$",
    "AED": "AED ",
}


class CurrencyExchangeService:
    """
    Fetches and caches live foreign exchange rates from official public endpoints
    (Open Exchange Rates / European Central Bank via Frankfurter).
    Never uses hardcoded or invented conversion rates.
    """

    def __init__(self) -> None:
        self._rates_per_usd: Dict[str, float] = {}
        self._rate_date: Optional[str] = None
        self._provider: Optional[str] = None
        self._fetched_at: float = 0.0
        self._ttl_seconds: float = 6 * 3600.0

    def get_rates_snapshot(self) -> Dict[str, Any]:
        now = time.time()
        if not self._rates_per_usd or (now - self._fetched_at) > self._ttl_seconds:
            self._refresh_rates_sync()
        return {
            "available": bool(self._rates_per_usd and "INR" in self._rates_per_usd),
            "base": "USD",
            "rates": dict(self._rates_per_usd),
            "rate_date": self._rate_date,
            "provider": self._provider,
        }

    def _refresh_rates_sync(self) -> None:
        # Primary: Open Exchange Rates public endpoint (includes INR, AED, SGD, USD, EUR, GBP, CAD, AUD)
        try:
            with httpx.Client(timeout=6.0) as client:
                r = client.get("https://open.er-api.com/v6/latest/USD")
                if r.status_code == 200:
                    data = r.json()
                    rates = data.get("rates") or {}
                    if "INR" in rates:
                        self._rates_per_usd = {k: float(v) for k, v in rates.items() if isinstance(v, (int, float))}
                        self._rates_per_usd["USD"] = 1.0
                        raw_utc = str(data.get("time_last_update_utc") or "")
                        self._rate_date = raw_utc[:16].strip(" ,") if raw_utc else "Live"
                        self._provider = "Open Exchange Rates"
                        self._fetched_at = time.time()
                        return
        except Exception:
            pass

        # Fallback: Frankfurter (European Central Bank official reference rates)
        try:
            with httpx.Client(timeout=6.0) as client:
                r = client.get("https://api.frankfurter.dev/v1/latest?base=USD")
                if r.status_code == 200:
                    data = r.json()
                    rates = data.get("rates") or {}
                    if "INR" in rates:
                        self._rates_per_usd = {k: float(v) for k, v in rates.items() if isinstance(v, (int, float))}
                        self._rates_per_usd["USD"] = 1.0
                        self._rate_date = str(data.get("date") or "Live")
                        self._provider = "ECB (Frankfurter)"
                        self._fetched_at = time.time()
        except Exception:
            pass

    def convert_amount(self, amount: float, from_currency: str, to_currency: str) -> Optional[float]:
        from_c = (from_currency or "USD").upper()
        to_c = (to_currency or "INR").upper()
        if from_c == to_c:
            return amount

        snap = self.get_rates_snapshot()
        rates = snap["rates"]
        if not snap["available"] or from_c not in rates or to_c not in rates:
            return None

        usd_amount = amount / rates[from_c]
        return usd_amount * rates[to_c]

    def format_inr_lpa(self, min_inr_annual: Optional[float], max_inr_annual: Optional[float]) -> str:
        def _to_lpa(val: float) -> str:
            lpa = val / 100000.0
            return f"{lpa:.1f}".rstrip("0").rstrip(".")

        if min_inr_annual and max_inr_annual and max_inr_annual > min_inr_annual:
            return f"₹{_to_lpa(min_inr_annual)}–{_to_lpa(max_inr_annual)} LPA"
        val = min_inr_annual or max_inr_annual
        if val:
            return f"₹{_to_lpa(val)} LPA"
        return "Salary not disclosed"

    def parse_and_normalize_salary(
        self,
        raw_salary: Optional[str],
        salary_min: Optional[float] = None,
        salary_max: Optional[float] = None,
        currency: Optional[str] = None,
        default_currency: str = "USD",
    ) -> Tuple[Optional[float], Optional[float], Optional[str], Optional[str]]:
        """
        Parse heterogeneous salary strings (INR LPA, monthly, hourly, USD/EUR/GBP/AED k-notation)
        into annualized (salary_min, salary_max, currency, clean_label).
        """
        if salary_min is not None or salary_max is not None:
            cur = (currency or default_currency).upper()
            if cur == "INR":
                label = raw_salary.strip()[:155] if raw_salary else self.format_inr_lpa(salary_min, salary_max)
            else:
                sym = CURRENCY_SYMBOLS.get(cur, f"{cur} ")
                if salary_min and salary_max:
                    label = f"{sym}{int(salary_min):,}–{sym}{int(salary_max):,}/year"
                else:
                    v = salary_min or salary_max or 0
                    label = f"{sym}{int(v):,}/year"
            return salary_min, salary_max, cur, label

        if not raw_salary or not raw_salary.strip():
            return None, None, None, None

        clean = raw_salary.strip()[:155]
        low = clean.lower()

        # Detect currency
        if "₹" in clean or "inr" in low or "lpa" in low or "lakh" in low or "lac" in low or "rs." in low:
            cur = "INR"
        elif "€" in clean or "eur" in low:
            cur = "EUR"
        elif "£" in clean or "gbp" in low:
            cur = "GBP"
        elif "aed" in low or "dirham" in low:
            cur = "AED"
        elif "sgd" in low or "s$" in low:
            cur = "SGD"
        elif "cad" in low or "ca$" in low:
            cur = "CAD"
        elif "aud" in low or "a$" in low:
            cur = "AUD"
        elif "$" in clean or "usd" in low:
            cur = "USD"
        else:
            cur = default_currency.upper()

        is_lpa = any(tok in low for tok in ["lpa", "lakh", "lac"])
        is_monthly = any(tok in low for tok in ["/month", "per month", "/mo", "monthly", "p.m"])
        is_hourly = any(tok in low for tok in ["/hour", "per hour", "/hr", "hourly"])

        # Normalize European comma decimal e.g. "$35,3k" -> "$35.3k"
        normalized_nums_str = re.sub(r"(\d+),(\d)\s*([kK])", r"\1.\2\3", clean)
        nums = re.findall(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*([kK])?", normalized_nums_str)

        parsed_vals = []
        for num_s, k_flag in nums[:2]:
            try:
                v = float(num_s.replace(",", ""))
                if is_lpa:
                    v *= 100000.0
                elif k_flag:
                    v *= 1000.0
                if is_monthly:
                    v *= 12.0
                elif is_hourly:
                    v *= 2080.0
                parsed_vals.append(v)
            except ValueError:
                continue

        if not parsed_vals:
            return None, None, cur, clean

        s_min = min(parsed_vals)
        s_max = max(parsed_vals) if len(parsed_vals) > 1 else None

        if cur == "INR":
            formatted_clean = self.format_inr_lpa(s_min, s_max)
            if is_monthly:
                formatted_clean = f"{clean} ({formatted_clean})"
            return s_min, s_max, "INR", formatted_clean

        return s_min, s_max, cur, clean

    def build_salary_display(
        self,
        salary_min: Optional[float],
        salary_max: Optional[float],
        salary_currency: Optional[str],
        salary_text: Optional[str],
        search_mode: str = "india",
        preferred_currency: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Return structured salary presentation for both India and Global modes,
        including verified live INR LPA equivalent and conversion date when applicable.
        """
        if salary_min is None and salary_max is None and not salary_text:
            return {
                "display_primary": "Salary not disclosed",
                "display_secondary": None,
                "inr_equivalent_lpa": None,
                "annual_inr_min": None,
                "annual_inr_max": None,
                "fx_date": None,
                "fx_provider": None,
            }

        cur = (salary_currency or ("INR" if search_mode == "india" else "USD")).upper()
        snap = self.get_rates_snapshot()

        if cur == "INR":
            lpa_str = (
                self.format_inr_lpa(salary_min, salary_max)
                if (salary_min or salary_max)
                else (salary_text or "Salary not disclosed")
            )
            secondary = None
            if preferred_currency and preferred_currency.upper() not in {"INR", "ORIGINAL"} and salary_min:
                conv_min = self.convert_amount(salary_min, "INR", preferred_currency)
                conv_max = self.convert_amount(salary_max, "INR", preferred_currency) if salary_max else None
                if conv_min is not None:
                    sym = CURRENCY_SYMBOLS.get(preferred_currency.upper(), f"{preferred_currency.upper()} ")
                    if conv_max:
                        secondary = f"approx. {sym}{int(conv_min):,}–{sym}{int(conv_max):,}/yr (FX {snap['rate_date']})"
                    else:
                        secondary = f"approx. {sym}{int(conv_min):,}/yr (FX {snap['rate_date']})"
            return {
                "display_primary": lpa_str,
                "display_secondary": secondary,
                "inr_equivalent_lpa": lpa_str,
                "annual_inr_min": salary_min,
                "annual_inr_max": salary_max,
                "fx_date": snap["rate_date"] if secondary else None,
                "fx_provider": snap["provider"] if secondary else None,
            }

        # Non-INR original salary (e.g., USD, EUR, GBP, AED, SGD, CAD, AUD)
        sym = CURRENCY_SYMBOLS.get(cur, f"{cur} ")
        if salary_min and salary_max and salary_max > salary_min:
            orig_str = f"{sym}{int(salary_min):,}–{sym}{int(salary_max):,}/year"
        elif salary_min or salary_max:
            v = salary_min or salary_max or 0
            orig_str = f"{sym}{int(v):,}/year"
        else:
            orig_str = salary_text or "Salary not disclosed"

        inr_min = self.convert_amount(salary_min, cur, "INR") if salary_min else None
        inr_max = self.convert_amount(salary_max, cur, "INR") if salary_max else None
        inr_lpa_str = (
            self.format_inr_lpa(inr_min, inr_max) if (inr_min or inr_max) else None
        )

        secondary_str = None
        if inr_lpa_str and snap["available"]:
            secondary_str = f"approx. {inr_lpa_str} • FX {snap['rate_date']}"

        # If user explicitly chose INR as display currency, promote INR LPA while keeping original visible
        if preferred_currency and preferred_currency.upper() == "INR" and inr_lpa_str:
            return {
                "display_primary": f"{inr_lpa_str} ({orig_str})",
                "display_secondary": f"Converted via {snap['provider']} ({snap['rate_date']})",
                "inr_equivalent_lpa": inr_lpa_str,
                "annual_inr_min": inr_min,
                "annual_inr_max": inr_max,
                "fx_date": snap["rate_date"],
                "fx_provider": snap["provider"],
            }

        return {
            "display_primary": orig_str,
            "display_secondary": secondary_str,
            "inr_equivalent_lpa": inr_lpa_str,
            "annual_inr_min": inr_min,
            "annual_inr_max": inr_max,
            "fx_date": snap["rate_date"] if inr_lpa_str else None,
            "fx_provider": snap["provider"] if inr_lpa_str else None,
        }


currency_service = CurrencyExchangeService()
