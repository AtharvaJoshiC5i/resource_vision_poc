"""Bench Management rules. Every row here is made up; no database is contacted."""

from __future__ import annotations

import io
import re
import zipfile
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.database import DatabaseError
from app.main import app
from app.rv import bench, bench_data, bench_sql, service
from app.rv.bench_data import BenchTables

NOW = datetime(2026, 3, 18, 10, 0)  # a Wednesday
TODAY = NOW.date()
COLUMNS = {"employee_status": "EmployeeStatus", "bench_start": "Bench Start Date", "location": "Location"}


def sample(code, **values):
    row = {
        "emp_id": code, "business_unit": "Unit A", "practice": "Practice A", "name": f"Sample {code}", "total_exp": None,
        "comments": None, "employee_status": None, "bench_start": None, "location": None,
    }
    return {**row, **values}


def ops(code, status, practice=None):
    return {"emp_id": code, "ops_status": status, "practice": practice}


def block(code, **values):
    row = {
        "block_id": 1, "emp_id": code, "business_unit": "Unit A", "lead_id": "L1", "reason": "Trial",
        "expires_at": date(2026, 3, 20), "created_at": datetime(2026, 3, 16), "released_at": None,
    }
    return {**row, **values}


SAVED_AVAILABLE = {"emp_id": "E1", "status": "True Bench", "sub_status": "Available", "remarks": None, "updated_at": datetime(2026, 3, 1)}


def tables(**parts):
    return BenchTables(columns=COLUMNS, **parts)


def one(**parts):
    """The single non-billable employee built from the given rows."""
    parts.setdefault("sample", [sample("E1")])
    parts.setdefault("ops", [ops("E1", "NB-BENCH")])
    [person] = bench.non_billable_employees(tables(**parts), NOW)["employees"]
    return person


# --------------------------------------------------------------------------- overview
def test_total_counts_each_sample_id_once():
    t = tables(sample=[sample("e1"), sample(" E1 "), sample(2.0), sample("2"), sample(None), sample("")])
    assert bench.workforce_overview(t, TODAY)["total_employees"] == 2


def test_groups_are_disjoint_and_come_from_the_ops_dump():
    t = tables(
        sample=[
            sample("NB"), sample("BOTH"), sample("BILL", employee_status="Support"),
            sample("OPSSUP"), sample("LEAD", employee_status="Corporate Leadership"),
            sample("DG", business_unit="Data Governance", practice="Data Governance"),
            sample("DG_BU_ONLY", business_unit="Data Governance"),
            sample("PLAIN", employee_status="Deployed"),
        ],
        ops=[
            ops("NB", "nb-bench "), ops("BOTH", "BILLABLE"), ops("BOTH", "NB-BENCH"), ops("BILL", "Billable"),
            ops("OPSSUP", "Support"), ops("NOT_IN_SAMPLE", "BILLABLE"),
        ],
    )
    groups = bench.classify(t)
    assert groups["non_billable"] == {"NB", "BOTH"}
    assert groups["billable"] == {"BILL"}
    assert groups["support"] == {"OPSSUP", "LEAD", "DG"}
    overview = bench.workforce_overview(t, TODAY)
    assert (overview["total_employees"], overview["billable"], overview["non_billable"], overview["support"]) == (8, 1, 2, 3)


def test_data_governance_practice_may_come_from_the_ops_dump():
    t = tables(sample=[sample("E1", business_unit="Data Governance")], ops=[ops("E1", None, "Data Governance")])
    assert bench.classify(t)["support"] == {"E1"}


# --------------------------------------------------------------------------- table
def test_only_non_billable_people_in_the_sample_are_listed():
    t = tables(sample=[sample("E1"), sample("E2")], ops=[ops("E1", "NB-BENCH"), ops("E2", "BILLABLE"), ops("E3", "NB-BENCH")])
    data = bench.non_billable_employees(t, NOW)
    assert [p["key"] for p in data["employees"]] == ["E1"]
    assert not any("not in the project sample" in w for w in data["warnings"])


def test_most_frequent_value_wins_and_ties_are_stable():
    rows = [sample("E1", business_unit=u, practice=p) for u, p in (("Zeta", "Beta"), ("Zeta", "Alpha"), ("Alpha", None))]
    for order in (rows, rows[::-1]):
        person = one(sample=order)
        assert (person["business_unit"], person["primary_practice"]) == ("Zeta", "Alpha")


