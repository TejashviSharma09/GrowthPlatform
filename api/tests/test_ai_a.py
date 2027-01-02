import httpx
import pytest

from app.modules.ai.foundation import CallBudget, ChatProvider, FakeProvider, generate


def test_fake_and_disabled_provider():
    assert generate([FakeProvider()], "hours?", CallBudget()).draft.handoff
    with pytest.raises(ValueError):
        ChatProvider("openai", "test", "synthetic")


@pytest.mark.parametrize("name", ["openai", "deepseek"])
def test_json_adapter_and_fallback(name):
    def handler(request):
        assert request.headers["Authorization"] == "Bearer synthetic"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": '{"answer":"Ask staff","citations":[],"handoff":true}'}}
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    provider = ChatProvider(
        name, "test", "synthetic", enabled=True, transport=httpx.MockTransport(handler)
    )
    try:
        result = generate([provider], "synthetic", CallBudget())
        assert result.usage.provider == name
        assert result.draft.handoff
        assert generate([provider], "x", CallBudget(calls=0)).usage.provider == "fake"
    finally:
        provider.close()
