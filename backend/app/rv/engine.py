"""Resource Vision calculation engine (pure functions, no I/O).

Implements docs/CALCULATION_SPEC.md. Input is plain dict rows produced by the
queries in ``sql.py`` (or by ``demo_data.py``), so everything here is unit tested
without a database.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

CAPACITY_HOURS = 176.0
WINDOW_MONTHS = 19
EPS = 1e-6

# Availability statuses
FULLY_AVAILABLE = "Fully Available"
PARTIALLY_AVAILABLE = "Partially Available"
FULLY_COMMITTED = "Fully Committed"
OVER_ALLOCATED = "Over-allocated"
STATUSES = (FULLY_AVAILABLE, PARTIALLY_AVAILABLE, FULLY_COMMITTED, OVER_ALLOCATED)

# Contract categories
FTE_BASED = "FTE-Based"
PROGRAM_BASED = "Program-Based"
NOT_SPECIFIED = "Contract Not Specified"
CONTRACT_CATEGORIES = (FTE_BASED, PROGRAM_BASED, NOT_SPECIFIED)
NO_CONTRACT = ""  # a month with nothing assigned

NOT_AVAILABLE = "Not available"
NO_SUB_PROJECT = "(No sub-project)"

# Row statuses
VALID = "valid"
PLACEHOLDER = "placeholder"
UNTAGGED = "untagged"


# --------------------------------------------------------------------------- months
def month_int(value: date) -> int:
    return value.year * 100 + value.month


def month_start(key: int) -> date:
    return date(key // 100, key % 100, 1)


def month_end(key: int) -> date:
    nxt = add_months(key, 1)
    return month_start(nxt) - timedelta(days=1)


def add_months(key: int, count: int) -> int:
    index = (key // 100) * 12 + (key % 100 - 1) + count
    return (index // 12) * 100 + index % 12 + 1


def build_window(today: date, months: int = WINDOW_MONTHS) -> list[int]:
    first = month_int(today)
    return [add_months(first, i) for i in range(months)]


# --------------------------------------------------------------------------- text helpers
def _blank_null(value: Any) -> str | None:
    """Catalog rule: the literal text 'null' counts as blank."""
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.lower() == "null":
        return None
    return text


def contract_class(contract_type: str | None) -> str:
    text = (contract_type or "").lower()
    for dash in (chr(0x2013), chr(0x2014)):  # en and em dashes that appear in the source text
        text = text.replace(dash, "-")
    text = text.replace(" ", "").replace(" ", "")
    if text == "t&m-fte":
        return "FTE"
    if text in ("t&m-hrs", "output-effortbased", "output-fixedspread"):
        return "Program"
    return "Unclassified"


def contract_category_of(classes: set[str]) -> str:
    if "FTE" in classes:
        return FTE_BASED
    if "Program" in classes:
        return PROGRAM_BASED
    return NOT_SPECIFIED


def sub_project_label(value: Any) -> str:
    text = _blank_null(value)
    return text if text is not None else NO_SUB_PROJECT


def display_status(raw: str | None) -> str:
    """'in_approval' -> 'In Approval'."""
    text = _blank_null(raw)
    if text is None:
        return NOT_AVAILABLE
    return " ".join(part.capitalize() for part in text.replace("_", " ").split())


# --------------------------------------------------------------------------- Project Track rows
@dataclass
class PtRow:
    row_id: str | None
    project_id: str | None
    proposal_number: int | None
    sub_project_name: str | None
    employee_key: str | None
    employee_code: str | None
    month: int | None
    effort: float | None
    is_override: bool | None
    contract_type: str | None
    start_date: date | None
    end_date: date | None
    status: str = UNTAGGED
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def named(self) -> bool:
        return self.employee_key is not None


def row_status(named: bool, effort: float | None) -> str:
    """Every named row with positive hours counts. Zero, missing or negative effort adds no hours."""
    if not named:
        return UNTAGGED
    return VALID if effort is not None and effort > 0 else PLACEHOLDER


def classify_rows(pt_rows: list[dict[str, Any]]) -> list[PtRow]:
    """Row preparation. Manual overrides, repeated rows and odd month dates all count in full:
    any hours recorded against a person reduce that person's availability."""
    rows: list[PtRow] = []
    for raw in pt_rows:
        month_value = raw.get("month_key")
        effort = raw.get("effort")
        row = PtRow(
            row_id=raw.get("row_id"),
            project_id=raw.get("project_id"),
            proposal_number=raw.get("proposal_number"),
            sub_project_name=raw.get("sub_project_name"),
            employee_key=raw.get("employee_key"),
            employee_code=raw.get("employee_code"),
            month=month_int(month_value) if month_value is not None else None,
            effort=float(effort) if effort is not None else None,
            is_override=raw.get("is_override"),
            contract_type=raw.get("contract_type"),
            start_date=raw.get("start_date"),
            end_date=raw.get("end_date"),
            raw=raw,
        )
        row.status = row_status(row.named, row.effort)
        rows.append(row)
    return rows


