"""Deterministic fake provider. No network, no real credentials or card data."""

import hashlib
import hmac
import re
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class FakeGateway:
    secret: str

    def merchant(self, branch: UUID) -> str:
        return f"demo-merchant-{branch.hex}"

    def order(self, attempt: UUID) -> str:
        return f"demo-order-{attempt.hex}"

    def refund(self, refund_id: UUID) -> str:
        return f"demo-refund-{refund_id.hex}"

    def sign(self, raw: bytes) -> str:
        return hmac.new(self.secret.encode(), raw, hashlib.sha256).hexdigest()

    def verify(self, raw: bytes, signature: str) -> bool:
        return (
            len(raw) <= 4096
            and re.fullmatch(r"[0-9a-f]{64}", signature) is not None
            and hmac.compare_digest(self.sign(raw), signature)
        )
