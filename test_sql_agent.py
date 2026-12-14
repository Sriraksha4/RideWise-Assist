import sqlite3
import unittest
from unittest.mock import patch

from db import connect_readonly
from sql_agent import run_question, validate_select


class SqlAgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        conn = connect_readonly()
        try:
            row = conn.execute(
                """
                SELECT customer_id
                FROM bookings
                GROUP BY customer_id
                ORDER BY COUNT(*) DESC
                LIMIT 1
                """
            ).fetchone()
            cls.customer_id = row["customer_id"]
        finally:
            conn.close()

    def test_customer_query_cannot_escape_ownership_scope(self):
        query = (
            "SELECT customer_id, booking_id FROM bookings "
            "LIMIT 50"
        )
        with patch("sql_agent.complete", return_value=query):
            _, columns, rows = run_question(
                "Show my bookings",
                "Customer",
                self.customer_id,
            )
        self.assertIn("customer_id", columns)
        self.assertTrue(rows)
        self.assertEqual(
            {row["customer_id"] for row in rows},
            {self.customer_id},
        )

    def test_upcoming_booking_query_uses_the_signed_in_customer(self):
        conn = connect_readonly()
        try:
            row = conn.execute(
                """
                SELECT customer_id
                FROM bookings
                WHERE booking_status = 'UPC'
                ORDER BY customer_id
                LIMIT 1
                """
            ).fetchone()
            customer_id = row["customer_id"]
        finally:
            conn.close()

        query = (
            "SELECT customer_id, booking_id, booking_status, scheduled_start "
            "FROM bookings WHERE booking_status = 'UPC' LIMIT 50"
        )
        with patch("sql_agent.complete", return_value=query):
            _, _, rows = run_question(
                "Show my upcoming booking",
                "Customer",
                customer_id,
            )
        self.assertTrue(rows)
        self.assertEqual({row["customer_id"] for row in rows}, {customer_id})
        self.assertTrue(all(row["booking_status"] == "UPC" for row in rows))

    def test_customer_and_agent_cannot_read_restricted_pii(self):
        for role, customer_id in (
            ("Customer", self.customer_id),
            ("Support Agent", None),
        ):
            with self.subTest(role=role):
                with patch(
                    "sql_agent.complete",
                    return_value="SELECT phone FROM customers LIMIT 1",
                ):
                    with self.assertRaises(sqlite3.DatabaseError):
                        run_question("Get phone", role, customer_id)

    def test_cte_cannot_bypass_restricted_columns(self):
        query = (
            "WITH hidden AS (SELECT phone FROM customers) "
            "SELECT phone FROM hidden"
        )
        with patch("sql_agent.complete", return_value=query):
            with self.assertRaises(sqlite3.DatabaseError):
                run_question("Show phone", "Support Agent")

    def test_multiple_statements_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_select(
                "SELECT booking_id FROM bookings; DELETE FROM customers"
            )

    def test_result_limit_rejects_unbounded_query(self):
        with patch(
            "sql_agent.complete",
            return_value="SELECT booking_id FROM bookings",
        ):
            with self.assertRaisesRegex(ValueError, "more than 50 rows"):
                run_question("List everything", "Support Agent")


if __name__ == "__main__":
    unittest.main()