# --------------------------------------------------------------------------- employees
@dataclass
class Employee:
    key: str
    code: str
    name: str
    name_source: str
    hr_matched: bool
    dates_valid: bool
    joining: date | None
    exit: date | None
    employee_status: str | None
    primary_capability: str | None
    secondary_capability: str | None
    grade: str | None
    country: str | None
    location: str | None
    division: str | None
    department: str | None
    email: str | None
    manager_name: str | None
    manager_code: str | None
    employment_type: str | None
    business_vertical: str | None = None

    @property
    def hr_match_status(self) -> str:
        return "Matched to ZingHR" if self.hr_matched else "Missing HR match - Project Track only"

    @property
    def initials(self) -> str:
        parts = self.name.replace("(", "").replace(")", "").split()
        if not parts:
            return ""
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def effective_exit(hr: dict[str, Any]) -> date | None:
    """ExitDate, else DateOfLeaving, else resignation date for FnF statuses."""
    if hr.get("exit_date"):
        return hr["exit_date"]
    if hr.get("leaving_date"):
        return hr["leaving_date"]
    status = (hr.get("employee_status") or "").upper()
    if status.startswith("FNF") and hr.get("resignation_date"):
        return hr["resignation_date"]
    return None


def build_employees(hr_rows: list[dict[str, Any]], rows: list[PtRow]) -> dict[str, Employee]:
    key_counts: dict[str, int] = defaultdict(int)
    for hr in hr_rows:
        if hr.get("employee_key"):
            key_counts[hr["employee_key"]] += 1
    valid_hr = {
        hr["employee_key"]: hr
        for hr in hr_rows
        if hr.get("employee_key") and key_counts[hr["employee_key"]] == 1
    }

    named_rows: dict[str, list[PtRow]] = defaultdict(list)
    for row in rows:
        if row.named:
            named_rows[row.employee_key].append(row)

    keys = set(valid_hr) | set(named_rows)
    employees: dict[str, Employee] = {}
    for key in keys:
        hr = valid_hr.get(key)
        lookup = _lookup(key, named_rows.get(key, []))
        code = (hr or {}).get("employee_code") or _first_code(named_rows.get(key, [])) or key

        joining = hr.get("joining_date") if hr else None
        exit_date = effective_exit(hr) if hr else None
        dates_valid = bool(hr) and joining is not None and (exit_date is None or exit_date >= joining)

        def pick(pt_name: str | None, hr_name: str | None) -> str | None:
            return lookup.get(pt_name) if pt_name and lookup.get(pt_name) else (hr or {}).get(hr_name)

        name = lookup.get("employee_name") or (hr or {}).get("employee_name")
        if name:
            name_source = "Project Track" if lookup.get("employee_name") else "ZingHR"
        else:
            name = "(Missing HR match)" if not hr else "-"
            name_source = "Unavailable"

        employees[key] = Employee(
            key=key,
            code=code,
            name=name,
            name_source=name_source,
            hr_matched=hr is not None,
            dates_valid=dates_valid,
            joining=joining,
            exit=exit_date,
            employee_status=(hr or {}).get("employee_status"),
            primary_capability=pick("primary_capability", "primary_capability"),
            secondary_capability=pick("secondary_capability", "secondary_capability"),
            grade=pick("grade", "grade"),
            country=pick("country", "country"),
            location=pick("location", "location"),
            division=(hr or {}).get("division"),
            department=pick("department", "department"),
            email=(hr or {}).get("email"),
            manager_name=(hr or {}).get("manager_name"),
            manager_code=(hr or {}).get("manager_code"),
            employment_type=(hr or {}).get("employment_type"),
            business_vertical=(hr or {}).get("business_vertical"),
        )
    return employees


