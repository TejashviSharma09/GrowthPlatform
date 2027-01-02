from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.modules.social.routes import Metric, comment_action, followup_open


def test_private_reply_and_followup_boundaries():
    now = datetime.now(UTC)
    assert (
        comment_action("instagram", "comment", True, now - timedelta(days=6), now)
        == "private_reply_preview"
    )
    assert comment_action("instagram", "comment", True, now - timedelta(days=7), now) == "manual"
    assert comment_action("instagram", "live_comment", True, now, now) == "manual"
    assert comment_action("facebook", "comment", True, now, now) == "manual"
    assert comment_action("instagram", "comment", False, now, now) == "ignored"
    assert (
        comment_action("instagram", "comment", True, now + timedelta(seconds=1), now) == "ignored"
    )
    assert followup_open(now - timedelta(hours=23), now)
    assert not followup_open(now - timedelta(hours=24), now)
    assert not followup_open(None, now)


def test_metric_evidence_and_minor_units():
    assert Metric(kind="ad_spend_minor", value=2000, evidence_ref="demo-spend").value == 2000
    with pytest.raises(ValidationError):
        Metric(kind="visit", value=2, evidence_ref="demo-visits")
    with pytest.raises(ValidationError):
        Metric(kind="completed_sale", value=1, evidence_ref="real-customer")
