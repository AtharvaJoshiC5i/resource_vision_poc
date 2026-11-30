"""Talent Pool export (.xlsx): the bench table as filtered on the page, plus how it was derived."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any

import xlsxwriter

from app.rv.exports.xlsx import (
    BAND,
    CANVAS,
    DATE_FMT,
    FAINT,
    HAIRLINE,
    INDIGO,
    INK,
    INK_SOFT,
    MUTED,
    PRIMARY,
    SURFACE,
    WARNING_INK,
    WARNING_SOFT,
    _Formats,
    _header_row,
    _page_setup,
    _put,
)

STATUS_COLOURS = {"ready": ("#FCEEE4", WARNING_INK), "future": ("#EEE5FA", INDIGO)}
COLUMNS: list[tuple[str, float]] = [
    ("Employee ID", 13), ("Employee Name", 26), ("Bench Days", 11), ("Location", 16), ("Total Exp", 10),
    ("Current BU", 28), ("Primary Skill", 26), ("Status", 16), ("Sub-Status", 13), ("Remarks", 16),
    ("Bench since", 13), ("Skills", 48),
]


def build_bench_workbook(bench: dict[str, Any], people: list[dict[str, Any]], filters: list[str], generated_at: datetime) -> bytes:
    buffer = io.BytesIO()
    wb = xlsxwriter.Workbook(buffer, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False, "strings_to_numbers": False})
    wb.set_properties({"title": "Talent Pool", "author": "Resource Vision", "category": "Internal", "created": generated_at})
    F = _Formats(wb)

    ws = wb.add_worksheet("Talent Pool")
    ws.set_tab_color(PRIMARY)
    ws.set_column(0, 0, 2.5)
    for i, (_, width) in enumerate(COLUMNS, start=1):
        ws.set_column(i, i, width)
    last = len(COLUMNS)

    ws.set_row(1, 28)
    _put(ws, 1, 1, last - 3, "Available (Bench) Talent", F(font_size=17, bold=True, font_color=INK))
    _put(ws, 1, last - 2, last, f"As of {bench['month_label']}", F(font_size=10, bold=True, font_color=INK, align="right"))
    subtitle = f"{len(people)} employees  |  derived from Project Track hours and ZingHR  |  generated {generated_at:%d %b %Y, %H:%M}"
    _put(ws, 2, 1, last, subtitle, F(font_size=9.5, font_color=MUTED))
    ws.set_row(3, 3)
    for c in range(1, last + 1):
        ws.write_blank(3, c, None, F(bg_color=PRIMARY))
    row = 5
    _put(ws, row, 1, last, "Filters: " + ("; ".join(filters) if filters else "none"), F(font_size=9, font_color=INK_SOFT))
    row += 2

    head = row
    _header_row(ws, F, head, [name for name, _ in COLUMNS], 1, {2, 4})
    row += 1
    for i, p in enumerate(people):
        ws.set_row(row, 19)
        base = dict(font_size=9.5, bottom=1, bottom_color=HAIRLINE, bg_color=BAND if i % 2 else SURFACE)
        ws.write_string(row, 1, p["code"] or "", F(base, indent=1, font_color=MUTED))
        ws.write_string(row, 2, p["name"] or "", F(base, indent=1, font_color=INK, bold=True))
        if p["bench_days"] is None:
            ws.write_string(row, 3, "—", F(base, align="right", font_color=FAINT))
        else:
            ws.write_number(row, 3, p["bench_days"], F(base, num_format="0", font_color=INK))
        ws.write_string(row, 4, p["location"] or "—", F(base, indent=1))
        if p["total_experience_years"] is None:
            ws.write_string(row, 5, "—", F(base, align="right", font_color=FAINT))
        else:
            ws.write_number(row, 5, p["total_experience_years"], F(base, num_format='0.0 "yrs"', font_color=INK))
        ws.write_string(row, 6, p["business_unit"], F(base, indent=1))
        ws.write_string(row, 7, p["primary_skill"], F(base, indent=1))
        fill, ink = STATUS_COLOURS.get(p["status"], (CANVAS, INK_SOFT))
        ws.write_string(row, 8, p["status_label"], F(font_size=9, bold=True, bg_color=fill, font_color=ink, indent=1, top=1, top_color=SURFACE, bottom=1, bottom_color=SURFACE))
        ws.write_string(row, 9, "—", F(base, font_color=FAINT, indent=1))
        ws.write_string(row, 10, "—", F(base, font_color=FAINT, indent=1))
        if p["bench_since"]:
            ws.write_datetime(row, 11, datetime.fromisoformat(p["bench_since"]), F(base, num_format=DATE_FMT, font_color=MUTED))
        else:
            ws.write_string(row, 11, p["free_from"] and f"Free from {p['free_from']}" or "—", F(base, font_color=MUTED, indent=1))
        skills = ", ".join(f"{s['name']} ({s['level']})" for s in p["skills"])
        ws.write_string(row, 12, skills or "—", F(base, font_color=INK_SOFT if skills else FAINT, indent=1))
        row += 1
    if people:
        ws.autofilter(head, 1, row - 1, last)
    else:
        _put(ws, row, 1, last, "No employees match these filters.", F(font_size=9.5, font_color=MUTED, indent=1))
        row += 1

    row += 1
    notes = [
        "Bench (Ready): a current employee with no hours recorded this month in Project Track.",
        f"Future Bench: has hours this month but none in the next {bench['future_bench_months']} months"
        + (f" ({bench['future_window_label']})." if bench.get("future_window_label") else "."),
        "Bench Days is estimated: from the 1st of the month after the last month with hours, to the date of export (monthly data). Blank if no hours were ever recorded.",
        "Total Exp is the time since the ZingHR joining date. Experience before joining is not included.",
        "Sub-Status and Remarks need the bench dataset and are not available yet.",
    ]
    for note in notes:
        _put(ws, row, 1, last, note, F(font_size=8.5, font_color=MUTED, indent=1))
        row += 1
    ws.set_row(row + 1, 26)
    _put(ws, row + 1, 1, last, "Internal and confidential. Contains employee records.", F(font_size=9, font_color=WARNING_INK, bg_color=WARNING_SOFT, indent=1))

    ws.freeze_panes(head + 1, 3)
    _page_setup(ws, repeat_to=head)
    ws.print_area(0, 0, row + 1, last)
    wb.close()
    return buffer.getvalue()
