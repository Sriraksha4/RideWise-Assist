
import re
import sqlite3

from db import apply_customer_scope, connect_readonly, table_schema
from llm import complete


ALLOWED_TABLES = {
    "customers",
    "vehicles",
    "bookings",
    "payments",
    "damage_reports",
}

BLOCKED_FUNCTIONS = {
    "load_extension",
    "writefile",
    "readfile",
}


def _make_sql(question, schema, role):
    prompt = f"""
Convert the user's question into ONE SQLite SELECT query.

Return SQL only, with no markdown or explanation.

Available schema:
{schema}

Rules:
- Use only the five listed tables and their listed columns.
- SELECT only. Never use INSERT, UPDATE, DELETE, DROP, ALTER,
  CREATE, PRAGMA, ATTACH, DETACH, or multiple statements.
- Do not guess values.
- Use joins when needed.
- Limit detail rows to 50 unless the user asks for a count or aggregate.
- Dates and timestamps are ISO text values.
- All timestamps are in UTC.
- Money is in Indian Rupees.
- Customer role has already been restricted through scoped TEMP views.
- Never qualify table names with a database name.
- Do not use SQLite internal tables or dangerous functions.

Role: {role}
Question: {question}
"""

    return complete(
        [
            {
                "role": "system",
                "content": (
                    "You generate safe, read-only SQLite queries. "
                    "Output only one SQL statement."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
    )


def validate_select(sql):
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("The generated SQL query is empty.")

    sql = re.sub(
        r"```(?:sql)?|```",
        "",
        sql,
        flags=re.IGNORECASE,
    ).strip()

    sql = sql.rstrip().rstrip(";").strip()

    if not re.match(r"^(SELECT|WITH)\b", sql, flags=re.IGNORECASE):
        raise ValueError("Only SELECT queries are permitted.")

    if ";" in sql or re.search(r"--|/\*|\*/", sql):
        raise ValueError("Only one uncommented SQL statement is permitted.")

    if re.search(r"\b(?:main|temp)\s*\.", sql, flags=re.IGNORECASE):
        raise ValueError("Database-qualified table names are not permitted.")

    table_refs = re.findall(
        r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)",
        sql,
        flags=re.IGNORECASE,
    )
    is_cte_query = bool(re.match(r"^WITH\b", sql, flags=re.IGNORECASE))

    for table in table_refs:
        if table.lower() not in ALLOWED_TABLES and not is_cte_query:
            raise ValueError(f"Table is not allowed: {table}")

    return sql


def _authorizer(role):
    def authorize(action, arg1, arg2, database, source):
        if action in (
            sqlite3.SQLITE_SELECT,
            sqlite3.SQLITE_RECURSIVE,
        ):
            return sqlite3.SQLITE_OK

        if action == sqlite3.SQLITE_FUNCTION:
            function_name = (arg2 or arg1 or "").lower()
            if function_name in BLOCKED_FUNCTIONS:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        if action == sqlite3.SQLITE_READ:
            table = (arg1 or "").lower()
            db_name = (database or "").lower()

            if table not in ALLOWED_TABLES:
                return sqlite3.SQLITE_DENY

            if role == "Customer":
                if db_name == "temp":
                    return sqlite3.SQLITE_OK
                if (
                    db_name == "main"
                    and (source or "").lower() in ALLOWED_TABLES
                ):
                    return sqlite3.SQLITE_OK
                return sqlite3.SQLITE_DENY

            if role == "Support Agent" and db_name in {"main", ""}:
                return sqlite3.SQLITE_OK

        return sqlite3.SQLITE_DENY

    return authorize


def run_question(question, role, customer_id=None):
    if role not in {"Customer", "Support Agent"}:
        raise ValueError("Unsupported session role.")

    conn = connect_readonly()
    try:
        if role == "Customer":
            apply_customer_scope(conn, customer_id)

        schema = table_schema(
            conn,
            customer_id if role == "Customer" else None,
        )
        sql = validate_select(_make_sql(question, schema, role))
        conn.set_authorizer(_authorizer(role))
        cursor = conn.execute(sql)
        columns = [column[0] for column in cursor.description or ()]
        rows = [dict(row) for row in cursor.fetchall()]
        return sql, columns, rows
    finally:
        conn.close()
