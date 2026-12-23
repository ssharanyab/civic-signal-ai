"""Shared AI plumbing: time limits, a backup model, timing logs and safe errors."""

import asyncio
import logging
import time
from collections.abc import AsyncGenerator

import httpx2
from google.adk.agents import LlmAgent
from google.adk.models import Gemini, LlmRequest, LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types
from google.genai.errors import APIError
from pydantic import ValidationError

from .config import Settings

logger = logging.getLogger("civic_signal.llm")

ERROR_CODES = {402: "AI_QUOTA", 429: "AI_QUOTA", 401: "AI_KEY_REJECTED", 403: "AI_KEY_REJECTED"}


class AgentError(Exception):
    """`code` is safe to store and show; it never contains the citizen's text."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class ResilientGemini(Gemini):
    """Gemini with a time limit per call and one try on a backup model."""

    fallback_model: str
    call_timeout_seconds: float

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        for model in (self.model, self.fallback_model):
            is_last = model == self.fallback_model
            # The base class edits the request, so each try gets its own copy.
            request = llm_request.model_copy(
                update={"model": model, "config": llm_request.config.model_copy()}
            )
            started = time.perf_counter()
            outcome, responses = "interrupted", []
            try:
                async with asyncio.timeout(self.call_timeout_seconds):
                    responses = [r async for r in self._call(request)]
                outcome = "ok"
            except TimeoutError:
                outcome = "timeout"
                if is_last:
                    raise
            except httpx2.TransportError:
                # The connection dropped before an answer came, so one more try is worth it.
                outcome = "connection_error"
                if is_last:
                    raise
            except APIError as error:
                outcome = f"http_{error.code}"
                # A bad request, key or empty account fails the same way on any model.
                if is_last or not (error.code in {408, 429} or (error.code or 0) >= 500):
                    raise
            finally:
                usage = responses[-1].usage_metadata if responses else None
                logger.info(
                    "llm_call model=%s outcome=%s seconds=%.2f input_tokens=%s output_tokens=%s",
                    model,
                    outcome,
                    time.perf_counter() - started,
                    usage and usage.prompt_token_count,
                    usage and usage.candidates_token_count,
                )
            if outcome == "ok":
                for response in responses:
                    yield response
                return

    def _call(self, request: LlmRequest) -> AsyncGenerator[LlmResponse, None]:
        return super().generate_content_async(request, stream=False)


def default_model() -> ResilientGemini:
    settings = Settings()
    return ResilientGemini(
        model=settings.gemini_model,
        fallback_model=settings.gemini_fallback_model,
        call_timeout_seconds=settings.llm_call_timeout_seconds,
        # The backup model is our retry. Hidden SDK retries would only add waiting.
        retry_options=types.HttpRetryOptions(attempts=1),
    )


async def run_agent(agent: LlmAgent, parts: list[types.Part], timeout_seconds: float) -> str:
    """Run an agent once and return its final text, or raise AgentError."""
    try:
        async with asyncio.timeout(timeout_seconds):
            return await _run(agent, types.Content(role="user", parts=parts))
    except TimeoutError as error:
        raise AgentError("AI_TIMEOUT") from error
    except AgentError:
        raise
    except ValidationError as error:
        raise AgentError("AI_INVALID_OUTPUT") from error
    except APIError as error:
        raise AgentError(ERROR_CODES.get(error.code, "AI_UNAVAILABLE")) from error
    except Exception as error:
        # Any other provider or network failure: the report is kept and can be retried.
        raise AgentError("AI_UNAVAILABLE") from error


async def _run(agent: LlmAgent, message: types.Content) -> str:
    # A fresh runner per run, so one citizen's data never reaches another's session.
    async with InMemoryRunner(agent=agent, app_name="civic_signal") as runner:
        session = await runner.session_service.create_session(
            app_name="civic_signal", user_id="system"
        )
        answer, failed = "", False
        async for event in runner.run_async(
            user_id="system", session_id=session.id, new_message=message
        ):
            # ADK reports an error event first, then raises the exception that says why.
            failed = failed or bool(event.error_code)
            if event.is_final_response() and event.content and event.content.parts:
                answer = "".join(p.text for p in event.content.parts if p.text and not p.thought)
        if failed:
            raise AgentError("AI_UNAVAILABLE")
        return answer
