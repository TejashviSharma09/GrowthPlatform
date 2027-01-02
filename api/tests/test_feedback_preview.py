from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.modules.feedback.routes import NEUTRAL, issue_token, reply_code, reply_text, verify_token


def test_feedback_capability():
    key = "synthetic-key"
    booking = uuid4()
    token = issue_token(key, "studio-test", booking, 1000)
    assert verify_token(key, token, 1001) == ("studio-test", booking)
    for bad, now in [(token, 1900), (token + "x", 1001), ("malformed", 1001), (token, 999)]:
        with pytest.raises(HTTPException) as exc:
            verify_token(key, bad, now)
        assert exc.value.status_code == 404
    with pytest.raises(HTTPException):
        verify_token("different-key", token, 1001)


def test_neutral_review_option_and_no_personal_reply():
    assert "positive or negative" in NEUTRAL
    assert reply_code(1) == "apology" and reply_code(5) == "thanks"
    assert "contact our team directly" in reply_text("apology")
    assert "Thank you" in reply_text("thanks")