def _first_code(rows: list[PtRow]) -> str | None:
    for row in sorted(rows, key=lambda r: (r.row_id is None, r.row_id or "")):
        if row.employee_code:
            return row.employee_code
    return None


def _lookup(key: str, rows: list[PtRow]) -> dict[str, str | None]:
    """Latest-month Project Track row with a real name wins per attribute (catalog EmployeeLookup)."""
    real = [
        r for r in rows
        if r.raw.get("employee_name") and r.raw["employee_name"].upper() != key
    ]
    real.sort(key=lambda r: (r.month is None, -(r.month or 0), r.row_id is None, r.row_id or ""))
    result: dict[str, str | None] = {}
    for attr in (
        "employee_name", "primary_capability", "secondary_capability",
        "department", "grade", "location", "country",
    ):
        result[attr] = next((r.raw[attr] for r in real if r.raw.get(attr)), None)
    return result


FRESHER_MAX_MONTHS = 18  # 0 to 18 completed months since joining is Fresher, above that Lateral
FRESHER = "Fresher"
LATERAL = "Lateral"
TENURE_UNKNOWN = "Unknown"
TENURE_BANDS = (FRESHER, LATERAL, TENURE_UNKNOWN)


def tenure_months(joining: date | None, today: date) -> int | None:
    """Completed months between the date of joining and today (None if unknown or in the future)."""
    if joining is None or joining > today:
        return None
    months = (today.year - joining.year) * 12 + (today.month - joining.month)
    if today.day < joining.day:
        months -= 1
    return max(months, 0)


def tenure_band(joining: date | None, today: date) -> str:
    months = tenure_months(joining, today)
    if months is None:
        return TENURE_UNKNOWN
    return FRESHER if months <= FRESHER_MAX_MONTHS else LATERAL


# --------------------------------------------------------------------------- repeated rows
@dataclass(frozen=True)
class RepeatedEntry:
    """Rows in a person's month that are copies of each other: the same project, proposal,
    sub-project, hours, contract type, start date and end date (and month date, where known).

    Rows that differ in any of these are separate bookings and are never flagged."""

    month: int
    project_id: str | None
    proposal_number: int | None
    sub_project: str
    hours: tuple[float, ...]  # one entry per copy, all equal

    @property
    def total(self) -> float:
        return float(sum(self.hours))


def repeated_entries(month: int, rows: list[PtRow]) -> tuple[RepeatedEntry, ...]:
    """Rows with zero or missing hours cannot inflate anything, so they are not counted."""
    groups: dict[tuple, list[PtRow]] = defaultdict(list)
    for row in rows:
        if row.status == VALID:
            key = (
                row.project_id, row.proposal_number, sub_project_label(row.sub_project_name),
                round(row.effort, 6), row.contract_type, row.start_date, row.end_date,
                row.raw.get("month_key"),
            )
            groups[key].append(row)
    found = [
        RepeatedEntry(month, key[0], key[1], key[2], tuple(r.effort for r in copies))
        for key, copies in groups.items()
        if len(copies) > 1
    ]
    return tuple(sorted(found, key=lambda r: (r.project_id or "", r.proposal_number or 0, r.sub_project, r.hours)))


