"""Bench page: derived bench rules, history, filters, API and export. Synthetic data only."""

from __future__ import annotations

import io
from datetime import date

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rv import bench, service
from app.rv.skills import SkillRecord, SkillsSnapshot
from tests.test_engine import TODAY, hr, pt, snap

# TODAY in test_engine is 2026-11-05, so the window starts Nov 2026.
NOV, DEC, JAN, FEB, MAR = 202611, 202612, 202701, 202702, 202703
ANCHOR = [pt("anchor", m, 10) for m in (NOV, DEC, JAN, FEB, MAR)]
SKILLS = SkillsSnapshot(by_code={"READY": [SkillRecord("Python", "Expert")]}, available=True)


def scenario():
    rows = [
        pt("busy", NOV, 100), pt("busy", DEC, 100), pt("busy", JAN, 100),
        pt("leaving_work", NOV, 80),  # no hours Dec or Jan -> future bench
        pt("zero", NOV, 0),  # a zero-hour record still counts as bench
        pt("ready", 202609, 40),  # last hours in September, none since
        pt("partial", NOV, 20), pt("partial", DEC, 10), pt("partial", JAN, 10),  # partly allocated is not bench
        pt("nohr", NOV, 50),  # no HR record
        *ANCHOR,  # keeps Project Track data in every month
    ]
    hrs = [
        hr("busy"), hr("leaving_work"), hr("zero"), hr("partial"), hr("anchor"),
        hr("ready", business_vertical="BU One", primary_capability="Data Engineering", location="Pune"),
        hr("never", joining=date(2026, 10, 1)),  # joined recently, never allocated
        hr("gone", exit_date=date(2026, 9, 30)),  # left before this month
    ]
    return snap(rows, hrs)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(bench, "_today", lambda: TODAY)


def by_code(data):
    return {p["code"]: p for p in data["people"]}


def test_classification_and_summary():
    data = bench.build_bench(scenario(), skills_snapshot=SKILLS, window_months=2)
    people = by_code(data)
    assert {c: p["status"] for c, p in people.items()} == {
        "zero": "ready", "ready": "ready", "never": "ready", "leaving_work": "future",
    }
    assert data["summary"] == {
        "total": 7, "on_project": 3, "bench": 3, "future_bench": 1, "support": None, "not_classified": 1,
    }  # busy, partial, anchor are on project; gone has left; nohr has no HR record
    assert people["leaving_work"]["free_from"] == "Dec 2026" and people["leaving_work"]["bench_days"] is None
    assert [s["count"] for s in data["statuses"]] == [None, 3, 1, None]


def test_bench_days_run_from_the_month_after_the_last_hours_to_today(monkeypatch):
    people = by_code(bench.build_bench(scenario(), skills_snapshot=SKILLS))
    ready = people["ready"]  # last hours in September
    assert ready["bench_since"] == "2026-10-01" and ready["last_hours_month"] == "Sep 2026"
    assert ready["bench_days"] == (TODAY - date(2026, 10, 1)).days and ready["aging"] == "31-60"
    monkeypatch.setattr(bench, "_today", lambda: date(2026, 11, 30))  # counts to today, not the data date
    later = by_code(bench.build_bench(scenario(), skills_snapshot=SKILLS))["ready"]
    assert later["bench_days"] == 60
    assert ready["skills"] == [{"name": "Python", "level": "Expert"}]
    assert ready["business_unit"] == "BU One" and ready["primary_skill"] == "Data Engineering"
    for field in ("sub_status", "remarks"):
        assert ready[field] is None  # needs the bench dataset


def test_no_recorded_hours_means_bench_days_unknown():
    people = by_code(bench.build_bench(scenario(), skills_snapshot=SKILLS))
    for code in ("never", "zero"):  # a zero-hour record is not "last hours"
        assert people[code]["bench_days"] is None and people[code]["bench_since"] is None
        assert people[code]["aging"] is None


def test_zero_hour_months_are_skipped_when_finding_the_last_hours():
    s = snap([pt("e1", 202608, 20), pt("e1", 202610, 0), *ANCHOR], [hr("e1"), hr("anchor")])
    person = by_code(bench.build_bench(s, skills_snapshot=SKILLS))["e1"]
    assert person["bench_since"] == "2026-09-01"


def test_a_later_calendar_month_in_the_data_becomes_this_month(monkeypatch):
    monkeypatch.setattr(bench, "_today", lambda: date(2026, 12, 10))  # data was loaded in November
    data = bench.build_bench(scenario(), skills_snapshot=SKILLS)
    assert data["month"] == DEC
    leaving = by_code(data)["leaving_work"]  # last hours in November
    assert leaving["status"] == "ready" and leaving["bench_since"] == "2026-12-01" and leaving["bench_days"] == 9