def test_directory_comes_before_the_sample_for_name_and_location():
    rows = [sample("E1", name="Sample Name", location="Sample Place")]
    directory = {"emp_id": "E1", "name": "Directory Name", "residing_location": "Home City", "working_location": "Office"}
    person = one(sample=rows, directory=[directory])
    assert (person["name"], person["location"]) == ("Directory Name", "Home City")
    assert one(sample=rows, directory=[{**directory, "residing_location": " "}])["location"] == "Office"
    person = one(sample=rows)
    assert (person["name"], person["location"]) == ("Sample Name", "Sample Place")


@pytest.mark.parametrize(
    "start,days",
    [
        (date(2026, 3, 18), 0),  # today
        (date(2026, 3, 17), 1),
        (date(2026, 3, 13), 3),  # Friday to Wednesday: Mon, Tue, Wed
        (date(2026, 3, 14), 3),  # Saturday
        (date(2026, 3, 15), 3),  # Sunday
        (date(2026, 3, 4), 10),  # two full weeks
        (date(2025, 3, 18), 261),
    ],
)
def test_bench_days_are_weekdays(start, days):
    assert one(sample=[sample("E1", bench_start=start)])["bench_days"] == days


def test_latest_start_that_has_arrived_is_used():
    rows = [sample("E1", bench_start=d) for d in ("2026-01-05", "13-Mar-2026", "2026-04-01", "not a date")]
    person = one(sample=rows)
    assert (person["bench_since"], person["bench_days"], person["aging"]) == ("2026-03-13", 3, "0-30")


@pytest.mark.parametrize(
    "value",
    [
        date(2026, 3, 4), datetime(2026, 3, 4, 8), "2026-03-04", "2026-03-04 00:00:00.000", "2026-03-04T00:00:00Z",
        "2026/03/04", "04-03-2026", "04/03/2026", "4.3.2026", "04/03/26", "04/03/2026 12:00:00 AM", "4-Mar-2026",
        "04 March 2026", "Mar 4, 2026", "20260304", 20260304, 46085, "46085.0",
    ],
)
def test_date_layouts(value):
    assert bench.parse_date(value) == date(2026, 3, 4)


@pytest.mark.parametrize("value", ["", None, "TBD", "31/02/2026", "99999", 12, "2026-13-01"])
def test_unusable_dates(value):
    assert bench.parse_date(value) is None


def test_number_order_is_read_from_the_whole_column():
    assert bench.reads_month_first(["3/4/2026", "3/17/2026 12:00:00 AM"]) is True
    assert bench.reads_month_first(["3/4/2026", "17/3/2026"]) is False
    assert bench.reads_month_first(["3/4/2026"]) is False
    rows = [sample("E1", bench_start="3/13/2026"), sample("E1", bench_start="1/2/2026")]
    assert one(sample=rows)["bench_since"] == "2026-03-13"


def test_each_column_takes_its_source_then_its_fallback():
    rows = [sample("E1", name="Sample Name", business_unit="Unit S", practice="Practice S", total_exp="4 years 6 months",
                   comments="Source note", employee_status="True Bench", location="Sample Place", bench_start=date(2026, 3, 8))]
    directory = [{"emp_id": "e1 ", "name": "Directory Name", "residing_location": None, "working_location": "Office"}]
    saved = [{"emp_id": "E1", "status": None, "sub_status": None, "remarks": "Saved note", "updated_at": datetime(2026, 3, 1)}]
    person = one(sample=rows, directory=directory, management=saved)
    expected = {
        "code": "e1", "name": "Directory Name", "bench_days": 8, "location": "Office", "total_experience_years": 4.5,
        "business_unit": "Unit S", "primary_practice": "Practice S", "status": "NB-Exclude", "sub_status": "Not recorded",
        "remarks": "Saved note",
    }
    assert {k: person[k] for k in expected} == expected
    fallback = one(sample=rows)
    assert (fallback["code"], fallback["name"], fallback["location"], fallback["remarks"]) == (
        "E1", "Sample Name", "Sample Place", "Source note",
    )


