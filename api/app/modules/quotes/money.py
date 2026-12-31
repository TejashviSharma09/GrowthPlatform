"""Deterministic INR minor-unit arithmetic; never use floating point."""

from dataclasses import dataclass

MAX_UNIT = 100_000_000


@dataclass(frozen=True)
class Amounts:
    subtotal_minor: int
    total_minor: int
    deposit_minor: int


def calculate(
    unit_minor: int,
    quantity: int,
    travel_minor: int,
    fee_minor: int,
    discount_minor: int,
    deposit_bps: int,
) -> Amounts:
    if any(
        type(value) is not int or not 0 <= value <= MAX_UNIT
        for value in (unit_minor, travel_minor, fee_minor, discount_minor)
    ):
        raise ValueError("Invalid minor-unit amount")
    if type(quantity) is not int or not 1 <= quantity <= 100:
        raise ValueError("Invalid quantity")
    if type(deposit_bps) is not int or not 0 <= deposit_bps <= 10_000:
        raise ValueError("Invalid deposit rate")
    subtotal = unit_minor * quantity + travel_minor + fee_minor
    if discount_minor > subtotal:
        raise ValueError("Discount exceeds subtotal")
    total = subtotal - discount_minor
    # Half-up to the nearest paise; deposit is part of total, not a surcharge.
    return Amounts(subtotal, total, (total * deposit_bps + 5_000) // 10_000)
