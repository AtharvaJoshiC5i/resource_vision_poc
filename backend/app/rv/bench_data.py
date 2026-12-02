"""Loads the Bench Management rows: from Azure SQL, or synthetic rows when RV_DATA_SOURCE=demo.

Cached for RV_BENCH_CACHE_SECONDS (default 60). A failed load is never cached.
"""

from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from app.rv import bench_rules as rules
from app.rv import bench_sql as sql

Rows = list[dict[str, Any]]


@dataclass
class BenchTables:
    sample: Rows = field(default_factory=list)
    ops: Rows = field(default_factory=list)
    skills: Rows = field(default_factory=list)
    management: Rows = field(default_factory=list)
    directory: Rows = field(default_factory=list)
    blocks: Rows = field(default_factory=list)
    # The ProjectEmployeeSample column used for each discovered field, or None when none was found.
    columns: dict[str, str | None] = field(default_factory=dict)
    # Column names (not values) mentioning bench or date, to report when no start date column is found.
    date_like_columns: list[str] = field(default_factory=list)


def fetch_rows(query: str, parameters: tuple[Any, ...] | None = None) -> Rows:
    """The only way bench code reaches the database: guarded to a single SELECT, run on a read-only connection."""
    from app.database import fetch_read_only  # imported lazily: pyodbc is only needed for a real load
    from app.rv.read_only import assert_read_only

    return fetch_read_only(assert_read_only(query), parameters)


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def _pick(names: list[str], candidates: tuple[str, ...]) -> str | None:
    """The column spelled like a candidate (ignoring case), else one matching apart from punctuation."""
    for same in (str.casefold, _plain):
        for candidate in candidates:
            found = next((name for name in names if same(name) == same(candidate)), None)
            if found:
                return found
    return None


def _pick_bench_start(names: list[str]) -> str | None:
    found = _pick(names, rules.BENCH_START_COLUMNS)
    if found:
        return found
    existing = {_plain(name): name for name in names}
    named = sorted(plain for plain in existing if "bench" in plain and "end" not in plain)
    return next((existing[p] for word in rules.BENCH_START_WORDS for p in named if word in p.replace("bench", "")), None)


def _bracket(column: str | None) -> str:
    return "NULL" if column is None else "[" + column.replace("]", "]]") + "]"


def load_from_database() -> BenchTables:
    found = fetch_rows(sql.TABLE_COLUMNS, (sql.schema(), sql.SAMPLE_TABLE))
    names = [str(r["column_name"]) for r in found]
    columns = {
        "employee_status": _pick(names, rules.STATUS_COLUMNS),
        "bench_start": _pick_bench_start(names),
        "location": _pick(names, rules.LOCATION_COLUMNS),
    }
    query = sql.render(
        sql.PROJECT_SAMPLE,
        status=_bracket(columns["employee_status"]),
        bench_start=_bracket(columns["bench_start"]),
        location=_bracket(columns["location"]),
    )
    return BenchTables(
        sample=fetch_rows(query),
        ops=fetch_rows(sql.render(sql.OPS_DUMP)),
        skills=fetch_rows(sql.render(sql.SKILLS)),
        management=fetch_rows(sql.render(sql.MANAGEMENT)),
        directory=fetch_rows(sql.render(sql.DIRECTORY)),
        blocks=fetch_rows(sql.render(sql.UNRELEASED_BLOCKS)),
        columns=columns,
        date_like_columns=[n for n in names if "bench" in _plain(n) or "date" in _plain(n)],
    )


DEMO_BENCH_STATUSES = (
    "True Bench", "BU Bench", "Long Leave", "Profile Shared with Client", "Internal Projects", "Notice Period",
)


def demo_tables(today: date) -> BenchTables:
    """Made-up people for the demo source. No real names, codes or values."""
    units = ("Analytics", "Cloud", "Data Governance", "Digital")
    practices = ("Data Engineering", "Data Science", "Data Governance", "BI")
    tables = BenchTables(columns={"employee_status": "EmployeeStatus", "bench_start": "Bench Start Date", "location": "Location"})
    for n in range(1, 121):
        code = f"D{n:04d}"
        unit = units[n % len(units)]
        practice = unit if unit == "Data Governance" and n % 8 == 2 else practices[n % len(practices)]
        ops = "NB-BENCH" if n % 5 == 0 else "SUPPORT" if n % 11 == 0 else "BILLABLE" if n % 3 else "NB-OTHER"
        bench = ops == "NB-BENCH"
        tables.sample.append({
            "emp_id": code, "business_unit": unit, "practice": practice, "name": f"Demo Person {n}",
            "total_exp": f"{1 + n % 14}.{n % 10}", "comments": "Synthetic comment" if n % 10 == 0 else None,
            "employee_status": DEMO_BENCH_STATUSES[(n // 5) % len(DEMO_BENCH_STATUSES)] if bench else "Deployed",
            "bench_start": today - timedelta(days=(n * 7) % 170) if bench else None,
            "location": "Onshore" if n % 2 else "Offshore",
        })
        tables.ops.append({"emp_id": code, "ops_status": ops, "practice": practice})
        tables.skills.append({
            "emp_id": code, "primary_skills": "Python, SQL" if n % 2 else "Power BI", "secondary_skills": "Azure",
            "tertiary_skills": None, "other_skills": None,
        })
        tables.directory.append({
            "emp_id": code, "name": f"Demo Person {n}", "residing_location": "Demo City" if n % 4 else None,
            "working_location": "Demo Office",
        })
    for code in ("D0025", "D0045"):
        tables.management.append({
            "emp_id": code, "status": "True Bench", "sub_status": "Available", "remarks": None,
            "updated_at": datetime.combine(today, datetime.min.time()),
        })
    tables.management.append({
        "emp_id": "D0010", "status": "True Bench", "sub_status": "Blocked for Evaluation",
        "remarks": "Synthetic evaluation", "updated_at": datetime.combine(today, datetime.min.time()),
    })
    tables.blocks.append({
        "block_id": 1, "emp_id": "D0010", "business_unit": "Cloud", "lead_id": "D0001", "reason": "Synthetic evaluation",
        "expires_at": today + timedelta(days=3), "created_at": datetime.combine(today, datetime.min.time()),
        "released_at": None,
    })
    return tables


_lock = threading.Lock()
_state: dict[str, Any] = {"tables": None, "checked": 0.0, "source": None}


def clear_cache() -> None:
    _state.update(tables=None, checked=0.0, source=None)


def get_tables(source: str, today: date) -> BenchTables:
    if source == "demo":
        return demo_tables(today)
    ttl = int(os.environ.get("RV_BENCH_CACHE_SECONDS", "60"))
    with _lock:
        if _state["tables"] is None or _state["source"] != source or time.monotonic() - _state["checked"] >= ttl:
            tables = load_from_database()
            _state.update(tables=tables, checked=time.monotonic(), source=source)
        return _state["tables"]