def test_blank_bench_days_are_explained():
    def warnings(sample_rows, **extra):
        t = tables(sample=sample_rows, ops=[ops("E1", "NB-BENCH")])
        for name, value in extra.items():
            setattr(t, name, value)
        return " ".join(bench.non_billable_employees(t, NOW)["warnings"])

    assert "[Bench Start Date] is empty" in warnings([sample("E1")])
    assert warnings([sample("E1", bench_start="#N/A")]) == ""
    assert "later than today" in warnings([sample("E1", bench_start="2027-01-01")])
    assert warnings([sample("E1", bench_start=date(2026, 3, 1))]) == ""
    missing = warnings([sample("E1")], columns={**COLUMNS, "bench_start": None}, date_like_columns=["Joining Date"])
    assert "Joining Date" in missing


@pytest.mark.parametrize("stored", [None, "", "--", "-", "\u2014", "  --  "])
def test_a_missing_business_unit_is_unassigned(stored):
    assert one(sample=[sample("E1", business_unit=stored)])["business_unit"] == "Unassigned"


def test_a_real_business_unit_beats_placeholders():
    rows = [sample("E1", business_unit=unit) for unit in ("--", "--", "Unit B")]
    assert one(sample=rows)["business_unit"] == "Unit B"


@pytest.mark.parametrize(
    "stored,shown",
    [
        ("TMT-1", "TMT 1"), ("TMT 1", "TMT 1"), (" tmt - 1 ", "TMT 1"), ("TMT\u20131", "TMT 1"), ("TMT  2", "TMT 2"),
        ("TMT-2", "TMT 2"), ("TMT-10", "TMT-10"), ("TMT-3", "TMT-3"), ("Non-TMT 1", "Non-TMT 1"),
    ],
)
def test_tmt_spellings_are_one_unit(stored, shown):
    assert one(sample=[sample("E1", business_unit=stored)])["business_unit"] == shown


def test_merged_units_are_counted_together():
    units = {"E1": ["TMT-1"], "E2": ["TMT 1"], "E3": ["TMT-2"], "E4": ["TMT 2"], "E5": ["Other", "TMT-1", "TMT 1"]}
    t = tables(
        sample=[sample(code, business_unit=unit) for code, values in units.items() for unit in values],
        ops=[ops(code, "NB-BENCH") for code in units],
    )
    listed = [p["business_unit"] for p in bench.non_billable_employees(t, NOW)["employees"]]
    assert (listed.count("TMT 1"), listed.count("TMT 2"), len(listed)) == (3, 2, 5)


@pytest.mark.parametrize("stored", [None, "", "--", "\u2014", "Not Recorded", "not recorded"])
def test_a_missing_practice_is_unassigned(stored):
    assert one(sample=[sample("E1", practice=stored)])["primary_practice"] == "Unassigned"


def test_a_real_practice_beats_placeholders():
    rows = [sample("E1", practice=practice) for practice in ("--", "Not Recorded", "Practice B")]
    assert one(sample=rows)["primary_practice"] == "Practice B"


def test_no_bench_start_means_unknown_days():
    person = one()
    assert (person["bench_days"], person["bench_since"], person["aging"]) == (None, None, None)


@pytest.mark.parametrize(
    "days,bucket",
    [(0, "0-30"), (30, "0-30"), (31, "31-60"), (60, "31-60"), (61, "61-90"), (90, "61-90"), (91, "91+"), (400, "91+")],
)
def test_aging_ranges(days, bucket):
    assert bench.aging_bucket(days) == bucket


@pytest.mark.parametrize(
    "text,years",
    [("5", 5.0), (7.25, 7.2), ("5.5 Yrs", 5.5), ("5 years 6 months", 5.5), ("18 months", 1.5), ("3+ years", 3.0),
     ("", None), (None, None), ("senior", None), ("200", None)],
)
def test_total_experience_parsing(text, years):
    assert bench.parse_experience(text) == years


def saved_row(status=None, sub_status=None, code="E1"):
    return {"emp_id": code, "status": status, "sub_status": sub_status, "remarks": None, "updated_at": datetime(2026, 3, 1)}


