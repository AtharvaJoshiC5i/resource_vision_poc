"""Availability must follow assignments: when someone is put on a project their hours change everywhere.

Synthetic data only. The Azure tests run the real rv2 loading code with the database reads replaced.
"""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rv import bench, engine as e, facts, service, skills, views as v
from app.rv.skills import SkillsSnapshot
from tests.test_engine import TODAY, hr, pt, snap

NOV, DEC, JAN = 202611, 202612, 202701
PEOPLE = [hr("e1"), hr("e2")]


def state(s, key="E1", month=NOV):
    m = s.employee_months[(key, month)]
    return m.status, m.planned, m.remaining, m.project_count


@pytest.mark.parametrize("hours, status", [
    ([], e.FULLY_AVAILABLE),
    ([0], e.FULLY_AVAILABLE),
    ([1], e.PARTIALLY_AVAILABLE),
    ([175.5], e.PARTIALLY_AVAILABLE),
    ([100, 76], e.FULLY_COMMITTED),
    ([58.7, 58.65, 58.65], e.FULLY_COMMITTED),  # floating point sums still land exactly on capacity
    ([100, 76, 0.5], e.OVER_ALLOCATED),
])
def test_status_follows_total_assigned_hours(hours, status):
    rows = [pt("e1", NOV, h, project=f"P{i}") for i, h in enumerate(hours)]
    result = state(snap(rows, PEOPLE))
    assert result[0] == status
    assert result[1] == pytest.approx(sum(hours)) and result[2] == pytest.approx(176 - sum(hours))


def test_assigning_then_removing_work_moves_only_that_person_and_month():
    free = snap([], PEOPLE)
    assigned = snap([pt("e1", DEC, 120)], PEOPLE)
    assert state(free, month=DEC) == (e.FULLY_AVAILABLE, 0.0, 176.0, 0)
    assert state(assigned, month=DEC) == (e.PARTIALLY_AVAILABLE, 120.0, 56.0, 1)
    changed = {k for k, m in assigned.employee_months.items() if m.planned != free.employee_months[k].planned}
    assert changed == {("E1", DEC)}
    assert state(snap([], PEOPLE), month=DEC) == state(free, month=DEC)  # removed again


@pytest.mark.parametrize("extra", [
    {"override": True}, {"override": None}, {"contract": None}, {"project": None},
])
def test_every_kind_of_assignment_row_changes_the_hours(extra):
    assert state(snap([pt("e1", NOV, 44, **extra)], PEOPLE))[1:3] == (44.0, 132.0)


def test_every_screen_shows_the_new_hours():
    def read(s):
        detail = v.employee_detail(s, "e1")["months"][0]
        row = next(r for r in v.employee_directory(s)["rows"] if r["key"] == "E1")
        cell = v.availability_matrix(s, v.Filters(months=[NOV], employee_keys={"E1"}))["rows"][0]["cells"][0]
        kpis = v.availability_overview(s, v.Filters(months=[NOV]))["months"][0]["statuses"]
        on_bench = [p["key"] for p in bench.build_bench(s, skills_snapshot=SkillsSnapshot())["people"] if p["status"] == "ready"]
        return {
            "detail": (detail["status"], detail["remaining_hours"]),
            "directory": (row["status"], row["remaining_hours"]),
            "matrix": (cell["status"], cell["remaining_hours"]),
            "free_people": kpis[e.FULLY_AVAILABLE],
            "bench": "E1" in on_bench,
        }

    before = read(snap([], PEOPLE))
    after = read(snap([pt("e1", NOV, 176)], PEOPLE))
    assert before == {
        "detail": (e.FULLY_AVAILABLE, 176.0), "directory": (e.FULLY_AVAILABLE, 176.0),
        "matrix": (e.FULLY_AVAILABLE, 176.0), "free_people": 2, "bench": True,
    }
    assert after == {
        "detail": (e.FULLY_COMMITTED, 0.0), "directory": (e.FULLY_COMMITTED, 0.0),
        "matrix": (e.FULLY_COMMITTED, 0.0), "free_people": 1, "bench": False,
    }