def test_total_experience_runs_from_joining_to_today():
    s = snap([*ANCHOR], [hr("e1", joining=date(2023, 11, 5)), hr("anchor")])
    assert by_code(bench.build_bench(s, skills_snapshot=SKILLS))["e1"]["total_experience_years"] == 3.0
    assert bench._experience_years(None, TODAY) is None
    assert bench._experience_years(date(2027, 1, 1), TODAY) is None


def test_hours_this_month_take_someone_off_the_bench():
    s = scenario()
    assert "ready" in by_code(bench.build_bench(s, skills_snapshot=SKILLS))
    s2 = snap([pt("ready", NOV, 8), *ANCHOR], [hr("ready"), hr("anchor")])
    assert by_code(bench.build_bench(s2, skills_snapshot=SKILLS))["ready"]["status"] == "future"  # no longer Ready
    s3 = snap([pt("ready", m, 8) for m in (NOV, DEC, JAN)] + ANCHOR, [hr("ready"), hr("anchor")])
    assert "ready" not in by_code(bench.build_bench(s3, skills_snapshot=SKILLS))


def test_future_bench_window_is_configurable(monkeypatch):
    s = snap([pt("e1", NOV, 80), pt("e1", JAN, 80), *ANCHOR], [hr("e1"), hr("anchor")])
    assert by_code(bench.build_bench(s, skills_snapshot=SKILLS, window_months=1))["e1"]["status"] == "future"
    assert "e1" not in by_code(bench.build_bench(s, skills_snapshot=SKILLS, window_months=2))
    monkeypatch.setenv("RV_FUTURE_BENCH_MONTHS", "1")
    assert bench.future_bench_months() == 1
    data = bench.build_bench(s, skills_snapshot=SKILLS)
    assert data["future_bench_months"] == 1 and data["future_window_label"] == "Dec 2026"
    monkeypatch.setenv("RV_FUTURE_BENCH_MONTHS", "nonsense")
    assert bench.future_bench_months() == bench.DEFAULT_FUTURE_BENCH_MONTHS


def test_months_without_any_data_never_make_future_bench():
    s = snap([pt("e1", NOV, 80)], [hr("e1")])  # Project Track has nothing after November
    assert "e1" not in by_code(bench.build_bench(s, skills_snapshot=SKILLS))


def test_attached_history_is_used_and_a_failed_read_means_unknown_days():
    s = scenario()
    s.bench_history = bench.BenchHistory(last_hours_month={"READY": 202607})
    assert by_code(bench.build_bench(s, skills_snapshot=SKILLS))["ready"]["bench_since"] == "2026-08-01"
    s.bench_history = None
    data = bench.build_bench(s, skills_snapshot=SKILLS)
    assert data["history"]["available"] is False and by_code(data)["ready"]["bench_days"] is None


def test_filter_people_combines_filters():
    people = bench.build_bench(scenario(), skills_snapshot=SKILLS)["people"]
    assert [p["code"] for p in bench.filter_people(people, business_units={"BU One"})] == ["ready"]
    assert [p["code"] for p in bench.filter_people(people, query="python pune")] == ["ready"]
    assert [p["code"] for p in bench.filter_people(people, status="future")] == ["leaving_work"]
    assert bench.filter_people(people, aging={"0-15"}, business_units={"BU One"}) == []


# --------------------------------------------------------------------------- API and export
@pytest.fixture
def client(monkeypatch):
    s = scenario()
    monkeypatch.setattr(service, "get_snapshot", lambda: s)
    monkeypatch.setattr(bench.skills_mod, "get_skills_snapshot", lambda: SKILLS)
    return TestClient(app)


def test_bench_endpoint(client):
    res = client.get("/api/rv/bench")
    assert res.status_code == 200
    body = res.json()
    assert body["summary"]["bench"] == 3 and body["month_label"] == "Nov 2026"
    assert {p["code"] for p in body["people"]} == {"zero", "ready", "never", "leaving_work"}


def test_bench_export_follows_filters(client):
    res = client.get("/api/rv/bench/export.xlsx", params={"bu": "BU One"})
    assert res.status_code == 200 and res.headers["cache-control"] == "no-store"
    assert "Talent-Pool_" in res.headers["content-disposition"]
    ws = openpyxl.load_workbook(io.BytesIO(res.content))["Talent Pool"]
    codes = [ws.cell(r, 2).value for r in range(1, ws.max_row + 1)]
    assert "ready" in codes and "zero" not in codes
    assert any(isinstance(v, str) and v.startswith("Filters: Status: Bench – Ready; Business unit: BU One") for v in codes)


def test_bench_export_rejects_statuses_without_data(client):
    assert client.get("/api/rv/bench/export.xlsx", params={"status": "on_hold"}).status_code == 422