@pytest.mark.parametrize(
    "source,status,sub",
    [
        ("True Bench", "True Bench", "Available"),
        ("Profile Shared with Client", "True Bench", "Blocked for Evaluation"),
        ("BU Bench", "BU Bench", "BU Bench"),
        ("Internal Projects", "BU Bench", "Internal Projects"),
        ("Maternity Leave", "BU Bench", "Maternity Leave"),
        ("Maternity Leave Mat", "BU Bench", "Maternity Leave"),
        ("Notice Period", "BU Bench", "Notice Period"),
        ("Serving Notice", "BU Bench", "Notice Period"),
        ("Billed", "BU Bench", "Billed"),
        ("To Be Billed", "BU Bench", "To Be Billed"),
        ("  profile-shared_with CLIENT. ", "True Bench", "Blocked for Evaluation"),
        ("tobebilled", "BU Bench", "To Be Billed"),
        ("Non-Bench-Pool", "NB-Exclude", "Not recorded"),
        ("NB-Bench", "NB-Exclude", "Not recorded"),
        ("Long Leave", "NB-Exclude", "Not recorded"),
        ("Not Billed", "NB-Exclude", "Not recorded"),
        ("", "NB-Exclude", "Not recorded"),
        (None, "NB-Exclude", "Not recorded"),
    ],
)
def test_source_status_map(source, status, sub):
    person = one(sample=[sample("E1", employee_status=source)])
    assert (person["status"], person["sub_status"], person["status_saved"]) == (status, sub, False)


@pytest.mark.parametrize(
    "saved,sub,expected",
    [
        ("True Bench", "Available", ("True Bench", "Available")),
        ("True Bench", "True Bench", ("True Bench", "Available")),  # older records
        ("true bench", "profile shared with client", ("True Bench", "Blocked for Evaluation")),
        ("BU Bench", "True Bench", ("BU Bench", "True Bench")),  # only True Bench records are rewritten
        ("BU Bench", "Training", ("BU Bench", "Training")),
        ("Non-Bench-Pool", None, ("NB-Exclude", "Not recorded")),
        ("NB-Exclude", "Technical COE", ("NB-Exclude", "Technical COE")),
        ("Internal Projects", None, ("NB-Exclude", "Not recorded")),  # not one of the saved values
        (None, "Training", ("NB-Exclude", "Training")),  # a record decides both, even with no status
    ],
)
def test_a_saved_record_decides_status_and_sub_status(saved, sub, expected):
    person = one(sample=[sample("E1", employee_status="Billed")], management=[saved_row(saved, sub)])
    assert (person["status"], person["sub_status"], person["status_saved"]) == (*expected, True)
    assert person["recorded_status"] == saved


def test_the_most_frequent_source_status_is_mapped():
    rows = [sample("E1", employee_status=s) for s in ("Billed", "True Bench", "True Bench")]
    assert one(sample=rows)["status"] == "True Bench"
    rows = [sample("E1", employee_status=s) for s in ("Deployed", "Deployed", "BU Bench")]
    assert one(sample=rows)["status"] == "NB-Exclude"


def test_status_comes_from_the_source_until_saved():
    rows = [sample("E1", employee_status="True Bench", comments="Source note")]
    person = one(sample=rows)
    assert (person["status"], person["sub_status"], person["remarks"], person["block_eligible"]) == (
        "True Bench", "Available", "Source note", True,
    )
    held = one(sample=rows, management=[saved_row("True Bench", "Blocked for Evaluation")])
    assert (held["block_eligible"], held["remarks"]) == (False, "Source note")  # empty saved remarks fall back


def test_the_three_statuses_add_up_to_the_table(client):
    data = client.get("/api/bench-management/non-billable-employees").json()
    counts = [sum(p["status"] == s for p in data["employees"]) for s in data["statuses"]]
    assert sum(counts) == len(data["employees"]) and all(counts)


def test_every_listed_person_is_in_exactly_one_of_the_three():
    statuses = ("True Bench", "Billed", "Long Leave", None, "NB-Bench")
    codes = [f"E{n}" for n in range(len(statuses))]
    t = tables(
        sample=[sample(code, employee_status=status) for code, status in zip(codes, statuses)],
        ops=[ops(code, "NB-BENCH") for code in codes],
    )
    data = bench.non_billable_employees(t, NOW)
    assert data["total_status"] == "NB-Bench" and data["statuses"] == ["True Bench", "BU Bench", "NB-Exclude"]
    counts = [sum(p["status"] == s for p in data["employees"]) for s in data["statuses"]]
    assert counts == [1, 1, 3] and sum(counts) == data["overview"]["non_billable"]


