"""Read-only queries for Bench Management (schema set by RV_BENCH_SCHEMA). Only SELECTs; nothing here writes.

Only the columns the page shows or classifies with are read. Email addresses, roles, designations
and the activity log belong to the block and edit actions, which are not built (read-only).
"""

DEFAULT_SCHEMA = "rv1_copy"


def schema() -> str:
    """The schema holding the bench tables. Set RV_BENCH_SCHEMA to point the bench at another database."""
    import os

    from app.rv.read_only import safe_schema

    return safe_schema(os.environ.get("RV_BENCH_SCHEMA", DEFAULT_SCHEMA).strip() or DEFAULT_SCHEMA)


def render(query: str, **names: str) -> str:
    """Fill in the schema (and any discovered column names) of a fixed query."""
    return query.format(schema=schema(), **names)

SAMPLE_TABLE = "ProjectEmployeeSample"

TABLE_COLUMNS = """
SELECT column_name = COLUMN_NAME
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ?
"""

# {status}, {bench_start} and {location} are replaced with a bracketed column name discovered in the
# table (only names listed in bench_rules can be chosen) or with NULL.
PROJECT_SAMPLE = """
SELECT emp_id = [Emp ID], business_unit = [BU], practice = [Primary Practice], name = [Emp Name],
       total_exp = [Total Exp], comments = [Comments],
       employee_status = {status}, bench_start = {bench_start}, location = {location}
FROM {schema}.ProjectEmployeeSample
"""

OPS_DUMP = """
SELECT emp_id = Employee_Code, ops_status = [OPS status], practice = [Primary Practice]
FROM {schema}.DG_OPS_Dump
"""

SKILLS = """
SELECT emp_id = [Employee Code], primary_skills = [PRIMARY SKILLS], secondary_skills = [SECONDARY SKILLS],
       tertiary_skills = [TERTIARY SKILLS], other_skills = [Other skills]
FROM {schema}.skills
"""

MANAGEMENT = """
SELECT emp_id = Employee_Code, status = [Status], sub_status = [Sub_Status], remarks = [Remarks],
       updated_at = [Updated_At]
FROM {schema}.EmployeeManagementDetails
"""

DIRECTORY = """
SELECT emp_id = d.EmployeeID, name = d.EmployeeName, residing_location = d.ResidingLocation,
       working_location = l.WorkingLocation
FROM {schema}.EmployeeList AS d
LEFT JOIN {schema}.Location AS l ON l.LocationID = d.LocationID
"""

UNRELEASED_BLOCKS = """
SELECT block_id = BlockID, emp_id = EmployeeID, business_unit = BusinessUnit,
       lead_id = AccountLeadEmployeeID, reason = Reason, expires_at = ExpiresAt,
       created_at = CreatedAt, released_at = ReleasedAt
FROM {schema}.BenchEmployeeBlock
WHERE ReleasedAt IS NULL
"""
