
from pathlib import Path
import sqlite3


# Database location
DB_PATH = Path(__file__).parent / "data" / "ridewise.db"

_CITY_ALIASES = {
    "blr": "bengaluru",
    "bangalore": "bengaluru",
    "banglore": "bengaluru",
    "bengaluru": "bengaluru",
}


def connect_readonly():
    """Open the RideWise database in read-only mode."""

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"RideWise database not found: {DB_PATH}"
        )

    uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"

    conn = sqlite3.connect(
        uri,
        uri=True,
        check_same_thread=False
    )

    conn.row_factory = sqlite3.Row

    return conn


def customer_exists(customer_id: str) -> bool:
    """Verify whether a customer exists."""

    if not customer_id:
        return False

    with connect_readonly() as conn:

        result = conn.execute(
            """
            SELECT 1
            FROM main.customers
            WHERE customer_id = ?
            """,
            (customer_id,)
        ).fetchone()

        return result is not None


def customer_city(customer_id: str) -> str | None:
    """Return the registered city for one customer."""

    if not customer_id:
        return None

    with connect_readonly() as conn:
        result = conn.execute(
            """
            SELECT city
            FROM main.customers
            WHERE customer_id = ?
            """,
            (customer_id,)
        ).fetchone()

    city = result["city"] if result else None
    return city.strip() if isinstance(city, str) and city.strip() else None


def customer_count_by_city(city_query: str) -> tuple[str, int] | None:
    """Count customers across stored spellings of a known city."""

    normalized_query = " ".join(city_query.split()).casefold()
    canonical_query = _CITY_ALIASES.get(normalized_query, normalized_query)

    with connect_readonly() as conn:
        rows = conn.execute(
            """
            SELECT city, COUNT(*) AS total
            FROM main.customers
            WHERE city IS NOT NULL AND TRIM(city) != ''
            GROUP BY city
            """
        ).fetchall()

    canonical_counts = {}
    for row in rows:
        normalized_city = " ".join(row["city"].split()).casefold()
        canonical_city = _CITY_ALIASES.get(normalized_city, normalized_city)
        canonical_counts[canonical_city] = (
            canonical_counts.get(canonical_city, 0) + row["total"]
        )

    if canonical_query not in canonical_counts:
        return None

    return canonical_query.title(), canonical_counts[canonical_query]


def table_schema(conn, customer_id=None):
    """Return the database schema."""

    tables = [
        "customers",
        "vehicles",
        "bookings",
        "payments",
        "damage_reports"
    ]

    lines = []

    for table in tables:

        columns = conn.execute(
            f"PRAGMA main.table_info({table})"
        ).fetchall()

        column_names = [
            column["name"]
            for column in columns
        ]

        lines.append(
            f"{table}({', '.join(column_names)})"
        )

    if customer_id:
        lines.append(
            "CUSTOMER ACCESS: Only the signed-in customer's records."
        )
    else:
        lines.append(
            "SUPPORT AGENT ACCESS: Operational records available."
        )

    return "\n".join(lines)


def apply_customer_scope(conn, customer_id: str):
    """
    Create temporary views that restrict customer queries.

    The original database remains unchanged.
    """

    if not customer_exists(customer_id):
        raise ValueError("Invalid customer ID.")

    safe_id = customer_id.replace("'", "''")

    conn.executescript(f"""
        CREATE TEMP VIEW customers AS
        SELECT *
        FROM main.customers
        WHERE customer_id = '{safe_id}';

        CREATE TEMP VIEW bookings AS
        SELECT *
        FROM main.bookings
        WHERE customer_id = '{safe_id}';

        CREATE TEMP VIEW payments AS
        SELECT p.*
        FROM main.payments p
        JOIN main.bookings b
        ON p.booking_id = b.booking_id
        WHERE b.customer_id = '{safe_id}';

        CREATE TEMP VIEW damage_reports AS
        SELECT d.*
        FROM main.damage_reports d
        JOIN main.bookings b
        ON d.booking_id = b.booking_id
        WHERE b.customer_id = '{safe_id}';

        CREATE TEMP VIEW vehicles AS
        SELECT v.*
        FROM main.vehicles v
        WHERE v.vehicle_id IN (
            SELECT vehicle_id
            FROM main.bookings
            WHERE customer_id = '{safe_id}'
        );
    """)

    return conn