@pytest.mark.parametrize(
    "values,active",
    [
        ({}, True),
        ({"expires_at": TODAY}, True),  # a date lasts to the end of the day
        ({"expires_at": datetime(2026, 3, 18)}, True),
        ({"expires_at": datetime(2026, 3, 18, 9, 0)}, False),
        ({"expires_at": date(2026, 3, 17)}, False),
        ({"released_at": datetime(2026, 3, 17)}, False),
    ],
)
def test_only_unreleased_unexpired_blocks_show(values, active):
    person = one(
        sample=[sample("E1", employee_status="True Bench")],
        management=[SAVED_AVAILABLE],
        blocks=[block("E1", **values)],
        directory=[{"emp_id": "L1", "name": "Lead Name", "residing_location": None, "working_location": None}],
    )
    assert (person["block"] is not None) is active
    assert person["block_eligible"] is (not active)
    if active:
        assert person["block"]["account_lead"] == "Lead Name"


def test_skills_keep_the_highest_level():
    skills = [{"emp_id": "E1", "primary_skills": "Python, SQL", "secondary_skills": "sql; Spark", "tertiary_skills": None, "other_skills": "Excel"}]
    assert one(skills=skills)["skills"] == [
        {"name": "Python", "level": "Primary"}, {"name": "SQL", "level": "Primary"},
        {"name": "Spark", "level": "Secondary"}, {"name": "Excel", "level": "Other"},
    ]


def test_missing_source_columns_are_reported():
    t = BenchTables(sample=[sample("E1")], ops=[ops("E1", "NB-BENCH")], columns={"employee_status": None, "bench_start": None})
    warnings = " ".join(bench.non_billable_employees(t, NOW)["warnings"])
    assert "bench start date column" in warnings and "employee status column" in warnings


# --------------------------------------------------------------------------- loading
class FakeAzure:
    """Answers the fixed queries with made-up rows and records what was asked."""

    def __init__(self, columns):
        self.columns, self.queries = columns, []

    def __call__(self, query, parameters=None):
        self.queries.append((query, parameters))
        if "INFORMATION_SCHEMA" in query:
            return [{"column_name": c} for c in self.columns]
        if "ProjectEmployeeSample" in query:
            return [sample("E1", employee_status="True Bench")]
        if "DG_OPS_Dump" in query:
            return [ops("E1", "NB-BENCH")]
        return []


def test_load_uses_the_columns_found_in_the_table(monkeypatch):
    fake = FakeAzure(["Emp ID", "Employee Status", "BenchStartDate"])
    monkeypatch.setattr(bench_data, "fetch_rows", fake)
    loaded = bench_data.load_from_database()
    assert loaded.columns == {"employee_status": "Employee Status", "bench_start": "BenchStartDate", "location": None}
    assert fake.queries[0][1] == ("rv1_copy", "ProjectEmployeeSample")
    project = fake.queries[1][0]
    assert "[Employee Status]" in project and "[BenchStartDate]" in project and "location = NULL" in project


def test_the_exactly_named_status_column_is_preferred(monkeypatch):
    monkeypatch.setattr(bench_data, "fetch_rows", FakeAzure(["Employee_Status", "EmployeeStatus", "employee-status"]))
    assert bench_data.load_from_database().columns["employee_status"] == "EmployeeStatus"


@pytest.mark.parametrize(
    "names,chosen",
    [
        (["bench_start_date"], "bench_start_date"),
        (["Bench  Start-Date"], "Bench  Start-Date"),
        (["Bench End Date", "Date Moved To Bench"], "Date Moved To Bench"),
        (["Bench Date Updated", "Bench Start Dt"], "Bench Start Dt"),
        (["Joining Date", "Bench Status", "Bench End Date"], None),
    ],
)
def test_bench_start_column_discovery(monkeypatch, names, chosen):
    monkeypatch.setattr(bench_data, "fetch_rows", FakeAzure(names))
    assert bench_data.load_from_database().columns["bench_start"] == chosen


