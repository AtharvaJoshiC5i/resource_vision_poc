"""Business Vertical, tenure (Fresher / Lateral), client tags and account utilization."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rv import engine as e
from app.rv import service, skills
from app.rv import views as v
from app.rv.skills import SkillsSnapshot
from tests.test_engine import TODAY, hr, pt, snap


@pytest.mark.parametrize(
    "joining, months, band",
    [
        (date(2026, 11, 5), 0, e.FRESHER),
        (date(2025, 5, 5), 18, e.FRESHER),  # exactly 18 completed months is still Fresher
        (date(2025, 5, 6), 17, e.FRESHER),  # one day short of 18 months
        (date(2025, 4, 30), 18, e.FRESHER),
        (date(2025, 4, 5), 19, e.LATERAL),
        (date(2020, 1, 1), 82, e.LATERAL),
        (None, None, e.TENURE_UNKNOWN),
        (date(2027, 1, 1), None, e.TENURE_UNKNOWN),  # joining in the future
    ],
)
def test_tenure_band_uses_completed_months_since_joining(joining, months, band):
    assert e.tenure_months(joining, TODAY) == months
    assert e.tenure_band(joining, TODAY) == band


def tagged_snapshot():
    rows = [
        pt("e1", 202611, 80, project="P1", parent_account="Acme"),
        pt("e1", 202612, 40, project="P2", parent_account="Globex"),
        pt("e2", 202611, 100, project="P2", parent_account="Globex"),
        pt("e3", 202611, 50, project="P3", parent_account=None, account="Initech"),
        pt("x9", 202611, 40, project="P1", parent_account="Acme"),  # no HR match
    ]
    hrs = [
        hr("e1", joining=date(2026, 1, 10), business_vertical="HLS"),
        hr("e2", joining=date(2019, 3, 1), business_vertical="RCM"),
        hr("e3", joining=date(2021, 6, 1), business_vertical=None),
    ]
    return snap(rows, hrs)


def test_project_client_prefers_parent_account_then_account():
    s = tagged_snapshot()
    assert s.projects["P1"].client == "Acme"
    assert s.projects["P3"].client == "Initech"


def test_options_list_verticals_clients_and_tenure_bands():
    o = v.availability_options(tagged_snapshot())
    assert o["business_verticals"] == ["HLS", "RCM"]
    assert o["clients"] == ["Acme", "Globex", "Initech"]
    assert o["tenures"] == ["Fresher", "Lateral", "Unknown"]


def test_matrix_rows_carry_tags_with_current_month_clients():
    rows = {r["key"]: r for r in v.availability_matrix(tagged_snapshot(), v.Filters())["rows"]}
    assert rows["E1"]["business_vertical"] == "HLS"
    assert rows["E1"]["tenure"] == "Fresher"
    assert rows["E1"]["clients"] == ["Acme"]  # Globex is next month, not current
    assert rows["E2"]["tenure"] == "Lateral"
    assert rows["X9"]["tenure"] == "Unknown"
    assert rows["X9"]["business_vertical"] is None


def test_vertical_tenure_and_client_filters_narrow_people():
    s = tagged_snapshot()

    def keys(**kw):
        return {r["key"] for r in v.availability_matrix(s, v.Filters(**kw))["rows"]}

    assert keys(business_verticals={"HLS"}) == {"E1"}
    assert keys(tenures={"Lateral"}) == {"E2", "E3"}
    assert keys(tenures={"Unknown"}) == {"X9"}
    # Client filter matches anyone with the client anywhere in the window.
    assert keys(clients={"Globex"}) == {"E1", "E2"}
    k = v.availability_overview(s, v.Filters(business_verticals={"RCM"}))["kpis"]
    assert k["total_employees"] == 1 and k["employee_months"]["total"] == e.WINDOW_MONTHS


def test_employee_detail_profile_has_tenure_and_clients():
    p = v.employee_detail(tagged_snapshot(), "e1")["profile"]
    assert p["business_vertical"] == "HLS"
    assert p["tenure"] == "Fresher"
    assert p["tenure_months"] == 9
    assert p["current_clients"] == ["Acme"]


def test_account_utilization_sums_verified_hours_per_client():
    out = v.account_utilization(tagged_snapshot(), v.Filters())
    by = {r["client"]: r for r in out["rows"]}
    assert by["Globex"]["planned_hours"] == 140 and by["Globex"]["employees"] == 2
    # x9 has no HR match; its 40 h row still counts.
    assert by["Acme"]["planned_hours"] == 120 and by["Acme"]["employees"] == 2
    assert out["rows"][0]["client"] == "Globex"  # sorted by planned hours
    assert out["totals"]["planned_hours"] == 310
    assert abs(sum(r["share"] for r in out["rows"]) - 1) < 1e-9


def test_account_utilization_respects_filters_and_months():
    s = tagged_snapshot()
    only_nov = v.account_utilization(s, v.Filters(months=[202611]))
    assert {r["client"]: r["planned_hours"] for r in only_nov["rows"]}["Globex"] == 100
    hls = v.account_utilization(s, v.Filters(business_verticals={"HLS"}))
    assert {r["client"] for r in hls["rows"]} == {"Acme", "Globex"}
    assert hls["totals"]["employees"] == 1
    one = v.account_utilization(s, v.Filters(clients={"Initech"}))
    assert [r["client"] for r in one["rows"]] == ["Initech"]


def capability_snapshot():
    people = [
        hr("a", primary_capability="Data", secondary_capability="Cloud"),
        hr("b", primary_capability="Data", secondary_capability="AI"),
        hr("c", primary_capability="Cloud", secondary_capability="Data"),
        hr("d", primary_capability=None, secondary_capability=None),
    ]
    return snap([pt("a", 202611, 80), pt("c", 202611, 176)], people)


def test_options_list_primary_and_secondary_capabilities_separately():
    o = v.availability_options(capability_snapshot())
    assert o["capabilities"] == ["Cloud", "Data"]
    assert o["secondary_capabilities"] == ["AI", "Cloud", "Data"]


def test_primary_and_secondary_capability_filters():
    s = capability_snapshot()

    def keys(**kw):
        return {r["key"] for r in v.availability_matrix(s, v.Filters(**kw))["rows"]}

    assert keys(capabilities={"Data"}) == {"A", "B"}
    assert keys(secondary_capabilities={"Data"}) == {"C"}  # never matches on the primary one
    assert keys(secondary_capabilities={"Cloud", "AI"}) == {"A", "B"}
    assert keys(capabilities={"Data"}, secondary_capabilities={"AI"}) == {"B"}  # both must match
    assert keys(capabilities={"Cloud"}, secondary_capabilities={"AI"}) == set()
    # The headline counts and charts narrow too, even with a month picked.
    out = v.availability_overview(s, v.Filters(months=[202611], secondary_capabilities={"Cloud"}))
    assert out["kpis"]["total_employees"] == 1 and out["months"][0]["total"] == 1


def test_api_accepts_the_secondary_capability_filter(monkeypatch):
    s = capability_snapshot()
    monkeypatch.setattr(service, "get_snapshot", lambda: s)
    monkeypatch.setattr(skills, "get_skills_snapshot", lambda: SkillsSnapshot())
    client = TestClient(app)
    params = {"capability": "Data", "secondary_capability": ["AI", "Data"]}
    rows = client.get("/api/rv/availability/matrix", params=params).json()["rows"]
    assert [r["key"] for r in rows] == ["B"]
    kpis = client.get("/api/rv/availability/overview", params=params).json()["kpis"]
    assert kpis["total_employees"] == 1
