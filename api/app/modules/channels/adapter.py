"""Network-free preview contract; deliberately cannot communicate with real accounts."""

import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Ref = Annotated[str, Field(pattern=r"^demo-[A-Za-z0-9_-]{1,80}$")]


class InboundEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: Ref
    event_id: Ref
    conversation_ref: Ref
    occurred_at: AwareDatetime
    kind: Literal["enquiry", "opt_out", "human_requested"]


@dataclass(frozen=True)
class Eligibility:
    now: datetime
    last_inbound: datetime | None
    purpose: Literal["service", "marketing"]
    connection_active: bool = False
    global_paused: bool = True
    tenant_paused: bool = True
    human_takeover: bool = True
    opted_out: bool = True
    consent: bool = False
    template_approved: bool = False
    remaining_sends: int = 0
    branch_open: bool = False
    booking_allows: bool = False


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


def check_eligibility(context: Eligibility) -> Decision:
    """Fail closed. This preview policy is not a Meta authorization claim."""
    c = context
    if c.purpose not in {"service", "marketing"}:
        return Decision(False, "invalid_purpose")
    for blocked, reason in (
        (not c.connection_active, "connection_disabled"),
        (c.global_paused or c.tenant_paused, "paused"),
        (c.human_takeover, "human_takeover"),
        (c.opted_out, "opted_out"),
        (c.remaining_sends <= 0, "send_cap"),
        (not c.branch_open, "branch_closed"),
        (not c.booking_allows, "booking_state"),
    ):
        if blocked:
            return Decision(False, reason)
    if c.now.utcoffset() is None or (
        c.last_inbound is not None and c.last_inbound.utcoffset() is None
    ):
        return Decision(False, "invalid_time")
    if c.last_inbound is not None and c.last_inbound > c.now:
        return Decision(False, "invalid_time")
    in_window = c.last_inbound is not None and c.now - c.last_inbound < timedelta(hours=24)
    if c.purpose == "service" and in_window:
        return Decision(True, "service_window")
    if not c.consent:
        return Decision(False, "consent_required")
    if not c.template_approved:
        return Decision(False, "template_required")
    return Decision(True, "approved_template")


@dataclass(frozen=True)
class PreviewReceipt:
    logical_key: UUID
    provider_reference: str
    status: Literal["simulated"] = "simulated"


class ChannelAdapter(Protocol):
    def verify_inbound(self, raw: bytes, signature: str) -> bool: ...
    def normalise_event(self, raw: bytes) -> InboundEvent: ...
    def check_eligibility(self, context: Eligibility) -> Decision: ...
    def send(self, logical_key: UUID, context: Eligibility) -> PreviewReceipt: ...
    def fetch_status(self, logical_key: UUID) -> PreviewReceipt | None: ...


class PreviewAdapter:
    """Process-local fake delivery only. Never call a provider or persist a real send."""

    def __init__(self, secret: str):
        if len(secret) < 32:
            raise ValueError("Preview requires an explicit signing secret")
        self._secret = secret
        self._receipts: dict[UUID, PreviewReceipt] = {}

    def sign(self, raw: bytes) -> str:
        return hmac.new(
            self._secret.encode(), b"growth-channel-preview-v1\x00" + raw, hashlib.sha256
        ).hexdigest()

    def verify_inbound(self, raw: bytes, signature: str) -> bool:
        return (
            len(raw) <= 4096
            and re.fullmatch(r"[0-9a-f]{64}", signature) is not None
            and hmac.compare_digest(self.sign(raw), signature)
        )

    def normalise_event(self, raw: bytes) -> InboundEvent:
        return InboundEvent.model_validate_json(raw)

    def check_eligibility(self, context: Eligibility) -> Decision:
        return check_eligibility(context)

    def send(self, logical_key: UUID, context: Eligibility) -> PreviewReceipt:
        decision = self.check_eligibility(context)
        if not decision.allowed:
            raise ValueError(decision.reason)
        return self._receipts.setdefault(
            logical_key, PreviewReceipt(logical_key, f"demo-message-{logical_key.hex}")
        )

    def fetch_status(self, logical_key: UUID) -> PreviewReceipt | None:
        return self._receipts.get(logical_key)