def test_every_query_only_reads_the_described_tables(monkeypatch):
    fake = FakeAzure(["EmployeeStatus"])
    monkeypatch.setattr(bench_data, "fetch_rows", fake)
    bench_data.load_from_database()
    allowed = {"ProjectEmployeeSample", "DG_OPS_Dump", "skills", "EmployeeManagementDetails", "EmployeeList", "Location", "BenchEmployeeBlock"}
    for query, _ in fake.queries:
        assert query.strip().upper().startswith("SELECT")
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|EXEC)\b", query, re.IGNORECASE)
        assert "mail" not in query.lower()
    used = {name for query, _ in fake.queries for name in re.findall(r"rv1_copy\.(\w+)", query)}
    assert used == allowed
    assert bench_sql.schema() == "rv1_copy"


# --------------------------------------------------------------------------- API
@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(service, "data_source", lambda: "demo")
    bench_data.clear_cache()
    yield TestClient(app)
    bench_data.clear_cache()


def test_endpoints_agree_with_each_other(client):
    overview = client.get("/api/bench-management/workforce-overview").json()
    data = client.get("/api/bench-management/non-billable-employees").json()
    assert overview["non_billable"] == len(data["employees"]) > 0
    assert overview["billable"] + overview["non_billable"] + overview["support"] <= overview["total_employees"]
    assert any(p["block"] for p in data["employees"])
    assert data["warnings"] == []


def test_export_follows_the_filters(client):
    response = client.get("/api/bench-management/non-billable-employees/export.xlsx", params={"age": "91+", "st": "True Bench", "q": "demo"})
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as book:
        text = "".join(book.read(n).decode() for n in book.namelist() if n.endswith(".xml"))
        assert not any(n.startswith("xl/externalLinks") for n in book.namelist())
    assert "Days on bench: 91+ days" in text and "Status: True Bench" in text and "<f>" not in text


def test_filters_combine():
    people = bench.non_billable_employees(bench_data.demo_tables(TODAY), NOW)["employees"]
    unit = people[0]["business_unit"]
    picked = bench.filter_employees(people, business_units={unit}, aging={"0-30"})
    assert all(p["business_unit"] == unit and p["aging"] == "0-30" for p in picked)
    assert bench.filter_employees(people, query=people[0]["code"]) == [people[0]]


def test_database_failure_gives_a_safe_message(monkeypatch):
    def fail(query, parameters=None):
        raise DatabaseError("server details that must not leak")

    monkeypatch.setattr(service, "data_source", lambda: "azure")
    monkeypatch.setattr(bench_data, "fetch_rows", fail)
    bench_data.clear_cache()
    response = TestClient(app).get("/api/bench-management/non-billable-employees")
    assert response.status_code == 503
    assert "leak" not in response.text
    assert bench_data._state["tables"] is None


def test_azure_path_serves_rows_from_the_queries(monkeypatch):
    monkeypatch.setattr(service, "data_source", lambda: "azure")
    monkeypatch.setattr(bench_data, "fetch_rows", FakeAzure(["EmployeeStatus", "Bench Start Date"]))
    bench_data.clear_cache()
    api = TestClient(app)
    overview = api.get("/api/bench-management/workforce-overview").json()
    assert (overview["total_employees"], overview["non_billable"]) == (1, 1)
    [person] = api.get("/api/bench-management/non-billable-employees").json()["employees"]
    assert (person["status"], person["sub_status"]) == ("True Bench", "Available")
    bench_data.clear_cache()


def test_employees_are_listed_by_status_then_name():
    people = {
        "E1": ("alan", "NB-Exclude"), "E2": ("charlie", "True Bench"), "E3": ("Bravo", "BU Bench"),
        "E4": ("delta", "BU Bench"), "E5": ("Zed", "True Bench"), "E6": ("Aaron", "NB-Exclude"),
    }
    t = tables(
        sample=[
            sample(code, name=name, employee_status=status, bench_start=date(2026, 1, 1) if code == "E1" else None)
            for code, (name, status) in people.items()
        ],
        ops=[ops(code, "NB-BENCH") for code in people],
    )
    listed = [p["name"] for p in bench.non_billable_employees(t, NOW)["employees"]]
    assert listed == ["charlie", "Zed", "Bravo", "delta", "Aaron", "alan"]