def test_hours_before_joining_or_after_leaving_never_create_availability():
    s = snap([], [hr("new", joining=date(2027, 1, 15)), hr("gone", exit_date=date(2026, 11, 10))])
    assert [m for k, m in s.employee_months if k == "GONE"] == [NOV]
    assert min(m for k, m in s.employee_months if k == "NEW") == JAN


# --------------------------------------------------------------------------- Azure (rv2) path
class FakeAzure:
    """Stands in for the rv2 tables. ``allocations`` is what a refresh would have published."""

    def __init__(self):
        self.version = 1
        self.allocations: list[dict] = []

    def meta(self):
        return {"Version": self.version, "RefreshedUtc": None, "TodayDate": TODAY, "CapacityHours": 176.0}

    def allocate(self, key, month, effort, project="P1"):
        self.allocations.append({
            "SourceRowId": f"r{len(self.allocations)}", "EmployeeKey": key, "MonthKey": month, "ProjectId": project,
            "ProposalNumber": 1, "SubProject": "A", "Effort": effort, "ContractType": "T&M - FTE",
            "StartDate": None, "EndDate": None,
        })
        self.version += 1

    def fetch_rows(self, sql, params=()):
        if "rv2_MonthInfo" in sql:
            return [{"MonthKey": m, "HasData": True} for m in e.build_window(TODAY)]
        if "rv2_Allocation" in sql:
            return list(self.allocations)
        if "rv2_Employee" in sql:
            assert "rv2_EmployeeMonth" not in sql  # statuses are calculated here, not read
            return [self.employee("E1"), self.employee("E2")]
        if "rv2_Quality" in sql:
            return [{"Name": "unresolved_rows", "Value": 3}]
        return []

    @staticmethod
    def employee(key):
        return {
            "EmployeeKey": key, "EmployeeCode": key.lower(), "Name": f"Synthetic {key}", "NameSource": "ZingHR",
            "HrMatched": True, "DatesValid": True, "JoiningDate": date(2020, 1, 1), "ExitDate": None,
            "EmployeeStatus": "Existing", "PrimaryCapability": "Data", "SecondaryCapability": None, "Grade": "C2",
            "Country": None, "Location": None, "Division": "Tech", "Department": None, "Email": None,
            "ManagerName": None, "ManagerCode": None, "EmploymentType": None,
        }


@pytest.fixture
def azure(monkeypatch):
    fake = FakeAzure()
    monkeypatch.setattr(facts, "fetch_rows", fake.fetch_rows)
    monkeypatch.setattr(facts, "read_meta", fake.meta)
    monkeypatch.setattr(service, "read_meta", fake.meta)
    monkeypatch.setattr(service, "data_source", lambda: "azure")
    monkeypatch.setattr(skills, "get_skills_snapshot", lambda: SkillsSnapshot())
    for name, value in (("snapshot", None), ("version", None), ("checked", 0.0), ("day", None), ("meta", {})):
        monkeypatch.setitem(service._state, name, value)
    monkeypatch.setitem(service._failure, "message", None)
    return fake


def test_azure_rows_drive_availability_and_ignore_old_statuses(azure):
    azure.allocate("E1", NOV, 80)
    azure.allocate("E1", NOV, 40)  # same project and sub-project: previously "Unverified"
    s, _ = facts.load_snapshot_from_facts()
    assert state(s) == (e.PARTIALLY_AVAILABLE, 120.0, 56.0, 1)
    assert state(s, "E2") == (e.FULLY_AVAILABLE, 0.0, 176.0, 0)
    assert "unresolved_rows" not in s.data_quality


def test_azure_refresh_with_a_new_assignment_updates_the_api(azure):
    client = TestClient(app)

    def november():
        service._state["checked"] = 0.0  # let the next request look for a new data version
        month = client.get("/api/rv/employees/e1").json()["months"][0]
        return month["status"], month["planned_hours"], month["remaining_hours"]

    assert november() == (e.FULLY_AVAILABLE, 0.0, 176.0)
    azure.allocate("E1", NOV, 100)
    assert november() == (e.PARTIALLY_AVAILABLE, 100.0, 76.0)
    azure.allocate("E1", NOV, 90, project="P2")
    assert november() == (e.OVER_ALLOCATED, 190.0, -14.0)
    azure.allocations.clear()
    azure.version += 1
    assert november() == (e.FULLY_AVAILABLE, 0.0, 176.0)
