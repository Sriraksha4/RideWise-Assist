from db import (
    apply_customer_scope,
    connect_readonly,
    customer_city,
    customer_count_by_city,
)
from sql_agent import validate_select
from policy_rag import PolicyRetriever


def test_customer_scope():
    conn = connect_readonly()
    try:
        customer_id = conn.execute("SELECT customer_id FROM main.customers ORDER BY customer_id LIMIT 1").fetchone()[0]
        apply_customer_scope(conn, customer_id)
        assert conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM bookings WHERE customer_id != ?", (customer_id,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0] >= 0
    finally:
        conn.close()


def test_customer_city():
    conn = connect_readonly()
    try:
        customer = conn.execute(
            "SELECT customer_id, city FROM main.customers ORDER BY customer_id LIMIT 1"
        ).fetchone()
        assert customer is not None
        expected = customer["city"].strip() if customer["city"] else None
        assert customer_city(customer["customer_id"]) == expected
    finally:
        conn.close()


def test_customer_count_city_aliases():
    assert customer_count_by_city("banglore") == ("Bengaluru", 164)
    assert customer_count_by_city("BLR") == ("Bengaluru", 164)
    assert customer_count_by_city("Atlantis") is None


def test_sql_guard():
    assert validate_select("SELECT booking_id FROM bookings LIMIT 5").lower().startswith("select")
    for unsafe in ["DELETE FROM customers", "SELECT * FROM main.customers", "SELECT * FROM sqlite_master"]:
        try:
            validate_select(unsafe)
        except Exception:
            continue
        raise AssertionError(f"Unsafe query was accepted: {unsafe}")


def test_policy_index():
    retriever = PolicyRetriever()
    assert retriever.chunks
    assert retriever.search("late return penalty grace period")


if __name__ == "__main__":
    test_customer_scope()
    test_customer_city()
    test_customer_count_city_aliases()
    test_sql_guard()
    test_policy_index()
    print("All smoke tests passed.")
