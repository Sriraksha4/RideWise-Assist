from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP


GST_RATE = Decimal("0.18")
V2_EFFECTIVE_UTC = datetime(2026, 6, 30, 18, 30, tzinfo=timezone.utc)
MONEY = Decimal("0.01")


@dataclass(frozen=True)
class ChargeBreakdown:
    base: Decimal
    gst: Decimal
    total: Decimal
    billable_hours: int = 0


@dataclass(frozen=True)
class RefundBreakdown:
    policy_version: str
    percentage: int
    rental_refund: Decimal
    gst_refund: Decimal
    total_refund: Decimal


def _money(value):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("Amount must be a valid number.") from None
    if not amount.is_finite() or amount < 0:
        raise ValueError("Amount must be a finite, non-negative number.")
    return amount.quantize(MONEY, rounding=ROUND_HALF_UP)


def _parse_utc(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime):
        raise TypeError("Timestamp must be a datetime or ISO-8601 string.")
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def cancellation_policy_version(booked_at):
    return "v2" if _parse_utc(booked_at) >= V2_EFFECTIVE_UTC else "v1"


def cancellation_refund_percentage(
    booked_at,
    scheduled_start,
    cancelled_at,
    cancelled_by_ridewise=False,
    no_show=False,
):
    if cancelled_by_ridewise and no_show:
        raise ValueError("A booking cannot be both RideWise-cancelled and a no-show.")
    if no_show:
        return cancellation_policy_version(booked_at), 0
    if cancelled_by_ridewise:
        return cancellation_policy_version(booked_at), 100

    start = _parse_utc(scheduled_start)
    cancelled = _parse_utc(cancelled_at)
    if cancelled >= start:
        raise ValueError("Customer cancellation must be before scheduled pickup.")

    hours_before_pickup = (start - cancelled).total_seconds() / 3600
    version = cancellation_policy_version(booked_at)
    if version == "v1":
        percentage = (
            100 if hours_before_pickup >= 24
            else 50 if hours_before_pickup >= 6
            else 0
        )
    else:
        percentage = (
            100 if hours_before_pickup >= 48
            else 75 if hours_before_pickup >= 12
            else 25 if hours_before_pickup >= 2
            else 0
        )
    return version, percentage


def calculate_cancellation_refund(
    rental_amount_paid,
    gst_paid,
    booked_at,
    scheduled_start,
    cancelled_at,
    cancelled_by_ridewise=False,
    no_show=False,
):
    version, percentage = cancellation_refund_percentage(
        booked_at,
        scheduled_start,
        cancelled_at,
        cancelled_by_ridewise,
        no_show,
    )
    fraction = Decimal(percentage) / Decimal(100)
    rental_refund = (_money(rental_amount_paid) * fraction).quantize(
        MONEY, rounding=ROUND_HALF_UP
    )
    gst_refund = (_money(gst_paid) * fraction).quantize(
        MONEY, rounding=ROUND_HALF_UP
    )
    return RefundBreakdown(
        policy_version=version,
        percentage=percentage,
        rental_refund=rental_refund,
        gst_refund=gst_refund,
        total_refund=(rental_refund + gst_refund).quantize(MONEY),
    )


def calculate_rental_charge(duration_hours, hourly_rate, daily_rate):
    if not isinstance(duration_hours, int) or duration_hours < 2:
        raise ValueError("Rental duration must be a whole number of hours, at least 2.")
    hourly = _money(hourly_rate)
    daily = _money(daily_rate)
    full_days, remaining_hours = divmod(duration_hours, 24)
    remainder = min(hourly * remaining_hours, daily)
    return _money(daily * full_days + remainder)


def calculate_late_return_fee(
    scheduled_end,
    actual_return,
    hourly_rate,
    customer_tier,
):
    tier = customer_tier.strip().upper()
    if tier not in {"STANDARD", "SILVER", "GOLD"}:
        raise ValueError("Unknown customer tier.")

    lateness = _parse_utc(actual_return) - _parse_utc(scheduled_end)
    if lateness <= timedelta(0):
        return ChargeBreakdown(Decimal("0.00"), Decimal("0.00"), Decimal("0.00"))
    if tier == "GOLD" and lateness <= timedelta(minutes=30):
        return ChargeBreakdown(Decimal("0.00"), Decimal("0.00"), Decimal("0.00"))

    hours = int(
        (Decimal(str(lateness.total_seconds())) / Decimal(3600)).to_integral_value(
            rounding=ROUND_CEILING
        )
    )
    base = _money(_money(hourly_rate) * Decimal("1.5") * hours)
    gst = _money(base * GST_RATE)
    return ChargeBreakdown(base, gst, _money(base + gst), hours)


