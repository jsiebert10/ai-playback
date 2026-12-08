import pytest


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    """Tests never call the real model. Override `agents.<module>.structured` to fake answers."""

    async def unavailable(*args, **kwargs):
        raise RuntimeError("LLM disabled in tests")

    monkeypatch.setattr("agents.device.structured", unavailable)
    monkeypatch.setattr("agents.fixer.structured", unavailable)