# --------------------------------------------------------------------------- employee-month fact
@dataclass
class EmployeeMonth:
    key: str
    month: int
    capacity: float
    named_rows: int  # Project Track rows this month; 0 means nothing is assigned
    valid_rows: int
    placeholder_rows: int
    project_count: int
    planned: float
    remaining: float
    status: str
    status_reason: str
    contract_category: str  # NO_CONTRACT when nothing is assigned
    repeated: tuple[RepeatedEntry, ...] = ()  # flagged for review; the hours still count


def is_employed(emp: Employee, month: int) -> bool:
    """False only when the HR record shows the person had not joined yet, or had already left.

    Without an HR record there are no dates to judge by, so the person counts as available. An exit
    date earlier than the joining date belongs to a previous spell and is ignored.
    """
    if not emp.hr_matched:
        return True
    exit_date = emp.exit
    if exit_date and emp.joining and exit_date < emp.joining:
        exit_date = None
    if emp.joining and emp.joining > month_end(month):
        return False
    return exit_date is None or exit_date >= month_start(month)


def availability_status(planned: float, remaining: float) -> str:
    if round(remaining, 6) < 0:
        return OVER_ALLOCATED
    if round(remaining, 6) == 0:
        return FULLY_COMMITTED
    if round(planned, 6) == 0:
        return FULLY_AVAILABLE
    return PARTIALLY_AVAILABLE


def _status_reason(emp: Employee, group: list[PtRow], planned: float) -> str:
    if not group:
        reason = "No Project Track record: full capacity available"
    elif round(planned, 6) == 0:
        reason = "Zero planned effort recorded: full capacity available"
    else:
        reason = "Based on Project Track hours"
    if not emp.hr_matched:
        reason += " (no HR record, standard capacity used)"
    elif not emp.dates_valid:
        reason += " (employment dates incomplete, standard capacity used)"
    return reason


def build_employee_months(
    rows: list[PtRow],
    employees: dict[str, Employee],
    window: list[int],
    capacity_hours: float = CAPACITY_HOURS,
) -> dict[tuple[str, int], EmployeeMonth]:
    """One fact for every employee in every window month they are employed, assigned or not."""
    in_window = set(window)
    groups: dict[tuple[str, int], list[PtRow]] = defaultdict(list)
    for row in rows:
        if row.named and row.month in in_window:
            groups[(row.employee_key, row.month)].append(row)

    result: dict[tuple[str, int], EmployeeMonth] = {}
    for key, emp in employees.items():
        for month in window:
            if not is_employed(emp, month):
                continue
            group = groups.get((key, month), [])
            valid = [r for r in group if r.status == VALID]
            planned = float(sum(r.effort for r in valid))
            remaining = capacity_hours - planned
            result[(key, month)] = EmployeeMonth(
                key=key,
                month=month,
                capacity=capacity_hours,
                named_rows=len(group),
                valid_rows=len(valid),
                placeholder_rows=len(group) - len(valid),
                project_count=len({r.project_id for r in group if r.project_id}),
                planned=planned,
                remaining=remaining,
                status=availability_status(planned, remaining),
                status_reason=_status_reason(emp, group, planned),
                contract_category=(
                    contract_category_of({contract_class(r.contract_type) for r in group}) if group else NO_CONTRACT
                ),
                repeated=repeated_entries(month, group),
            )
    return result


# --------------------------------------------------------------------------- projects
@dataclass
class Project:
    id: str
    name: str
    client_bu: str
    status_raw: str | None
    status: str
    lead: str
    contract_type: str
    contract_category: str
    start: date | None
    end: date | None
    description: str
    client: str | None = None

    @property
    def search_label(self) -> str:
        return f"{self.id}: {self.name}"