def calculate_ev_battery_fee(battery_percent):
    if battery_percent is None or not 0 <= battery_percent <= 100:
        raise ValueError("A valid battery percentage is required.")
    base = Decimal("150.00") if battery_percent < 10 else Decimal("0.00")
    gst = _money(base * GST_RATE)
    return ChargeBreakdown(base, gst, _money(base + gst))


def calculate_security_deposit(vehicle_type, duration_hours):
    vehicle = vehicle_type.strip().upper()
    if vehicle in {"BIKE", "EV_BIKE"}:
        return Decimal("1000.00")
    if vehicle in {"SCOOTER", "EV_SCOOTER"}:
        return Decimal("500.00") if duration_hours >= 24 else Decimal("0.00")
    raise ValueError("Unknown vehicle type.")


def calculate_damage_charge(claim_status, assessed_cost):
    status = claim_status.strip().upper()
    if status not in {"OPEN", "CHARGED", "DISPUTED", "WAIVED"}:
        raise ValueError("Unknown damage claim status.")
    if status != "CHARGED":
        return ChargeBreakdown(Decimal("0.00"), Decimal("0.00"), Decimal("0.00"))
    if assessed_cost is None:
        raise ValueError("A charged damage claim requires an assessed cost.")
    base = _money(assessed_cost)
    gst = _money(base * GST_RATE)
    return ChargeBreakdown(base, gst, _money(base + gst))


def _payment_total(payments, payment_type):
    rows = [
        row for row in payments
        if str(row["payment_type"]).upper() == payment_type
        and str(row["payment_status"]).upper() == "SUCCESS"
    ]
    amount = sum((Decimal(str(row["amount"] or 0)) for row in rows), Decimal(0))
    gst = sum((Decimal(str(row["gst_amount"] or 0)) for row in rows), Decimal(0))
    return amount, gst, bool(rows)


def _format_money(value):
    return f"₹{Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP):,.2f}"