def test_the_non_billable_card_is_the_number_of_table_rows():
    """Messy IDs, repeated rows and people outside the sample must not separate the two."""
    t = tables(
        sample=[
            sample("e1"), sample(" E1 "), sample(2.0), sample("2"), sample("E3"), sample("E4"), sample("E5"), sample(None),
        ],
        ops=[
            ops("E1", "NB-BENCH"), ops("e1 ", "nb-bench"), ops("2", "NB-Bench"), ops("E3", "BILLABLE"),
            ops("E3", "NB-BENCH"), ops("E4", "BILLABLE"), ops("GONE", "NB-BENCH"), ops(None, "NB-BENCH"),
        ],
    )
    data = bench.non_billable_employees(t, NOW)
    listed = len(data["employees"])
    assert listed == 3 == data["overview"]["non_billable"] == bench.workforce_overview(t, TODAY)["non_billable"]
    assert len({p["key"] for p in data["employees"]}) == listed
    assert sum(sum(p["status"] == s for p in data["employees"]) for s in data["statuses"]) == listed


def test_the_cards_travel_with_the_table(client):
    data = client.get("/api/bench-management/non-billable-employees").json()
    assert data["overview"]["non_billable"] == len(data["employees"])
    assert data["overview"] == client.get("/api/bench-management/workforce-overview").json()


# --------------------------------------------------------------------------- read-only guarantee
from app.rv import read_only  # noqa: E402


@pytest.mark.parametrize(
    "query",
    [
        "INSERT INTO t VALUES (1)",
        "UPDATE t SET a = 1",
        "DELETE FROM t",
        "MERGE t USING s ON 1=1 WHEN MATCHED THEN DELETE;",
        "DROP TABLE t",
        "EXEC sp_who",
        "SELECT * FROM t; DELETE FROM t",
        "SELECT * INTO copy FROM t",
        "WITH x AS (SELECT 1) DELETE FROM t",
        "SELECT 1 FROM t WHERE 1=1 UPDATE t SET a = 1",
        "/* hi */ TRUNCATE TABLE t",
        "SELECT * FROM OPENROWSET('x','y','z')",
        "SELECT xp_cmdshell('dir')",
        "",
    ],
)
def test_the_guard_refuses_anything_but_a_plain_select(query):
    with pytest.raises(read_only.ReadOnlyViolation):
        read_only.assert_read_only(query)


def test_the_guard_allows_selects_even_with_command_words_in_names_or_text():
    query = "SELECT [Update Date], note = 'delete me; drop it' FROM s.t -- insert later"
    assert read_only.assert_read_only(query) == query


def test_every_bench_query_passes_the_guard():
    for name in ("OPS_DUMP", "SKILLS", "MANAGEMENT", "DIRECTORY", "UNRELEASED_BLOCKS", "TABLE_COLUMNS"):
        read_only.assert_read_only(bench_sql.render(getattr(bench_sql, name)))
    read_only.assert_read_only(bench_sql.render(bench_sql.PROJECT_SAMPLE, status="[S]", bench_start="NULL", location="NULL"))


def test_the_bench_database_call_is_guarded_before_anything_is_sent(monkeypatch):
    import app.database as database

    sent = []
    monkeypatch.setattr(database, "fetch_read_only", lambda q, p=None: sent.append(q) or [])
    bench_data.fetch_rows("SELECT 1")
    with pytest.raises(read_only.ReadOnlyViolation):
        bench_data.fetch_rows("DELETE FROM rv1_copy.skills")
    assert sent == ["SELECT 1"]


def test_the_schema_comes_from_the_environment_and_is_checked(monkeypatch):
    monkeypatch.setenv("RV_BENCH_SCHEMA", "prod_rv")
    assert "FROM prod_rv.DG_OPS_Dump" in bench_sql.render(bench_sql.OPS_DUMP)
    monkeypatch.setenv("RV_BENCH_SCHEMA", "x; DROP TABLE y")
    with pytest.raises(read_only.ReadOnlyViolation):
        bench_sql.schema()


def test_bench_code_never_uses_the_general_database_runners():
    import pathlib

    root = pathlib.Path(bench_data.__file__).parent
    for name in ("bench.py", "bench_data.py", "bench_sql.py"):
        text = (root / name).read_text(encoding="utf-8")
        assert "fetch_all" not in text and "app.database import fetch_rows" not in text and "cursor.execute" not in text
