from app.modules.bookings.states import (
    PAYMENT,
    REFUND,
    RESERVATION,
    occupies_capacity,
    transition_allowed,
)


def test_independent_lifecycles():
    assert transition_allowed(RESERVATION, "requested", "confirmed")
    assert not transition_allowed(RESERVATION, "cancelled", "confirmed")
    assert transition_allowed(PAYMENT, "created", "captured")
    assert not transition_allowed(PAYMENT, "captured", "pending")
    assert transition_allowed(REFUND, "requested", "approved")
    assert not transition_allowed(REFUND, "requested", "settled")
    assert {s for s in RESERVATION if occupies_capacity(s)} == {"held", "confirmed"}
