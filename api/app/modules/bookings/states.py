"""Pure lifecycle rules; a financial event is not a reservation transition."""

RESERVATION = {
    "requested": {"held", "confirmed", "cancelled", "expired", "needs_review"},
    "held": {"confirmed", "cancelled", "expired", "needs_review"},
    "confirmed": {"completed", "cancelled", "no_show", "needs_review"},
    "needs_review": {"cancelled"},
    "completed": set(),
    "cancelled": set(),
    "expired": set(),
    "no_show": set(),
}
PAYMENT = {
    "created": {"pending", "unknown", "failed", "captured"},
    "pending": {"captured", "unknown", "failed"},
    "unknown": {"pending", "captured", "failed"},
    "failed": {"captured", "needs_review"},
    "captured": {"disputed"},
    "disputed": set(),
    "needs_review": set(),
}
REFUND = {
    "requested": {"approved", "failed"},
    "approved": {"submitted", "failed"},
    "submitted": {"settled", "pending_reconciliation"},
    "pending_reconciliation": {"settled", "failed"},
    "settled": set(),
    "failed": set(),
}


def transition_allowed(graph, current, target):
    return target in graph.get(current, set())


def occupies_capacity(status):
    return status in {"held", "confirmed"}
