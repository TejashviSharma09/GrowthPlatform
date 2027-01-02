"""SQL aggregates, explicitly separating cohort metrics from cash activity."""

from datetime import timedelta

from sqlalchemy import text

# Qualified records are based on explicit CRM state transition events, not all inquiries.
# Distinct leads in fixed mature creation cohort; completion/no-show is reservation-based.
COHORT = """
WITH eligible AS (
    SELECT l.id FROM lead l JOIN customer_request r ON r.id=l.request_id
    WHERE l.tenant_id=:tenant AND l.branch_id=:branch
      AND l.created_at>=:start AND l.created_at<:mature
      AND (CAST(:source AS varchar) IS NULL OR r.source=:source)
      AND EXISTS (SELECT 1 FROM outcome_event e WHERE e.lead_id=l.id
                  AND e.event_type='lead.qualified' AND e.occurred_at<:end)
), outcomes AS (
    SELECT e.lead_id, e.event_type FROM outcome_event e
    JOIN eligible l ON l.id=e.lead_id WHERE e.occurred_at<:end
)
"""
COHORT_TOTALS = (
    COHORT
    + """
SELECT (SELECT count(*) FROM eligible) AS qualified,
       count(DISTINCT lead_id) FILTER (WHERE event_type='visit.completed') AS attended,
       count(DISTINCT lead_id) FILTER (WHERE event_type='booking.confirmed') AS booked,
       (SELECT count(*) FROM eligible l WHERE NOT EXISTS (
           SELECT 1 FROM outcomes o WHERE o.lead_id=l.id
           AND o.event_type IN ('lead.lost','visit.completed','visit.no_show')
       )) AS unresolved
FROM outcomes
"""
)
PERIOD = """
WITH e AS (
    SELECT e.* FROM outcome_event e LEFT JOIN lead l ON l.id=e.lead_id
    LEFT JOIN customer_request r ON r.id=l.request_id
    WHERE e.tenant_id=:tenant AND e.branch_id=:branch
    AND e.occurred_at>=:start AND e.occurred_at<:end
    AND (CAST(:source AS varchar) IS NULL OR r.source=:source)
    AND NOT EXISTS (SELECT 1 FROM outcome_event rev WHERE rev.reverses_id=e.id)
)
"""
PERIOD_TOTALS = (
    PERIOD
    + """
SELECT count(DISTINCT entity_id) FILTER (WHERE event_type='visit.completed') AS attended_visits,
       count(DISTINCT entity_id) FILTER (WHERE event_type='visit.no_show') AS no_shows,
       coalesce(sum(amount_minor) FILTER (WHERE event_type='payment.captured'),0) AS captured,
       coalesce(sum(amount_minor) FILTER (WHERE event_type='payment.refunded'),0) AS refunded,
       count(*) AS ledger_events, max(created_at) AS last_sync
FROM e
"""
)
RESPONSE = """
WITH durations AS (
    SELECT extract(epoch FROM (min(e.occurred_at)-l.created_at))/60 AS minutes
    FROM lead l JOIN customer_request r ON r.id=l.request_id
    JOIN outcome_event e ON e.lead_id=l.id AND e.event_type='lead.contacted'
      AND e.occurred_at>=l.created_at AND e.occurred_at<:end
    WHERE l.tenant_id=:tenant AND l.branch_id=:branch
      AND l.created_at>=:start AND l.created_at<:end
      AND (CAST(:source AS varchar) IS NULL OR r.source=:source)
    GROUP BY l.id,l.created_at
)
SELECT count(*) AS denominator,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY minutes) AS median,
       percentile_cont(0.9) WITHIN GROUP (ORDER BY minutes) AS p90 FROM durations
"""
REPEAT = """
WITH visits AS (
    SELECT r.email, e.entity_id, min(e.occurred_at) AS at
    FROM outcome_event e JOIN lead l ON l.id=e.lead_id
    JOIN customer_request r ON r.id=l.request_id
    WHERE e.tenant_id=:tenant AND e.branch_id=:branch
      AND e.event_type='visit.completed' AND e.occurred_at<:end
      AND (CAST(:source AS varchar) IS NULL OR r.source=:source)
    GROUP BY r.email,e.entity_id
), first_visit AS (
    SELECT email,min(at) AS at FROM visits GROUP BY email
), eligible AS (
    SELECT * FROM first_visit WHERE at>=:start AND at<=:end - interval '30 days'
)
SELECT count(*) AS denominator, count(*) FILTER (WHERE EXISTS (
    SELECT 1 FROM visits v WHERE v.email=eligible.email AND v.at>eligible.at
    AND v.at<=eligible.at+interval '30 days'
)) AS numerator FROM eligible
"""


def ratio(numerator, denominator):
    return {
        "numerator": numerator,
        "denominator": denominator,
        "percent": round(100 * numerator / denominator, 2) if denominator else None,
        "status": "measured" if denominator else "insufficient data",
    }


def parameters(scope, now, days, source):
    return {
        "tenant": scope.tenant_id,
        "branch": scope.branch_id,
        "start": now - timedelta(days=days),
        "end": now,
        "mature": now - timedelta(days=7),
        "source": source,
    }


def owner_report(db, scope, now, days, source):
    params = parameters(scope, now, days, source)

    def row(sql):
        return dict(db.execute(text(sql), params).mappings().one())

    cohort, period, response, repeat = (
        row(COHORT_TOTALS),
        row(PERIOD_TOTALS),
        row(RESPONSE),
        row(REPEAT),
    )
    spend = None
    if source is None:
        # Campaign attribution to web/csv is unverified; do not imply it.
        spend = db.execute(
            text("""
            SELECT sum(value) FROM social_metric WHERE tenant_id=:tenant AND branch_id=:branch
            AND kind='ad_spend_minor' AND created_at>=:start AND created_at<:end
        """),
            params,
        ).scalar_one()
    staff_minutes = db.execute(
        text("""
        SELECT sum(w.minutes) FROM staff_work_time w JOIN lead l ON l.id=w.lead_id
        JOIN customer_request r ON r.id=l.request_id
        WHERE w.tenant_id=:tenant AND w.branch_id=:branch
        AND w.occurred_at>=:start AND w.occurred_at<:end
        AND (CAST(:source AS varchar) IS NULL OR r.source=:source)
    """),
        params,
    ).scalar_one()
    return {
        "period": {
            "start": params["start"],
            "end": now,
            "timezone": "Asia/Kolkata",
            "basis": "rolling elapsed days",
            "source": source or "all",
        },
        "coverage": "reconciled local events only; refund date is first observed settlement",
        "last_sync": period["last_sync"],
        "qualified": cohort["qualified"],
        "booked": cohort["booked"],
        "conversion": ratio(cohort["attended"], cohort["qualified"]),
        "unresolved": ratio(cohort["unresolved"], cohort["qualified"]),
        "no_show": ratio(period["no_shows"], period["attended_visits"] + period["no_shows"]),
        "repeat": ratio(repeat["numerator"], repeat["denominator"]),
        "response_minutes": {**response, "basis": "elapsed time, explicit meaningful response"},
        "collections": {
            "currency": "INR",
            "captured_minor": period["captured"],
            "refunded_minor": period["refunded"],
            "net_minor": period["captured"] - period["refunded"],
        },
        "campaign_spend_minor": spend,
        "staff_minutes": staff_minutes,
        "maturity_days": 7,
        "repeat_window_days": 30,
        "detail_endpoint": "/v1/operations/report-details",
    }
