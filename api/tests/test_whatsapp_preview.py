from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.whatsapp.routes import FLAGS, Setup, appointment_copy, classify, readiness


@pytest.mark.parametrize(
    "message", ["STOP", "Please unsubscribe me", "don't contact me again", "no more messages"]
)
def test_opt_out(message):
    assert classify(message) == "opt_out"


@pytest.mark.parametrize(
    "message",
    ["What is the price?", "I was charged twice", "Can I speak to a human?", "unknown language"],
)
def test_fallback(message):
    assert classify(message) == "human_requested"


def test_setup_and_copy():
    assert classify("Opening hours!") == "enquiry"
    row = dict.fromkeys(FLAGS, True)
    assert readiness(row) == {"ready_for_preview": True, "pending": [], "live_enabled": False}
    row["test_opt_in"] = False
    assert readiness(row)["pending"] == ["test_opt_in"]
    with pytest.raises(ValidationError):
        Setup(account_id="real-number", evidence="demo-" + uuid4().hex, **row)
    assert "awaiting confirmation" in appointment_copy("held")
    assert "is confirmed" in appointment_copy("confirmed")
    assert "confirmed" not in appointment_copy("cancelled")
