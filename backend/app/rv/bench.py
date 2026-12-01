"""Bench Management read model (pure functions, no I/O).

Workforce overview   Total = distinct employee IDs in ProjectEmployeeSample. DG_OPS_Dump's OPS status
                     classifies them: NB-BENCH, else BILLABLE. Leadership / Sales / Support / Data
                     Governance covers the rest who match a support rule. "Others" is what remains and
                     is worked out on the page.
Non-billable table   Every ID marked NB-BENCH that is also in the project sample. Where the sources
                     hold several values for one person, the most frequent wins; ties go to the first
                     alphabetically.

The values these rules compare against are in bench_rules.py, where assumed ones are marked.
Read-only: saved statuses and blocks are shown, never changed.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from typing import Any, Iterable

from app.rv import bench_rules as rules
from app.rv.bench_data import BenchTables

NOT_RECORDED = "Not recorded"
UNASSIGNED = "Unassigned"
SKILL_LEVELS = (
    ("primary_skills", "Primary"), ("secondary_skills", "Secondary"),
    ("tertiary_skills", "Tertiary"), ("other_skills", "Other"),
)


# --------------------------------------------------------------------------- values
def recorded_value(value: Any) -> str | None:
    """None for blanks and placeholders: text with no letter or digit ("--"), or "Not recorded"."""
    text = clean(value)
    if not text or not re.search(r"[^\W_]", text) or text.casefold() == NOT_RECORDED.casefold():
        return None
    return text


def business_unit_name(value: Any) -> str | None:
    """The unit as shown: known spellings merged, and None for blanks and placeholders."""
    text = recorded_value(value)
    if not text:
        return None
    for pattern, name in rules.BUSINESS_UNIT_ALIASES:
        if re.fullmatch(pattern, text, re.IGNORECASE):
            return name
    return text


def employee_key(value: Any) -> str | None:
    """One join key for the ID columns of every table: trimmed, upper case, 1001.0 -> 1001."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = clean(value)
    return text.upper() if text else None


def clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return None if text == "" or text.lower() == "null" else text


def most_frequent(values: Iterable[Any]) -> str | None:
    counts = Counter(text for text in (clean(v) for v in values) if text)
    if not counts:
        return None
    return min(counts, key=lambda text: (-counts[text], text.casefold(), text))


def _words(value: Any) -> str:
    return " ".join(re.split(r"[\s_\-]+", (clean(value) or "").casefold())).strip()


def _contains(value: Any, words: tuple[str, ...]) -> bool:
    text = _words(value)
    return any(word in text for word in words)


DATE_FORMATS = ("%Y/%m/%d", "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%d %B %Y", "%d-%b-%y", "%b %d %Y", "%B %d %Y")
_NUMERIC_DATE = re.compile(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})")
_TIME_SUFFIX = re.compile(r"[ T]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?\s*([AaPp][Mm])?\s*(Z|[+-]\d{2}:?\d{2})?$")
_EXCEL_DAY_ZERO = date(1899, 12, 30)


def parse_date(value: Any, month_first: bool = False) -> date | None:
    """A stored date, common text forms, yyyymmdd, or a spreadsheet day number.

    ``month_first`` says how to read all-number text such as 03/04/2026.
    """
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = clean(value)
    if not text:
        return None
    text = _TIME_SUFFIX.sub("", text).strip()
    try:
        if re.fullmatch(r"\d{8}", text):
            return datetime.strptime(text, "%Y%m%d").date()
        if re.fullmatch(r"\d{5}(\.\d+)?", text):
            number = int(float(text))
            return _EXCEL_DAY_ZERO + timedelta(days=number) if 30000 <= number <= 60000 else None
        if re.match(r"\d{4}-\d{2}-\d{2}", text):
            return date.fromisoformat(text[:10])
        numeric = _NUMERIC_DATE.fullmatch(text)
        if numeric:
            first, second, year = (int(part) for part in numeric.groups())
            day, month = (second, first) if month_first else (first, second)
            return date(year + 2000 if year < 100 else year, month, day)
    except ValueError:
        return None
    text = text.replace(",", "")
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def reads_month_first(values: Iterable[Any]) -> bool:
    """True when a column's all-number dates only make sense as month/day: some second part is over 12
    and no first part is. Otherwise they are read day first."""
    pairs = [m for m in (_NUMERIC_DATE.match(clean(v) or "") for v in values) if m]
    return any(int(m.group(2)) > 12 for m in pairs) and not any(int(m.group(1)) > 12 for m in pairs)


