"""Deterministic, versioned rules producing only human review work, never messages."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

ZONE = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Rule:
    trigger: str
    delay: timedelta
    purpose: str
    template: str
    stop: tuple[str, ...]
    version: int = 1
    frequency_days: int = 7
    approval_required: bool = True
    quiet_hours: str = "18:00-09:00 Asia/Kolkata"


RULES = {
    "salon": Rule(
        "salon.interval_due",
        timedelta(),
        "marketing",
        "rebook",
        ("booking.confirmed", "contact.refused"),
    ),
    "gym": Rule(
        "gym.trial_attended",
        timedelta(days=1),
        "staff",
        "membership_review",
        ("gym.membership_purchased", "contact.refused"),
    ),
    "restaurant": Rule(
        "quote.sent",
        timedelta(days=2),
        "staff",
        "quote_callback",
        ("booking.confirmed", "lead.lost", "contact.refused"),
    ),
    "cafe": Rule(
        "cafe.interval_due",
        timedelta(),
        "marketing",
        "loyalty_preview",
        ("cafe.returned", "contact.refused"),
    ),
    "hotel": Rule(
        "hotel.arrival_due",
        timedelta(),
        "staff",
        "checkin_review",
        ("booking.cancelled", "contact.refused"),
    ),
    "trips": Rule(
        "trips.supplier_expiring",
        timedelta(),
        "staff",
        "refresh_supplier",
        ("trips.supplier_withdrawn", "trips.supplier_paid"),
    ),
}


def decide(rule, *, now, occurred, stopped, consent, paused, capped, stale):
    if stopped:
        return "stop_condition"
    if stale:
        return "stale_or_closed"
    if now < occurred + rule.delay:
        return "delay"
    if rule.purpose == "marketing" and not consent:
        return "permission_missing"
    if rule.purpose == "marketing" and paused:
        return "paused"
    if not 9 <= now.astimezone(ZONE).hour < 18:
        return "quiet_hours"
    if capped:
        return "frequency_cap"
    return "eligible"


# Customer identity is a branch-local canonical request, derived without exposing email.
# No cross-branch identity joins or external channel mapping.
CANDIDATE_SQL = """
SELECT e.id, e.occurred_at, e.lead_id,
       (SELECT r2.id FROM customer_request r2 WHERE r2.email=r.email
        ORDER BY r2.created_at,r2.id LIMIT 1) AS customer_id,
       (SELECT m.opt_in FROM marketing_consent m JOIN customer_request r3 ON r3.id=m.request_id
        WHERE r3.email=r.email ORDER BY m.created_at DESC,m.id DESC LIMIT 1) AS consent,
       EXISTS (SELECT 1 FROM outcome_event x JOIN lead xl ON xl.id=x.lead_id
           JOIN customer_request xr ON xr.id=xl.request_id
           WHERE xr.email=r.email AND x.event_type=ANY(:stops)
           AND (x.occurred_at>=e.occurred_at OR x.event_type='contact.refused')
           AND NOT EXISTS (SELECT 1 FROM outcome_event rev WHERE rev.reverses_id=x.id))
         AS stopped,
       (l.status='lost' OR EXISTS (SELECT 1 FROM outcome_event rev WHERE rev.reverses_id=e.id)
        OR (:rule='restaurant' AND NOT EXISTS (
           SELECT 1 FROM quote_version q WHERE q.id=e.entity_id AND q.status='sent'
           AND q.expires_at>now()
        ))) AS stale
FROM outcome_event e JOIN lead l ON l.id=e.lead_id
JOIN customer_request r ON r.id=l.request_id
WHERE e.tenant_id=:tenant AND e.branch_id=:branch AND e.event_type=:trigger
AND (CAST(:event AS uuid) IS NULL OR e.id=CAST(:event AS uuid))
ORDER BY e.occurred_at DESC,e.id LIMIT :limit
"""


def audience(db, scope, name, now, *, event=None, limit=100, ignore_task=None):
    rule = RULES[name]
    params = dict(
        tenant=scope.tenant_id,
        branch=scope.branch_id,
        trigger=rule.trigger,
        stops=list(rule.stop),
        rule=name,
        event=event,
        limit=limit,
    )
    paused = (
        db.execute(
            text("SELECT paused FROM channel_tenant_control WHERE tenant_id=:tenant"), params
        ).scalar_one_or_none()
        is not False
    )
    # A global channel preview pause also blocks marketing work.
    from app.core.settings import get_settings

    paused = paused or not get_settings().preview_dispatch_enabled
    rows = db.execute(text(CANDIDATE_SQL), params).mappings().all()
    result = []
    for row in rows:
        capped = db.execute(
            text("""
            SELECT EXISTS (SELECT 1 FROM retention_task
            WHERE tenant_id=:tenant AND branch_id=:branch AND rule=:rule
            AND customer_id=:customer AND created_at>=:cutoff AND status<>'suppressed'
            AND (CAST(:ignore AS uuid) IS NULL OR id<>CAST(:ignore AS uuid)))
        """),
            {
                **params,
                "customer": row["customer_id"],
                "cutoff": now - timedelta(days=rule.frequency_days),
                "ignore": ignore_task,
            },
        ).scalar_one()
        reason = decide(
            rule,
            now=now,
            occurred=row["occurred_at"],
            stopped=row["stopped"],
            consent=row["consent"] is True,
            paused=paused,
            capped=capped,
            stale=row["stale"],
        )
        result.append(
            {
                "trigger_id": row["id"],
                "lead_id": row["lead_id"],
                "customer_id": row["customer_id"],
                "reason": reason,
                "due_at": row["occurred_at"] + rule.delay,
            }
        )
    return result


def clock():
    return datetime.now(UTC)
