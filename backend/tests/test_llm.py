"""Time limit and backup model. MOCK: `_call` is replaced, so Gemini is never contacted."""

import asyncio
import logging

import httpx2
import pytest
from google.adk.models import LlmRequest, LlmResponse
from google.genai import types
from google.genai.errors import APIError

from civic_signal.llm import ResilientGemini


class Scripted(ResilientGemini):
    script: dict

    async def _call(self, request):
        action = self.script[request.model]
        if isinstance(action, Exception):
            raise action
        if isinstance(action, int):
            raise APIError(action, {"error": {"message": "mock"}})
        await asyncio.sleep(action)
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part.from_text(text=request.model)])
        )


def model(**script):
    return Scripted(model="main", fallback_model="backup", call_timeout_seconds=0.1, script=script)


async def ask(subject):
    request = LlmRequest(model="main")
    return [r.content.parts[0].text async for r in subject.generate_content_async(request)]


async def test_main_model_is_used_when_it_works():
    assert await ask(model(main=0.0, backup=0.0)) == ["main"]


@pytest.mark.parametrize("problem", [5.0, 429, 503, httpx2.ConnectError("mock")])
async def test_backup_takes_over_when_main_is_slow_or_down(problem):
    assert await ask(model(main=problem, backup=0.0)) == ["backup"]


@pytest.mark.parametrize("code", [400, 402, 403])
async def test_backup_is_not_tried_when_it_would_fail_too(code):
    with pytest.raises(APIError):
        await ask(model(main=code, backup=0.0))


async def test_a_dropped_connection_is_never_logged_as_ok(caplog):
    logging.getLogger("civic_signal").propagate = True
    lost = httpx2.ConnectError("mock")
    with caplog.at_level(logging.INFO, logger="civic_signal.llm"), pytest.raises(type(lost)):
        await ask(model(main=lost, backup=lost))
    assert caplog.text.count("outcome=connection_error") == 2
    assert "outcome=ok" not in caplog.text


async def test_both_slow_gives_up():
    with pytest.raises(TimeoutError):
        await ask(model(main=5.0, backup=5.0))


async def test_each_call_is_timed_in_the_log(caplog):
    logging.getLogger("civic_signal").propagate = True
    with caplog.at_level(logging.INFO, logger="civic_signal.llm"):
        await ask(model(main=503, backup=0.0))
    assert "model=main outcome=http_503" in caplog.text
    assert "model=backup outcome=ok" in caplog.text
