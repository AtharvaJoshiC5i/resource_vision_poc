"""Bench page read model, derived from Project Track hours and ZingHR employment.

There is no bench dataset yet, so who is on the bench is derived, not recorded:

  Bench (Ready)    a current employee with no hours this month (no record, or only zero-hour rows).
                   As soon as hours appear for them this month they drop off the bench.
  Future bench     has hours this month, but none in each of the next FUTURE_BENCH_MONTHS months
                   (only months the employee is employed and Project Track has data for count).
  On project       has hours this month and is not future bench.
  Not classified   no valid HR record or employment dates, so employment cannot be established.

Interim estimates, to be replaced by real bench data:

  Bench days       from the 1st of the month after the last month with hours, to today. Project Track
                   hours are monthly. Unknown (None) if no hours were ever recorded.
  Total experience time from the ZingHR joining date to today, so earlier employers are not included.

"This month" is today's calendar month when the loaded data covers it, else the first loaded month.

Fields only a bench dataset can supply (On Hold, Exclude, sub-status, remarks, blocking,
Support and Enablement) are returned as None so the page shows them as unavailable.
When real bench data arrives, a provider replaces ``build_bench`` and fills them in.

Later rule, not implemented (owner decision): only employees whose service category is Delivery
will count as bench. Add it in ``_in_bench_scope`` once that field is available.
"""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Any, Iterable

from app.rv import engine as e
from app.rv import skills as skills_mod
from app.rv.views import month_label

READY = "ready"
FUTURE = "future"
ON_HOLD = "on_hold"
EXCLUDE = "exclude"
STATUS_LABELS = {
    ON_HOLD: "Bench – On Hold",
    READY: "Bench – Ready",
    FUTURE: "Future Bench",
    EXCLUDE: "Bench – Exclude",
}
NOT_RECORDED = "Not recorded"

DEFAULT_FUTURE_BENCH_MONTHS = 2
MAX_FUTURE_BENCH_MONTHS = 12

# (id, label, lowest day, highest day or None for open-ended)
AGING_BUCKETS: tuple[tuple[str, str, int, int | None], ...] = (
    ("0-15", "0–15 days", 0, 15),
    ("16-30", "16–30 days", 16, 30),
    ("31-60", "31–60 days", 31, 60),
    ("60+", "60+ days", 61, None),
)


def future_bench_months() -> int:
    """How many months ahead an employee must have no hours to count as future bench (RV_FUTURE_BENCH_MONTHS)."""
    raw = os.environ.get("RV_FUTURE_BENCH_MONTHS", "").strip()
    try:
        value = int(raw) if raw else DEFAULT_FUTURE_BENCH_MONTHS
    except ValueError:
        value = DEFAULT_FUTURE_BENCH_MONTHS
    return max(1, min(MAX_FUTURE_BENCH_MONTHS, value))


@dataclass
class BenchHistory:
    """Hours before the reporting window, used to estimate how long someone has been on the bench."""

    last_hours_month: dict[str, int]  # employee key -> latest month (YYYYMM) with hours before the window


def history_from_rows(snap: e.Snapshot) -> BenchHistory:
    """For sources that load every Project Track row (demo, azure_raw)."""
    start = snap.window[0]
    last: dict[str, int] = {}
    for r in snap.rows:
        if r.named and r.month is not None and r.month < start and (r.effort or 0) > 0:
            if r.month > last.get(r.employee_key, 0):
                last[r.employee_key] = r.month
    return BenchHistory(last_hours_month=last)


def _history(snap: e.Snapshot) -> BenchHistory | None:
    """The loader attaches ``bench_history`` when it reads history separately (Azure); else derive it."""
    attached = getattr(snap, "bench_history", "missing")
    if attached != "missing":
        return attached  # None means the history query failed: bench days are then unknown
    return history_from_rows(snap)


def _employed(emp: e.Employee, month: int) -> bool:
    if not (emp.hr_matched and emp.dates_valid and emp.joining):
        return False
    return emp.joining <= e.month_end(month) and (emp.exit is None or emp.exit >= e.month_start(month))


def _hours(snap: e.Snapshot, key: str, month: int) -> float:
    """Hours assigned in the month. No record means zero."""
    em = snap.employee_months.get((key, month))
    return em.planned if em else 0.0


def _today() -> date:
    return date.today()


def _last_hours_month(snap: e.Snapshot, history: BenchHistory | None, key: str, earlier: list[int]) -> int | None:
    """Latest month before this one with hours: loaded months first, then the older history."""
    for month in reversed(earlier):
        if _hours(snap, key, month) > e.EPS:
            return month
    return history.last_hours_month.get(key) if history else None


def _experience_years(joining: date | None, today: date) -> float | None:
    if joining is None or joining > today:
        return None
    return round((today - joining).days / 365.25, 1)


def _in_bench_scope(emp: e.Employee) -> bool:
    """Hook for the later rule: bench only when the service category is Delivery. Not applied yet."""
    return True


def _bucket(days: int | None) -> str | None:
    if days is None:
        return None
    for bucket_id, _, low, high in AGING_BUCKETS:
        if days >= low and (high is None or days <= high):
            return bucket_id
    return None


def _skills_for(snapshot: skills_mod.SkillsSnapshot, code: str) -> list[dict[str, str]]:
    return skills_mod.employee_skills(snapshot, code) or []


