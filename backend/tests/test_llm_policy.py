import pytest

from app.ingest import split_markdown
from app.llm import ModelUnavailable, with_retry_fallback


class Fake429(Exception):
    status_code = 429


async def test_retry_then_success():
    calls = {"n": 0}

    async def primary():
        calls["n"] += 1
        if calls["n"] < 3:
            raise Fake429("rate limited")
        return "ok"

    async def fallback():
        raise AssertionError("fallback should not be called")

    result = await with_retry_fallback(primary, fallback, base_delay_s=0)
    assert result == "ok"
    assert calls["n"] == 3


async def test_fallback_after_three_failures():
    order = []

    async def primary():
        order.append("p")
        raise Fake429("rate limited")

    async def fallback():
        order.append("f")
        return "from fallback"

    result = await with_retry_fallback(primary, fallback, base_delay_s=0)
    assert result == "from fallback"
    assert order == ["p", "p", "p", "f"]


async def test_non_retryable_fails_fast():
    async def primary():
        raise ValueError("bad request")

    async def fallback():
        raise AssertionError("fallback should not be called for non-retryable errors")

    with pytest.raises(ModelUnavailable):
        await with_retry_fallback(primary, fallback, base_delay_s=0)


def test_split_markdown_by_heading():
    text = (
        "# Page Title\n\nIntro paragraph here.\n\n## First\n\nBody one.\n\n## Second\n\nBody two.\n"
    )
    pieces = split_markdown(text)
    headings = [h for h, _c in pieces]
    assert "First" in headings and "Second" in headings
    assert all("Page Title" in c for _h, c in pieces)


class _FakeRunnable:
    def __init__(self, outcomes):
        self._outcomes = iter(outcomes)

    async def ainvoke(self, messages):
        outcome = next(self._outcomes)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class _FakeModel:
    def __init__(self, outcomes):
        self._outcomes = outcomes

    def with_structured_output(self, schema, **kwargs):
        return _FakeRunnable(self._outcomes)


async def test_call_structured_falls_back_after_primary_exhausts_retries():
    from app.llm import call_structured
    from app.models import DocsAnswer

    primary = _FakeModel([Fake429("limited")] * 3)
    fallback = _FakeModel([DocsAnswer(answer="from fallback", cited=[0])])
    result = await call_structured(DocsAnswer, [], primary_model=primary, fallback_model=fallback)
    assert result.answer == "from fallback"


async def test_call_structured_raises_model_unavailable_when_both_fail():
    from app.llm import ModelUnavailable, call_structured
    from app.models import DocsAnswer

    primary = _FakeModel([Fake429("limited")] * 3)
    fallback = _FakeModel([Fake429("also limited")])
    with pytest.raises(ModelUnavailable):
        await call_structured(DocsAnswer, [], primary_model=primary, fallback_model=fallback)