_YEARS = r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?|y)"
_MONTHS = r"(\d+(?:\.\d+)?)\s*(?:months?|mos?|m)"


def parse_experience(value: Any) -> float | None:
    """Total experience in years from '5.5', '5.5 Yrs', '5 years 6 months' and the like."""
    text = (clean(value) or "").casefold()
    if not text:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        years = float(text)
    else:
        match = re.fullmatch(rf"(?:{_YEARS}\.?)?\s*(?:,|and|&)?\s*(?:{_MONTHS}\.?)?", text)
        if not match or not any(match.groups()):
            return None
        years = float(match.group(1) or 0) + float(match.group(2) or 0) / 12
    return round(years, 1) if 0 <= years <= 60 else None


def weekdays_since(start: date, today: date) -> int:
    """Monday to Friday days after ``start`` up to and including ``today``."""
    if today <= start:
        return 0
    weeks, extra = divmod((today - start).days, 7)
    return weeks * 5 + sum(1 for i in range(1, extra + 1) if (start + timedelta(days=i)).weekday() < 5)


def aging_bucket(days: int | None) -> str | None:
    if days is None:
        return None
    for bucket_id, _, low, high in rules.AGING_BUCKETS:
        if days >= low and (high is None or days <= high):
            return bucket_id
    return None


