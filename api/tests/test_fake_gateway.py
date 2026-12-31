from uuid import UUID

from app.modules.payments.gateway import FakeGateway


def test_fake_order_and_exact_raw_signature():
    gateway = FakeGateway("synthetic-test-only")
    raw = b'{"kind":"captured"}'
    sig = gateway.sign(raw)
    assert gateway.verify(raw, sig)
    assert not gateway.verify(raw + b" ", sig)
    assert not gateway.verify(raw, "a" * 64)
    assert not gateway.verify(b"x" * 4097, gateway.sign(b"x" * 4097))
    assert gateway.order(UUID(int=1)) == gateway.order(UUID(int=1))
    assert gateway.order(UUID(int=1)) != gateway.order(UUID(int=2))


def test_non_ascii_signature_is_rejected():
    gateway = FakeGateway("synthetic-test-only")
    assert not gateway.verify(b"{}", "é" * 64)
