"""Read-only queries for Bench Management (schema rv1_copy). Only SELECTs; nothing here writes.

Only the columns the page shows or classifies with are read. Email addresses, roles, designations
and the activity log belong to the block and edit actions, which are not built (read-only).
"""

SCHEMA = "rv1_copy"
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
FROM rv1_copy.ProjectEmployeeSample
"""

OPS_DUMP = """
SELECT emp_id = Employee_Code, ops_status = [OPS status], practice = [Primary Practice]
FROM rv1_copy.DG_OPS_Dump
"""

SKILLS = """
SELECT emp_id = [Employee Code], primary_skills = [PRIMARY SKILLS], secondary_skills = [SECONDARY SKILLS],
       tertiary_skills = [TERTIARY SKILLS], other_skills = [Other skills]
FROM rv1_copy.skills
"""

MANAGEMENT = """
SELECT emp_id = Employee_Code, status = [Status], sub_status = [Sub_Status], remarks = [Remarks],
       updated_at = [Updated_At]
FROM rv1_copy.EmployeeManagementDetails
"""

DIRECTORY = """
SELECT emp_id = d.EmployeeID, name = d.EmployeeName, residing_location = d.ResidingLocation,
       working_location = l.WorkingLocation
FROM rv1_copy.EmployeeList AS d
LEFT JOIN rv1_copy.Location AS l ON l.LocationID = d.LocationID
"""

UNRELEASED_BLOCKS = """
SELECT block_id = BlockID, emp_id = EmployeeID, business_unit = BusinessUnit,
       lead_id = AccountLeadEmployeeID, reason = Reason, expires_at = ExpiresAt,
       created_at = CreatedAt, released_at = ReleasedAt
FROM rv1_copy.BenchEmployeeBlock
WHERE ReleasedAt IS NULL
"""