def _plain(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", (clean(value) or "").casefold())


def _lookup(table: dict[str, tuple[str, ...]]) -> dict[str, str]:
    return {_plain(value): category for category, values in table.items() for value in values}


_SAVED = _lookup(rules.SAVED_STATUS_MAP)
_SOURCE = {_plain(value): shown for value, shown in rules.SOURCE_STATUS_MAP.items()}
_LEGACY_SUB = {_plain(old): new for old, new in rules.LEGACY_TRUE_BENCH_SUB_STATUS.items()}


def bench_status(saved: dict[str, Any], source: Any) -> tuple[str, str | None]:
    """Status and Sub-Status. A saved management record decides both; without one, the source status does."""
    if not saved:
        return _SOURCE.get(_plain(source), (rules.DEFAULT_CATEGORY, None))
    status = _SAVED.get(_plain(saved.get("status")), rules.DEFAULT_CATEGORY)
    sub_status = clean(saved.get("sub_status"))
    if status == rules.TRUE_BENCH:
        sub_status = _LEGACY_SUB.get(_plain(sub_status), sub_status)
    return status, sub_status


def block_is_active(row: dict[str, Any], now: datetime) -> bool:
    """Not released and not expired. A date, or a midnight time, lasts to the end of that day."""
    if row.get("released_at") is not None:
        return False
    expires = row.get("expires_at")
    if expires is None:
        return True
    if isinstance(expires, datetime) and expires.time() != time.min:
        return expires.replace(tzinfo=None) > now
    day = parse_date(expires)
    return day is None or day >= now.date()


# --------------------------------------------------------------------------- grouping
def _group(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        key = employee_key(row.get("emp_id"))
        if key:
            out[key].append(row)
    return out


def classify(tables: BenchTables) -> dict[str, set[str]]:
    """Disjoint groups of project-sample IDs: non_billable, billable and support."""
    sample = _group(tables.sample)
    ops = _group(tables.ops)

    def statuses(key: str) -> set[str]:
        return {(clean(r.get("ops_status")) or "").upper() for r in ops.get(key, [])}

    non_billable = {k for k in sample if rules.OPS_NON_BILLABLE in statuses(k)}
    billable = {k for k in sample if rules.OPS_BILLABLE in statuses(k)} - non_billable

    def is_support(key: str) -> bool:
        rows = sample[key]
        if any(_contains(r.get("ops_status"), rules.OPS_SUPPORT_WORDS) for r in ops.get(key, [])):
            return True
        if any(_contains(r.get("employee_status"), rules.SAMPLE_SUPPORT_WORDS) for r in rows):
            return True
        governance = (rules.DATA_GOVERNANCE,)
        return any(_contains(r.get("business_unit"), governance) for r in rows) and any(
            _contains(r.get("practice"), governance) for r in [*rows, *ops.get(key, [])]
        )

    support = {k for k in sample if k not in non_billable and k not in billable and is_support(k)}
    return {"all": set(sample), "non_billable": non_billable, "billable": billable, "support": support}


def workforce_overview(tables: BenchTables, today: date) -> dict[str, Any]:
    groups = classify(tables)
    return {
        "as_of": today.isoformat(),
        "total_employees": len(groups["all"]),
        "billable": len(groups["billable"]),
        "non_billable": len(groups["non_billable"]),
        "support": len(groups["support"]),
    }


# --------------------------------------------------------------------------- employee table
def _bench_start_warnings(tables: BenchTables, rows: list[dict[str, Any]], today: date, month_first: bool) -> list[str]:
    """Problems with the bench start column as a whole, in column names only."""
    column = tables.columns.get("bench_start")
    if column is None:
        names = ", ".join(tables.date_like_columns) or "none"
        return [
            "No bench start date column was found in the project sample, so bench days are unknown. "
            f"Columns there with bench or date in their name: {names}."
        ]
    if not rows:
        return []
    values = [r.get("bench_start") for r in rows if isinstance(r.get("bench_start"), date) or clean(r.get("bench_start"))]
    if not values:
        return [f"The bench start column [{column}] is empty for every listed employee, so bench days are unknown."]
    future = sum(1 for d in (parse_date(v, month_first) for v in values) if d and d > today)
    return [f"{future} values in [{column}] are later than today and are not counted."] if future else []


def _skills(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for column, level in SKILL_LEVELS:  # a skill listed at two levels keeps the higher one
        for row in rows:
            for part in re.split(r"[,;|\r\n]+", clean(row.get(column)) or ""):
                name = clean(part)
                if name and name.casefold() not in seen:
                    seen.add(name.casefold())
                    out.append({"name": name, "level": level})
    return out


def _latest_saved(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {}
    return max(
        rows,
        key=lambda r: (str(r.get("updated_at") or ""), *(str(r.get(c) or "") for c in ("status", "sub_status", "remarks"))),
    )


def _raw_code(rows: list[dict[str, Any]]) -> str | None:
    return most_frequent(int(v) if isinstance(v, float) and v.is_integer() else v for v in (r.get("emp_id") for r in rows))


def non_billable_employees(tables: BenchTables, now: datetime) -> dict[str, Any]:
    today = now.date()
    groups = classify(tables)
    sample, skills = _group(tables.sample), _group(tables.skills)
    management, directory = _group(tables.management), _group(tables.directory)
    blocks = _group([r for r in tables.blocks if block_is_active(r, now)])

    def directory_value(key: str, column: str) -> str | None:
        return most_frequent(r.get(column) for r in directory.get(key, []))

    month_first = reads_month_first(r.get("bench_start") for r in tables.sample)
    employees: list[dict[str, Any]] = []
    for key in groups["non_billable"]:
        rows = sample[key]

        def from_sample(column: str) -> str | None:
            return most_frequent(r.get(column) for r in rows)

        starts = [d for d in (parse_date(r.get("bench_start"), month_first) for r in rows) if d and d <= today]
        start = max(starts) if starts else None
        days = weekdays_since(start, today) if start else None
        experience = most_frequent(r.get("total_exp") for r in rows)

        saved = _latest_saved(management.get(key, []))
        source_status = from_sample("employee_status")  # the most frequent of the person's rows
        status, sub_status = bench_status(saved, source_status)

        block = None
        if key in blocks:
            row = max(blocks[key], key=lambda r: (str(r.get("created_at") or ""), str(r.get("block_id") or "")))
            lead = employee_key(row.get("lead_id"))
            expires = parse_date(row.get("expires_at"))
            created = parse_date(row.get("created_at"))
            block = {
                "business_unit": clean(row.get("business_unit")),
                "account_lead": (directory_value(lead, "name") or lead) if lead else None,
                "reason": clean(row.get("reason")),
                "expires_on": expires.isoformat() if expires else None,
                "created_on": created.isoformat() if created else None,
            }

        employees.append({
            "key": key,
            "code": _raw_code(directory.get(key, [])) or _raw_code(rows) or key,
            "name": directory_value(key, "name") or from_sample("name") or "(Name not recorded)",
            "location": directory_value(key, "residing_location")
            or directory_value(key, "working_location")
            or from_sample("location"),
            "total_experience_years": parse_experience(experience),
            "business_unit": most_frequent(business_unit_name(r.get("business_unit")) for r in rows) or UNASSIGNED,
            "primary_practice": most_frequent(recorded_value(r.get("practice")) for r in rows) or UNASSIGNED,
            "bench_days": days,
            "bench_since": start.isoformat() if start else None,
            "aging": aging_bucket(days),
            "status": status,
            "recorded_status": clean(saved.get("status")) if saved else source_status,
            "sub_status": sub_status or NOT_RECORDED,
            "remarks": clean(saved.get("remarks")) or from_sample("comments"),
            "status_saved": bool(saved),
            "skills": _skills(skills.get(key, [])),
            "block": block,
            "block_eligible": block is None and status == rules.TRUE_BENCH
            and (sub_status or "").casefold() == rules.AVAILABLE.casefold(),
        })

    # True Bench first, then BU Bench, then NB-Exclude; by name within each.
    employees.sort(key=lambda p: (rules.CATEGORIES.index(p["status"]), p["name"].casefold(), p["key"]))

    warnings = _bench_start_warnings(tables, [r for key in groups["non_billable"] for r in sample[key]], today, month_first)
    if tables.columns.get("employee_status") is None:
        warnings.append(f"No employee status column was found in the project sample, so everyone without a saved record is {rules.DEFAULT_CATEGORY}.")
    return {
        "as_of": today.isoformat(),
        # The cards, counted from the same rows as the table so Non-billable is always its length.
        "overview": {**workforce_overview(tables, today), "non_billable": len(employees)},
        "aging_buckets": [{"id": b, "label": label} for b, label, _, _ in rules.AGING_BUCKETS],
        "total_status": rules.NB_BENCH,
        "statuses": list(rules.CATEGORIES),
        "bench_start_column": tables.columns.get("bench_start"),
        "warnings": warnings,
        "employees": employees,
    }


# --------------------------------------------------------------------------- filtering (export)
def _matches_query(person: dict[str, Any], query: str) -> bool:
    words = query.casefold().split()
    if not words:
        return True
    haystack = " ".join(
        str(v) for v in (
            person["name"], person["code"], person["business_unit"], person["primary_practice"],
            person["location"], person["status"], person["sub_status"], *(s["name"] for s in person["skills"]),
        ) if v
    ).casefold()
    return all(w in haystack for w in words)


def filter_employees(
    people: Iterable[dict[str, Any]],
    *,
    business_units: set[str] | None = None,
    practices: set[str] | None = None,
    aging: set[str] | None = None,
    locations: set[str] | None = None,
    statuses: set[str] | None = None,
    sub_statuses: set[str] | None = None,
    query: str | None = None,
) -> list[dict[str, Any]]:
    """Same rules as the page: values within a filter are OR, filters are AND."""
    out = []
    for p in people:
        if business_units and p["business_unit"] not in business_units:
            continue
        if practices and p["primary_practice"] not in practices:
            continue
        if aging and p["aging"] not in aging:
            continue
        if locations and (p["location"] or NOT_RECORDED) not in locations:
            continue
        if statuses and p["status"] not in statuses:
            continue
        if sub_statuses and p["sub_status"] not in sub_statuses:
            continue
        if query and not _matches_query(p, query):
            continue
        out.append(p)
    return out