def build_bench(
    snap: e.Snapshot,
    *,
    skills_snapshot: skills_mod.SkillsSnapshot | None = None,
    window_months: int | None = None,
) -> dict[str, Any]:
    months_ahead = window_months or future_bench_months()
    today = _today()
    this_month = today.year * 100 + today.month
    position = snap.window.index(this_month) if this_month in snap.window else 0
    current = snap.window[position]
    earlier = snap.window[:position]
    ahead = snap.window[position + 1 : position + 1 + months_ahead]
    history = _history(snap)
    skills_snapshot = skills_snapshot if skills_snapshot is not None else skills_mod.get_skills_snapshot()

    counts = Counter()
    unclassified = 0
    people: list[dict[str, Any]] = []
    for emp in snap.employees.values():
        if not (emp.hr_matched and emp.dates_valid):
            record = snap.employee_months.get((emp.key, current))
            if record is not None and record.named_rows:  # assigned this month, employment unknown
                unclassified += 1
            continue
        if not _employed(emp, current) or not _in_bench_scope(emp):
            continue

        hours_now = _hours(snap, emp.key, current)
        status: str | None = None
        free_from: int | None = None
        if hours_now <= e.EPS:
            status = READY
        else:
            employed_ahead = [m for m in ahead if _employed(emp, m)]
            known = [m for m in employed_ahead if m in snap.months_with_data]
            if employed_ahead and len(known) == len(employed_ahead) and all(
                _hours(snap, emp.key, m) <= e.EPS for m in known
            ):
                status = FUTURE
                free_from = known[0]
        counts["total"] += 1
        counts[status or "on_project"] += 1
        if status is None:
            continue

        bench_start: date | None = None
        last_month = _last_hours_month(snap, history, emp.key, earlier) if status == READY else None
        if last_month is not None:
            bench_start = e.month_start(e.add_months(last_month, 1))
        days = max(0, (today - bench_start).days) if bench_start else None

        people.append({
            "key": emp.key,
            "code": emp.code,
            "name": emp.name,
            "location": emp.location,
            "business_unit": emp.business_vertical or NOT_RECORDED,
            "primary_skill": emp.primary_capability or NOT_RECORDED,
            "grade": emp.grade,
            "status": status,
            "status_label": STATUS_LABELS[status],
            "bench_days": days,
            "bench_since": bench_start.isoformat() if bench_start else None,
            "last_hours_month": month_label(last_month) if last_month else None,
            "aging": _bucket(days) if status == READY else None,
            "free_from": month_label(free_from) if free_from else None,
            "hours_this_month": round(hours_now, 2),
            "skills": _skills_for(skills_snapshot, emp.code),
            "total_experience_years": _experience_years(emp.joining, today),
            # Recorded bench fields: not available until a bench dataset exists.
            "sub_status": None,
            "remarks": None,
        })

    people.sort(key=lambda p: (p["status"] != READY, 1 if p["bench_days"] is None else -p["bench_days"], p["name"].casefold()))
    total = counts["total"]
    return {
        "as_of": today.isoformat(),
        "month": current,
        "month_label": month_label(current),
        "future_bench_months": months_ahead,
        "future_window_label": (
            f"{month_label(ahead[0])} to {month_label(ahead[-1])}" if len(ahead) > 1 else month_label(ahead[0])
        ) if ahead else None,
        "history": {"available": history is not None},
        "summary": {
            "total": total,
            "on_project": counts["on_project"],
            "bench": counts[READY],
            "future_bench": counts[FUTURE],
            "support": None,
            "not_classified": unclassified,
        },
        "statuses": [
            {"id": ON_HOLD, "label": STATUS_LABELS[ON_HOLD], "count": None},
            {"id": READY, "label": STATUS_LABELS[READY], "count": counts[READY]},
            {"id": FUTURE, "label": STATUS_LABELS[FUTURE], "count": counts[FUTURE]},
            {"id": EXCLUDE, "label": STATUS_LABELS[EXCLUDE], "count": None},
        ],
        "aging_buckets": [{"id": b, "label": label} for b, label, _, _ in AGING_BUCKETS],
        "people": people,
    }


# --------------------------------------------------------------------------- filtering (export)
def _matches_query(person: dict[str, Any], query: str) -> bool:
    words = query.casefold().split()
    if not words:
        return True
    haystack = " ".join(
        str(v) for v in (
            person["name"], person["code"], person["primary_skill"], person["business_unit"],
            person["location"], person["grade"], *(s["name"] for s in person["skills"]),
        ) if v
    ).casefold()
    return all(w in haystack for w in words)


def filter_people(
    people: Iterable[dict[str, Any]],
    *,
    status: str | None = READY,
    business_units: set[str] | None = None,
    skills: set[str] | None = None,
    aging: set[str] | None = None,
    locations: set[str] | None = None,
    query: str | None = None,
) -> list[dict[str, Any]]:
    """Same rules as the page: values within a filter are OR, filters are AND."""
    out = []
    for p in people:
        if status and p["status"] != status:
            continue
        if business_units and p["business_unit"] not in business_units:
            continue
        if skills and p["primary_skill"] not in skills:
            continue
        if aging and p["aging"] not in aging:
            continue
        if locations and (p["location"] or NOT_RECORDED) not in locations:
            continue
        if query and not _matches_query(p, query):
            continue
        out.append(p)
    return out