def build_projects(pt_rows: list[dict[str, Any]]) -> dict[str, Project]:
    by_project: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for raw in pt_rows:
        project_id = raw.get("project_id")
        if project_id and str(project_id).strip():
            by_project[project_id].append(raw)

    projects: dict[str, Project] = {}
    for project_id, group in by_project.items():
        group = sorted(group, key=lambda r: (r.get("row_id") is None, r.get("row_id") or ""))

        def first(attr: str) -> str | None:
            return next((v for v in (_blank_null(r.get(attr)) for r in group) if v), None)

        client = first("parent_account") or first("account")
        bdu = first("bdu")
        client_bu = (
            NOT_AVAILABLE if client is None and bdu is None
            else f"{client} / {bdu}" if client and bdu
            else client or bdu or NOT_AVAILABLE
        )

        types = sorted({t for t in (_blank_null(r.get("contract_type")) for r in group) if t})
        categories = {
            {"FTE": FTE_BASED, "Program": PROGRAM_BASED}.get(contract_class(t), NOT_SPECIFIED)
            for t in types
        }
        contract_type = NOT_AVAILABLE if not types else types[0] if len(types) == 1 else "Multiple contract types"
        contract_category = (
            NOT_SPECIFIED if not categories else next(iter(categories)) if len(categories) == 1 else "Mixed Contracts"
        )
        starts = [r["start_date"] for r in group if r.get("start_date")]
        ends = [r["end_date"] for r in group if r.get("end_date")]
        status_raw = first("project_status")

        projects[project_id] = Project(
            id=project_id,
            name=first("project_name") or NOT_AVAILABLE,
            client_bu=client_bu,
            status_raw=status_raw,
            status=display_status(status_raw),
            lead=first("project_lead") or NOT_AVAILABLE,
            contract_type=contract_type,
            contract_category=contract_category,
            start=min(starts) if starts else None,
            end=max(ends) if ends else None,
            description=first("notes") or NOT_AVAILABLE,
            client=client,
        )
    return projects


# --------------------------------------------------------------------------- snapshot
@dataclass
class Snapshot:
    today: date
    window: list[int]
    months_with_data: set[int]
    rows: list[PtRow]
    employees: dict[str, Employee]
    employee_months: dict[tuple[str, int], EmployeeMonth]
    projects: dict[str, Project]
    data_quality: dict[str, int]

    def rows_by_employee(self) -> dict[str, list[PtRow]]:
        cache = getattr(self, "_rows_by_employee", None)
        if cache is None:
            cache = defaultdict(list)
            for row in self.rows:
                if row.named and row.month in set(self.window):
                    cache[row.employee_key].append(row)
            self._rows_by_employee = cache  # type: ignore[attr-defined]
        return cache


def build_snapshot(
    pt_rows: list[dict[str, Any]],
    hr_rows: list[dict[str, Any]],
    today: date,
    capacity_hours: float = CAPACITY_HOURS,
    window_months: int = WINDOW_MONTHS,
) -> Snapshot:
    window = build_window(today, window_months)
    rows = classify_rows(pt_rows)
    employees = build_employees(hr_rows, rows)
    employee_months = build_employee_months(rows, employees, window, capacity_hours)
    months_with_data = {r.month for r in rows if r.month is not None}

    in_window = set(window)
    windowed_named = [r for r in rows if r.named and r.month in in_window]
    quality = {
        "placeholder_rows": sum(1 for r in windowed_named if r.status == PLACEHOLDER),
        "missing_hr_match_employees": len(
            {r.employee_key for r in windowed_named if not employees[r.employee_key].hr_matched}
        ),
        "rows_outside_employment": sum(
            1 for r in windowed_named if (r.employee_key, r.month) not in employee_months
        ),
    }
    return Snapshot(
        today=today,
        window=window,
        months_with_data=months_with_data,
        rows=rows,
        employees=employees,
        employee_months=employee_months,
        projects=build_projects(pt_rows),
        data_quality=quality,
    )
