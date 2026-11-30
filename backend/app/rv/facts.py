"""Load the precomputed rv2_* tables (see backend/sql/rv2_schema.sql) into a Snapshot.

dbo.rv2_Refresh prepares the employee, project and allocation tables. Availability statuses are
calculated here by the engine from those allocation rows. A reload happens only when the version
changes.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from app.database import fetch_rows
from app.rv import engine as e
from app.rv.sql import BENCH_LAST_HOURS, HR_BUSINESS_VERTICAL, PROJECT_CLIENTS

logger = logging.getLogger("resource_vision")

META = "SELECT TOP 1 Version, RefreshedUtc, TodayDate, CapacityHours FROM dbo.rv2_Meta WHERE MetaId = 1"
MONTHS = "SELECT MonthKey, HasData FROM dbo.rv2_MonthInfo ORDER BY MonthKey"
QUALITY = "SELECT Name, Value FROM dbo.rv2_Quality"
EMPLOYEES = """
SELECT EmployeeKey, EmployeeCode, Name, NameSource, HrMatched, DatesValid, JoiningDate, ExitDate,
       EmployeeStatus, PrimaryCapability, SecondaryCapability, Grade, Country, Location, Division,
       Department, Email, ManagerName, ManagerCode, EmploymentType
FROM dbo.rv2_Employee"""
ALLOCATIONS = """
SELECT SourceRowId, EmployeeKey, MonthKey, ProjectId, ProposalNumber, SubProject, Effort,
       ContractType, StartDate, EndDate
FROM dbo.rv2_Allocation"""
PROJECTS = """
SELECT ProjectId, ProjectName, ClientBU, ProjectStatus, ProjectLead, ContractType, ContractCategory,
       StartDate, EndDate, Description
FROM dbo.rv2_Project"""


def read_meta() -> dict[str, Any] | None:
    rows = fetch_rows(META)
    return rows[0] if rows else None


def _f(value: Any) -> float | None:
    return None if value is None else float(value)


def _business_verticals() -> dict[str, str]:
    """ZingHR Business Vertical per employee key; duplicated keys are dropped like the HR match."""
    seen: dict[str, str | None] = {}
    dupes: set[str] = set()
    for r in fetch_rows(HR_BUSINESS_VERTICAL):
        key = r["employee_key"]
        if key in seen:
            dupes.add(key)
        seen[key] = r["business_vertical"]
    return {k: v for k, v in seen.items() if v and k not in dupes}


def _project_clients() -> dict[str, str]:
    """Client per project: parent account, else account, from the first row that has one."""
    result: dict[str, tuple[str, str]] = {}
    for r in fetch_rows(PROJECT_CLIENTS):
        if not r["client"]:
            continue
        order = r["row_id"] or "￿"
        current = result.get(r["project_id"])
        if current is None or order < current[0]:
            result[r["project_id"]] = (order, r["client"])
    return {k: v for k, (_, v) in result.items()}


def _month_int(value: Any) -> int | None:
    if value is None:
        return None
    return value.year * 100 + value.month


def _bench_history(window_start: int):
    """Hours before the window, for bench aging. None (bench days unknown) if it cannot be read."""
    from app.database import DatabaseError
    from app.rv.bench import BenchHistory

    try:
        last = {
            r["employee_key"]: _month_int(r["last_month"])
            for r in fetch_rows(BENCH_LAST_HOURS, (e.month_start(window_start),))
            if r["last_month"] is not None
        }
    except DatabaseError:
        logger.exception("Bench history could not be read; bench days will show as unknown")
        return None
    return BenchHistory(last_hours_month=last)


def load_snapshot_from_facts() -> tuple[e.Snapshot, dict[str, Any]]:
    meta = read_meta()
    if meta is None:
        raise RuntimeError("rv2 tables are empty: run backend/scripts/refresh_facts.py first")

    months = fetch_rows(MONTHS)
    window = [int(m["MonthKey"]) for m in months]

    verticals = _business_verticals()
    clients = _project_clients()
    employees = {
        r["EmployeeKey"]: e.Employee(
            key=r["EmployeeKey"], code=r["EmployeeCode"], name=r["Name"], name_source=r["NameSource"],
            hr_matched=bool(r["HrMatched"]), dates_valid=bool(r["DatesValid"]),
            joining=r["JoiningDate"], exit=r["ExitDate"], employee_status=r["EmployeeStatus"],
            primary_capability=r["PrimaryCapability"], secondary_capability=r["SecondaryCapability"],
            grade=r["Grade"], country=r["Country"], location=r["Location"], division=r["Division"],
            department=r["Department"], email=r["Email"], manager_name=r["ManagerName"],
            manager_code=r["ManagerCode"], employment_type=r["EmploymentType"],
            business_vertical=verticals.get(r["EmployeeKey"]) if r["HrMatched"] else None,
        )
        for r in fetch_rows(EMPLOYEES)
    }

    rows = [
        e.PtRow(
            row_id=r["SourceRowId"], project_id=r["ProjectId"], proposal_number=r["ProposalNumber"],
            sub_project_name=r["SubProject"], employee_key=r["EmployeeKey"], employee_code=None,
            month=int(r["MonthKey"]), effort=_f(r["Effort"]), is_override=False,
            contract_type=r["ContractType"], start_date=r["StartDate"], end_date=r["EndDate"],
            status=e.row_status(r["EmployeeKey"] is not None, _f(r["Effort"])),
        )
        for r in fetch_rows(ALLOCATIONS)
    ]

    projects = {}
    for r in fetch_rows(PROJECTS):
        na = e.NOT_AVAILABLE
        projects[r["ProjectId"]] = e.Project(
            id=r["ProjectId"], name=r["ProjectName"] or na, client_bu=r["ClientBU"] or na,
            status_raw=r["ProjectStatus"], status=e.display_status(r["ProjectStatus"]),
            lead=r["ProjectLead"] or na, contract_type=r["ContractType"] or na,
            contract_category=r["ContractCategory"] or e.NOT_SPECIFIED,
            start=r["StartDate"], end=r["EndDate"], description=r["Description"] or na,
            client=clients.get(r["ProjectId"]),
        )

    # Availability is worked out here from the allocation rows, not read from rv2_EmployeeMonth, so
    # Azure follows exactly the same rules as every other source.
    capacity = _f(meta.get("CapacityHours")) or e.CAPACITY_HOURS
    employee_months = e.build_employee_months(rows, employees, window, capacity)
    quality = {r["Name"]: int(r["Value"]) for r in fetch_rows(QUALITY) if r["Name"] != "unresolved_rows"}
    quality["rows_outside_employment"] = sum(
        1 for r in rows if r.named and (r.employee_key, r.month) not in employee_months
    )

    snapshot = e.Snapshot(
        today=meta["TodayDate"] if isinstance(meta["TodayDate"], date) else date.today(),
        window=window,
        months_with_data={int(m["MonthKey"]) for m in months if m["HasData"]},
        rows=rows,
        employees=employees,
        employee_months=employee_months,
        projects=projects,
        data_quality=quality,
    )
    snapshot.bench_history = _bench_history(window[0]) if window else None
    return snapshot, meta
