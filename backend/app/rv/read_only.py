"""Hard guard for Bench Management: only a single plain SELECT may ever reach the database.

Every bench query passes through `assert_read_only` before it is sent, whatever the data source or
schema is, so pointing the bench at a production database with write access cannot write to it.
"""

from __future__ import annotations

import re

# Anything that can change data, schema, permissions or server state, or run code on the server.
FORBIDDEN = (
    "INSERT", "UPDATE", "DELETE", "MERGE", "TRUNCATE", "DROP", "ALTER", "CREATE", "RENAME",
    "GRANT", "REVOKE", "DENY", "EXEC", "EXECUTE", "CALL", "INTO", "BULK", "OPENROWSET", "OPENQUERY",
    "OPENDATASOURCE", "WAITFOR", "BACKUP", "RESTORE", "SHUTDOWN", "KILL", "DBCC", "USE", "SET",
    "BEGIN", "COMMIT", "ROLLBACK", "SAVE", "DECLARE", "READTEXT", "WRITETEXT", "UPDATETEXT",
)
_FORBIDDEN = re.compile(r"\b(" + "|".join(FORBIDDEN) + r")\b|\bxp_\w*|\bsp_\w*", re.IGNORECASE)
_SCHEMA_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


class ReadOnlyViolation(Exception):
    """Raised when a bench query is not a single plain SELECT."""


def _code_only(query: str) -> str:
    """The query without comments and quoted text, so keywords inside literals are not mistaken for code."""
    text = re.sub(r"/\*.*?\*/", " ", query, flags=re.DOTALL)
    text = re.sub(r"--[^\n]*", " ", text)
    text = re.sub(r"'(?:[^']|'')*'", "''", text)
    return re.sub(r"\[[^\]]*\]", "[]", text)  # bracketed names such as [Update Date] are names, not commands


def assert_read_only(query: str) -> str:
    code = _code_only(query).strip()
    if not re.match(r"SELECT\b", code, re.IGNORECASE):
        raise ReadOnlyViolation("Bench queries must start with SELECT.")
    if ";" in code:
        raise ReadOnlyViolation("Bench queries must be a single statement.")
    found = _FORBIDDEN.search(code)
    if found:
        raise ReadOnlyViolation(f"Bench queries may only read; found {found.group(0).upper()}.")
    return query


def safe_schema(name: str) -> str:
    """A schema name usable inside SQL: letters, digits and underscores only."""
    if not _SCHEMA_NAME.match(name or ""):
        raise ReadOnlyViolation("RV_BENCH_SCHEMA must contain only letters, digits and underscores.")
    return name
