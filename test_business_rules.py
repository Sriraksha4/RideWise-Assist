import unittest
from decimal import Decimal

from business_rules import (
    booking_calculation_answer,
    calculate_cancellation_refund,
    calculate_damage_charge,
    calculate_ev_battery_fee,
    calculate_late_return_fee,
    calculate_rental_charge,
    calculate_security_deposit,
    cancellation_policy_version,
    cancellation_refund_percentage,
)


class CancellationRulesTests(unittest.TestCase):
    def test_booking_timestamp_selects_policy_version(self):
        self.assertEqual(
            cancellation_policy_version("2026-06-30T18:29:59Z"),
            "v1",
        )
        self.assertEqual(
            cancellation_policy_version("2026-06-30T18:30:00Z"),
            "v2",
        )

    def test_refund_boundaries_for_both_policy_versions(self):
        v1_cases = [
            ("2026-07-09T12:00:00Z", 100),
            ("2026-07-10T06:00:00Z", 50),
            ("2026-07-10T06:01:00Z", 0),
        ]
        for cancelled_at, expected in v1_cases:
            self.assertEqual(
                cancellation_refund_percentage(
                    "2026-06-30T18:29:59Z",
                    "2026-07-10T12:00:00Z",
                    cancelled_at,
                )[1],
                expected,
            )

        v2_cases = [
            ("2026-07-08T12:00:00Z", 100),
            ("2026-07-10T00:00:00Z", 75),
            ("2026-07-10T10:00:00Z", 25),
            ("2026-07-10T10:01:00Z", 0),
        ]
        for cancelled_at, expected in v2_cases:
            self.assertEqual(
                cancellation_refund_percentage(
                    "2026-06-30T18:30:00Z",
                    "2026-07-10T12:00:00Z",
                    cancelled_at,
                )[1],
                expected,
            )

    def test_ridewise_cancel_and_no_show_rules(self):
        arguments = (
            "2026-07-02T00:00:00Z",
            "2026-07-10T12:00:00Z",
            "2026-07-10T11:00:00Z",
        )
        self.assertEqual(
            cancellation_refund_percentage(
                *arguments,
                cancelled_by_ridewise=True,
            )[1],
            100,
        )
        self.assertEqual(
            cancellation_refund_percentage(*arguments, no_show=True)[1],
            0,
        )

    def test_refund_proportionally_returns_gst_not_deposit(self):
        result = calculate_cancellation_refund(
            1000,
            180,
            "2026-06-30T18:30:00Z",
            "2026-07-10T12:00:00Z",
            "2026-07-10T00:00:00Z",
        )
        self.assertEqual(result.percentage, 75)
        self.assertEqual(result.rental_refund, Decimal("750.00"))
        self.assertEqual(result.gst_refund, Decimal("135.00"))
        self.assertEqual(result.total_refund, Decimal("885.00"))

    def test_booking_answer_uses_booking_version_and_deterministic_totals(self):
        booking = {
            "booking_id": "B-0001",
            "booking_status": "UPC",
            "booked_at": "2026-07-02T00:00:00Z",
            "scheduled_start": "2026-07-10T12:00:00Z",
            "scheduled_end": "2026-07-10T14:00:00Z",
            "cancelled_at": None,
            "payments": [{
                "payment_type": "BOOKING",
                "payment_status": "SUCCESS",
                "amount": 1000,
                "gst_amount": 180,
            }],
            "damage_reports": [],
        }
        answer = booking_calculation_answer(
            "What refund if I cancel this booking?",
            booking,
            now="2026-07-10T00:00:00Z",
        )
        self.assertIn("policy v2 gives a 75% refund", answer)
        self.assertIn("₹885.00", answer)
        self.assertIn("03_Cancellation_and_Refund_Policy_v2.pdf, page 2", answer)

    def test_booking_answer_flags_stale_upcoming_status(self):
        booking = {
            "booking_id": "B-0001",
            "booking_status": "UPC",
            "scheduled_start": "2026-07-09T12:00:00Z",
            "payments": [],
        }
        answer = booking_calculation_answer(
            "What refund if I cancel?",
            booking,
            now="2026-07-10T00:00:00Z",
        )
        self.assertIn("needs review", answer)


class ChargeRulesTests(unittest.TestCase):
    def test_rental_duration_uses_daily_cap(self):
        self.assertEqual(calculate_rental_charge(4, 80, 700), Decimal("320.00"))
        self.assertEqual(calculate_rental_charge(10, 80, 700), Decimal("700.00"))
        self.assertEqual(calculate_rental_charge(27, 80, 700), Decimal("940.00"))

    def test_late_fee_rounds_up_and_applies_gold_grace(self):
        scheduled_end = "2026-01-01T10:00:00Z"
        grace = calculate_late_return_fee(
            scheduled_end,
            "2026-01-01T10:30:00Z",
            100,
            "GOLD",
        )
        self.assertEqual(grace.total, Decimal("0.00"))

        after_grace = calculate_late_return_fee(
            scheduled_end,
            "2026-01-01T10:31:00Z",
            100,
            "GOLD",
        )
        self.assertEqual(after_grace.billable_hours, 1)
        self.assertEqual(after_grace.total, Decimal("177.00"))

        late = calculate_late_return_fee(
            scheduled_end,
            "2026-01-01T11:10:00Z",
            100,
            "STANDARD",
        )
        self.assertEqual(late.billable_hours, 2)
        self.assertEqual(late.base, Decimal("300.00"))

    def test_ev_fee_boundary_and_unknown_battery(self):
        self.assertEqual(calculate_ev_battery_fee(9).total, Decimal("177.00"))
        self.assertEqual(calculate_ev_battery_fee(10).total, Decimal("0.00"))
        with self.assertRaises(ValueError):
            calculate_ev_battery_fee(None)

    def test_deposit_policy(self):
        self.assertEqual(
            calculate_security_deposit("EV_BIKE", 2),
            Decimal("1000.00"),
        )
        self.assertEqual(
            calculate_security_deposit("SCOOTER", 23),
            Decimal("0.00"),
        )
        self.assertEqual(
            calculate_security_deposit("SCOOTER", 24),
            Decimal("500.00"),
        )

    def test_damage_statuses_and_missing_charged_cost(self):
        for status in ("OPEN", "DISPUTED", "WAIVED"):
            self.assertEqual(
                calculate_damage_charge(status, 100).total,
                Decimal("0.00"),
            )
        self.assertEqual(
            calculate_damage_charge("CHARGED", 100).total,
            Decimal("118.00"),
        )
        with self.assertRaises(ValueError):
            calculate_damage_charge("CHARGED", None)


if __name__ == "__main__":
    unittest.main()
