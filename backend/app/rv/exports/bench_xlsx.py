"""Bench Management export (.xlsx): the non-billable table as filtered on the page."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any

import xlsxwriter

from app.rv.exports.xlsx import (
    BAND,
    DATE_FMT,
    FAINT,
    HAIRLINE,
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

COLUMNS: list[tuple[str, float]] = [
    ("Employee ID", 13), ("Employee Name", 26), ("Bench Days", 11), ("Location", 18), ("Total Exp", 10),
    ("Current BU", 28), ("Primary Practice", 26), ("Status", 18), ("Sub-Status", 22), ("Remarks", 34),
    ("Bench since", 13), ("Block", 36), ("Skills", 48),
]


def _block_text(block: dict[str, Any] | None) -> str:
    if not block:
        return ""
    parts = [f"Lead: {block['account_lead']}" if block["account_lead"] else None, block["business_unit"],
             f"until {block['expires_on']}" if block["expires_on"] else None, block["reason"]]
    return "; ".join(p for p in parts if p)


def build_bench_workbook(data: dict[str, Any], people: list[dict[str, Any]], filters: list[str], generated_at: datetime) -> bytes:
    buffer = io.BytesIO()
    wb = xlsxwriter.Workbook(buffer, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False, "strings_to_numbers": False})
    wb.set_properties({"title": "Non-billable employees", "author": "Resource Vision", "category": "Internal", "created": generated_at})
    F = _Formats(wb)

    ws = wb.add_worksheet("Non-billable")
    ws.set_tab_color(PRIMARY)
    ws.set_column(0, 0, 2.5)
    for i, (_, width) in enumerate(COLUMNS, start=1):
        ws.set_column(i, i, width)
    last = len(COLUMNS)

    ws.set_row(1, 28)
    _put(ws, 1, 1, last - 3, "Non-billable employees", F(font_size=17, bold=True, font_color=INK))
    _put(ws, 1, last - 2, last, f"As of {datetime.fromisoformat(data['as_of']):%d %b %Y}", F(font_size=10, bold=True, font_color=INK, align="right"))
    subtitle = f"{len(people)} employees  |  marked non-billable bench in the OPS dump  |  generated {generated_at:%d %b %Y, %H:%M}"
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

        def text(col: int, value: str | None, **extra: Any) -> None:
            style = {**base, "indent": 1, **extra} if value else {**base, "indent": 1, "font_color": FAINT}
            ws.write_string(row, col, value or "\u2014", F(**style))

        def number(col: int, value: float | None, fmt: str) -> None:
            if value is None:
                ws.write_string(row, col, "\u2014", F(**base, align="right", font_color=FAINT))
            else:
                ws.write_number(row, col, value, F(**base, num_format=fmt, font_color=INK))

        text(1, p["code"], font_color=MUTED)
        text(2, p["name"], font_color=INK, bold=True)
        number(3, p["bench_days"], "0")
        text(4, p["location"])
        number(5, p["total_experience_years"], '0.0 "yrs"')
        text(6, p["business_unit"])
        text(7, p["primary_practice"])
        text(8, p["status"])
        text(9, p["sub_status"])
        text(10, p["remarks"])
        if p["bench_since"]:
            ws.write_datetime(row, 11, datetime.fromisoformat(p["bench_since"]), F(**base, num_format=DATE_FMT, font_color=MUTED))
        else:
            text(11, None)
        text(12, _block_text(p["block"]))
        text(13, ", ".join(f"{s['name']} ({s['level']})" for s in p["skills"]), font_color=INK_SOFT)
        row += 1
    if people:
        ws.autofilter(head, 1, row - 1, last)
    else:
        _put(ws, row, 1, last, "No employees match these filters.", F(font_size=9.5, font_color=MUTED, indent=1))
        row += 1

    row += 1
    notes = [
        "Listed: employee IDs marked NB-BENCH in the OPS dump that are also in the project employee sample.",
        "Bench Days counts weekdays after the latest bench start date, up to the date of export. Weekends are excluded; holidays are not.",
        "Status and Sub-Status come from the saved management record where there is one, otherwise they are mapped from the project sample status.",
        "Unrecognised statuses are NB-Exclude with no Sub-Status. Remarks are the saved value, otherwise the project sample comments.",
        *data["warnings"],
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
