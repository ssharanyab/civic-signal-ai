"""Runs the real ADK agent and runner with a MOCK model in place of Gemini."""

import asyncio

import pytest
from conftest import result
from google.adk.models import BaseLlm, LlmResponse
from google.genai import types
from google.genai.errors import APIError
from pydantic import PrivateAttr

from civic_signal.agent import build_intake_agent
from civic_signal.intake import AdkAnalyser, Media
from civic_signal.llm import AgentError


class MockLlm(BaseLlm):
    model: str = "mock"
    reply: str = ""
    fail: bool = False
    api_error: int = 0
    delay: float = 0
    _requests: list = PrivateAttr(default_factory=list)

    async def generate_content_async(self, llm_request, stream=False):
        self._requests.append(llm_request)
        await asyncio.sleep(self.delay)
        if self.api_error:
            raise APIError(self.api_error, {"error": {"message": "mock"}})
        if self.fail:
            raise ConnectionError("secret provider detail")
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part.from_text(text=self.reply)])
        )


def analyser(model, timeout=10):
    return AdkAnalyser(build_intake_agent(model), timeout)


async def test_text_and_media_reach_the_model_and_the_reply_is_parsed():
    model = MockLlm(reply=result().model_dump_json())
    answer = await analyser(model).analyse("Light is out", [Media("audio/wav", b"sound")])
    assert answer == result()
    parts = [p for c in model._requests[0].contents for p in c.parts]
    assert any(p.inline_data and p.inline_data.data == b"sound" for p in parts)
    assert any(p.text and "Light is out" in p.text for p in parts)


async def test_reports_do_not_share_memory():
    model = MockLlm(reply=result().model_dump_json())
    subject = analyser(model)
    await subject.analyse("FIRST-CITIZEN", [])
    await subject.analyse("second", [])
    assert "FIRST-CITIZEN" not in str(model._requests[1].contents)


@pytest.mark.parametrize(
    ("model", "timeout", "code"),
    [
        (MockLlm(reply="not json"), 10, "AI_INVALID_OUTPUT"),
        (MockLlm(reply=""), 10, "AI_INVALID_OUTPUT"),
        (MockLlm(fail=True), 10, "AI_UNAVAILABLE"),
        (MockLlm(api_error=402), 10, "AI_QUOTA"),
        (MockLlm(api_error=403), 10, "AI_KEY_REJECTED"),
        (MockLlm(api_error=500), 10, "AI_UNAVAILABLE"),
        (MockLlm(delay=5), 0.2, "AI_TIMEOUT"),
    ],
)
async def test_failures_become_safe_codes(model, timeout, code):
    with pytest.raises(AgentError) as caught:
        await analyser(model, timeout).analyse("x", [])
    assert caught.value.code == code
