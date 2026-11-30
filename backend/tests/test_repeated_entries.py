"""Only true copies of a Project Track row are flagged. Synthetic data only."""

from __future__ import annotations

from datetime import date

import pytest

from app.rv import engine as e, views as v
from tests.test_engine import hr, pt, snap

NOV, DEC = 202611, 202612


def flagged(*rows):
    s = snap(list(rows), [hr("e1"), hr("e2")])
    return {(m.key, m.month) for m in s.employee_months.values() if m.repeated}


def test_an_exact_copy_is_flagged_and_its_hours_still_count():
    s = snap([pt("e1", NOV, 100.0, row_id="a"), pt("e1", NOV, 100.0, row_id="b")], [hr("e1")])
    nov = s.employee_months[("E1", NOV)]
    assert (nov.planned, nov.remaining, nov.status) == (200.0, -24.0, e.OVER_ALLOCATED)
    (entry,) = nov.repeated
    assert (entry.hours, entry.total) == ((100.0, 100.0), 200.0)


@pytest.mark.parametrize("change", [
    {"effort": 40.0},
    {"project": "P2"},
    {"proposal": 2},
    {"sub": "B"},
    {"contract": "T&M - Hrs"},
    {"start_date": date(2026, 11, 16)},
    {"end_date": date(2026, 11, 15)},
])
def test_rows_that_differ_in_any_field_are_not_flagged(change):
    base = {"effort": 60.0}
    assert flagged(pt("e1", NOV, **base), pt("e1", NOV, **{**base, **change})) == set()


def test_rows_for_different_weeks_of_a_month_are_not_flagged():
    first, second = pt("e1", NOV, 40.0), pt("e1", NOV, 40.0)
    second["month_key"] = date(2026, 11, 8)
    assert flagged(first, second) == set()


def test_other_months_other_people_and_empty_rows_are_not_flagged():
    assert flagged(pt("e1", NOV, 40.0), pt("e1", DEC, 40.0), pt("e2", NOV, 40.0)) == set()
    assert flagged(pt("e1", NOV, 0.0), pt("e1", NOV, 0.0), pt("e2", NOV, None), pt("e2", NOV, None)) == set()


def test_only_the_copies_are_listed_when_other_rows_sit_beside_them():
    rows = [pt("e1", NOV, 30.0), pt("e1", NOV, 30.0), pt("e1", NOV, 50.0)]
    s = snap(rows, [hr("e1"), hr("e2")])
    matrix = {r["code"]: r for r in v.availability_matrix(s, v.Filters())["rows"]}
    assert matrix["e1"]["repeated_months"] == ["Nov 2026"] and matrix["e2"]["repeated_months"] == []
    assert [c["repeated"] for c in matrix["e1"]["cells"][:2]] == [True, False]
    (listed,) = v.employee_detail(s, "e1")["repeated_entries"]
    assert (listed["label"], listed["hours"], listed["total_hours"]) == ("Nov 2026", [30.0, 30.0], 60.0)
    assert v.employee_detail(s, "e2")["repeated_entries"] == []
