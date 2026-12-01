"""Values the Bench Management rules depend on, kept in one place.

CONFIRMED values come from the owner's description of the page. ASSUMED values were not in that
description: check each one against the real application and correct it here. Nothing else needs to
change when they do.
"""

from __future__ import annotations

# ---------------------------------------------------------------- OPS classification
OPS_NON_BILLABLE = "NB-BENCH"  # CONFIRMED
OPS_BILLABLE = "BILLABLE"  # CONFIRMED

# ASSUMED: an OPS status containing any of these words is a support status.
OPS_SUPPORT_WORDS = ("support", "leadership", "sales", "governance")
# ASSUMED: a project-sample employee status containing any of these words is corporate
# leadership, sales or support.
SAMPLE_SUPPORT_WORDS = ("leadership", "sales", "support")
# CONFIRMED rule, ASSUMED wording: business unit AND primary practice both name Data Governance.
DATA_GOVERNANCE = "data governance"

# ---------------------------------------------------------------- ProjectEmployeeSample columns
# The first name that exists in the table is used. Case, spaces and punctuation are ignored.
STATUS_COLUMNS = ("EmployeeStatus", "Employee Status")  # CONFIRMED
BENCH_START_COLUMNS = (  # ASSUMED
    "Bench Start Date", "Bench Start", "Bench From Date", "Bench Since", "Bench Date",
)
# ASSUMED: if none of those exists, a column naming "bench" and one of these words is used (never an
# end date), trying the words in this order. A column without "bench" in its name is never guessed.
BENCH_START_WORDS = ("start", "from", "since", "date")
LOCATION_COLUMNS = (  # ASSUMED
    "Location", "Employee Location", "Emp Location", "Current Location", "Work Location", "Base Location",
)

# ---------------------------------------------------------------- Business units
# CONFIRMED: "TMT-1" and "TMT 1" are one unit, shown as "TMT 1", and likewise for TMT 2. Each pair is
# (pattern for the whole value, ignoring case; the name shown).
BUSINESS_UNIT_ALIASES = (
    (r"TMT[\s\-\u2010-\u2015_]*1", "TMT 1"),
    (r"TMT[\s\-\u2010-\u2015_]*2", "TMT 2"),
)

# ---------------------------------------------------------------- Status and Sub-Status
# Everything in this block is CONFIRMED. Values are compared ignoring case, spaces and punctuation.
NB_BENCH = "NB-Bench"  # the pill for everyone in the table
TRUE_BENCH = "True Bench"
BU_BENCH = "BU Bench"
NB_EXCLUDE = "NB-Exclude"  # how the page labels the saved value Non-Bench-Pool
CATEGORIES = (TRUE_BENCH, BU_BENCH, NB_EXCLUDE)  # pill order; everyone has exactly one

AVAILABLE = "Available"
BLOCKED = "Blocked for Evaluation"  # also what the block action writes

# A saved record in EmployeeManagementDetails comes first: its [Status] and [Sub_Status] are used.
# These are the saved status values.
SAVED_STATUS_MAP = {
    TRUE_BENCH: ("True Bench",),
    BU_BENCH: ("BU Bench",),
    NB_EXCLUDE: ("Non-Bench-Pool", "NB-Exclude"),
}
# Older saved True Bench records: Sub-Status as stored -> Sub-Status shown.
LEGACY_TRUE_BENCH_SUB_STATUS = {"True Bench": AVAILABLE, "Profile Shared with Client": BLOCKED}

# With no saved record, the project sample's employee status gives both: value -> (Status, Sub-Status).
SOURCE_STATUS_MAP = {
    "True Bench": (TRUE_BENCH, AVAILABLE),
    "Profile Shared with Client": (TRUE_BENCH, BLOCKED),
    "BU Bench": (BU_BENCH, "BU Bench"),
    "Internal Projects": (BU_BENCH, "Internal Projects"),
    "Maternity Leave": (BU_BENCH, "Maternity Leave"),
    "Maternity Leave Mat": (BU_BENCH, "Maternity Leave"),
    "Notice Period": (BU_BENCH, "Notice Period"),
    "Serving Notice": (BU_BENCH, "Notice Period"),
    "Billed": (BU_BENCH, "Billed"),
    "To Be Billed": (BU_BENCH, "To Be Billed"),
}
DEFAULT_CATEGORY = NB_EXCLUDE  # any other or unrecognised status, including none; Sub-Status blank

# Comments become Remarks.

# ---------------------------------------------------------------- Bench days
# CONFIRMED: weekdays (Monday to Friday) after the latest bench start date that has arrived, up to and
# including today. ASSUMED: holidays are not removed.
# (id, label, lowest day, highest day or None for open-ended)
AGING_BUCKETS: tuple[tuple[str, str, int, int | None], ...] = (
    ("0-30", "0–30 days", 0, 30),
    ("31-60", "31–60 days", 31, 60),
    ("61-90", "61–90 days", 61, 90),
    ("91+", "91+ days", 91, None),
)