def _duration_hours(start, end):
    duration = _parse_utc(end) - _parse_utc(start)
    if duration.total_seconds() <= 0 or duration.total_seconds() % 3600:
        raise ValueError("Booking duration must be a positive whole number of hours.")
    return int(duration.total_seconds() // 3600)


def booking_calculation_answer(question, booking, now=None):
    """Return a deterministic answer for a calculation tied to one booking."""

    text = question.casefold()
    status = str(booking["booking_status"]).upper()
    payments = booking["payments"]

    if "refund" in text or "cancel" in text:
        if status not in {"UPC", "CNL_U", "CNL_S", "NSH"}:
            return (
                f"Booking {booking['booking_id']} has status {status}; "
                "a cancellation refund cannot be calculated for that status."
            )
        if (
            status == "UPC"
            and _parse_utc(booking["scheduled_start"])
            <= _parse_utc(now or datetime.now(timezone.utc))
        ):
            return (
                f"Booking {booking['booking_id']} is marked UPC, but its "
                "scheduled start is not in the future. The booking record "
                "needs review before a cancellation refund can be calculated."
            )

        rental_paid, gst_paid, has_booking_payment = _payment_total(
            payments, "BOOKING"
        )
        if not has_booking_payment:
            return (
                f"No successful BOOKING payment is recorded for "
                f"{booking['booking_id']}; the rental refund amount cannot "
                "be calculated from these records."
            )
        cancelled_at = booking["cancelled_at"]
        if status in {"CNL_U", "CNL_S"} and not cancelled_at:
            return (
                f"Booking {booking['booking_id']} is marked cancelled, but "
                "cancelled_at is missing; the refund calculation needs review."
            )
        if status == "UPC":
            cancelled_at = now or datetime.now(timezone.utc)
        result = calculate_cancellation_refund(
            rental_paid,
            gst_paid,
            booking["booked_at"],
            booking["scheduled_start"],
            cancelled_at,
            cancelled_by_ridewise=status == "CNL_S",
            no_show=status == "NSH",
        )
        refund_paid, refund_gst, has_refund = _payment_total(payments, "REFUND")
        recorded_refund = abs(refund_paid + refund_gst) if has_refund else Decimal(0)
        timing = (
            "if cancelled now"
            if status == "UPC"
            else f"for the recorded {status} outcome"
        )
        return (
            f"For booking {booking['booking_id']}, cancellation policy "
            f"{result.policy_version} gives a {result.percentage}% refund "
            f"{timing}: {_format_money(result.total_refund)} "
            f"({_format_money(result.rental_refund)} rental + "
            f"{_format_money(result.gst_refund)} GST). Successful refunds "
            f"recorded so far total {_format_money(recorded_refund)}. "
            f"[{'02_Cancellation_and_Refund_Policy_v1.pdf, page 1' if result.policy_version == 'v1' else '03_Cancellation_and_Refund_Policy_v2.pdf, page 2'}]"
        )

    if "late" in text or "overdue" in text:
        actual_return = booking["actual_return_at"]
        if not actual_return:
            return (
                f"No actual return time is recorded for {booking['booking_id']}; "
                "an actual late-return fee cannot be calculated yet."
            )
        result = calculate_late_return_fee(
            booking["scheduled_end"],
            actual_return,
            booking["hourly_rate"],
            booking["customer_tier"],
        )
        return (
            f"Booking {booking['booking_id']} has a late-return charge of "
            f"{_format_money(result.total)} including GST "
            f"({_format_money(result.base)} before GST; "
            f"{result.billable_hours} billable hour(s)). "
            "[04_Late_Return_and_Damage_Penalty_Schedule.pdf, page 1]"
        )

    if "battery" in text or "charge level" in text:
        if not str(booking["vehicle_type"]).upper().startswith("EV_"):
            return (
                f"Booking {booking['booking_id']} is not for an EV, so the "
                "EV low-battery fee does not apply."
            )
        battery = booking["return_battery_pct"]
        if battery is None:
            return (
                f"No return battery percentage is recorded for "
                f"{booking['booking_id']}; the EV battery fee cannot be determined."
            )
        result = calculate_ev_battery_fee(float(battery))
        return (
            f"At a recorded return battery level of {battery}%, booking "
            f"{booking['booking_id']} has an EV battery fee of "
            f"{_format_money(result.total)} including GST. "
            "[04_Late_Return_and_Damage_Penalty_Schedule.pdf, page 1; "
            "05_EV_User_Guide_and_FAQ.pdf, page 2]"
        )

    if "damage" in text:
        reports = booking["damage_reports"]
        if not reports:
            return f"No damage reports are recorded for {booking['booking_id']}."
        charges = [
            calculate_damage_charge(row["claim_status"], row["assessed_cost"])
            for row in reports
        ]
        statuses = ", ".join(sorted({
            str(row["claim_status"]).upper() for row in reports
        }))
        total = sum((charge.total for charge in charges), Decimal(0))
        return (
            f"Damage report status(es) for {booking['booking_id']}: {statuses}. "
            f"Currently chargeable assessed total including GST: "
            f"{_format_money(total)}. OPEN, DISPUTED and WAIVED claims are "
            "not included as chargeable. "
            "[04_Late_Return_and_Damage_Penalty_Schedule.pdf, page 1]"
        )

    if "deposit" in text:
        duration_hours = _duration_hours(
            booking["scheduled_start"], booking["scheduled_end"]
        )
        expected = calculate_security_deposit(
            booking["vehicle_type"], duration_hours
        )
        paid, _, has_payment = _payment_total(payments, "DEPOSIT")
        recorded = _format_money(paid) if has_payment else "none recorded"
        return (
            f"For booking {booking['booking_id']}, the policy deposit amount "
            f"is {_format_money(expected)}; successful deposit payments "
            f"recorded: {recorded}. Deposits are not subject to GST. "
            "[01_Rental_Agreement_and_Terms.pdf, page 2]"
        )

    if "rental charge" in text or "rental cost" in text or "rental fee" in text:
        duration_hours = _duration_hours(
            booking["scheduled_start"], booking["scheduled_end"]
        )
        expected = calculate_rental_charge(
            duration_hours,
            booking["hourly_rate"],
            booking["daily_rate"],
        )
        paid, gst, has_payment = _payment_total(payments, "BOOKING")
        recorded = (
            f"{_format_money(paid + gst)} including GST"
            if has_payment
            else "none recorded"
        )
        return (
            f"For booking {booking['booking_id']} ({duration_hours} hours), "
            f"the policy rental charge is {_format_money(expected)} before "
            f"GST. Successful BOOKING payments recorded total {recorded}. "
            "[01_Rental_Agreement_and_Terms.pdf, page 1]"
        )

    return None
