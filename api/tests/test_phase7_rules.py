from datetime import UTC, datetime, timedelta

import pytest

from app.modules.operations.rules import RULES, decide


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"stopped": True}, "stop_condition"),
        ({"consent": False}, "permission_missing"),
        ({"paused": True}, "paused"),
        ({"capped": True}, "frequency_cap"),
        ({"stale": True}, "stale_or_closed"),
        ({}, "eligible"),
    ],
)
def test_marketing_guard(change, expected):
    now = datetime(2027, 1, 2, 6, tzinfo=UTC)
    args = dict(
        now=now,
        occurred=now - timedelta(days=1),
        stopped=False,
        consent=True,
        paused=False,
        capped=False,
        stale=False,
    )
    assert decide(RULES["salon"], **(args | change)) == expected
