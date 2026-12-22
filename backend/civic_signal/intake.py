"""Runs the Intake agent once for one report."""

import asyncio
from dataclasses import dataclass
from typing import Protocol

from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.genai import types
from google.genai.errors import APIError
from pydantic import ValidationError

from .schemas import IntakeResult


@dataclass(frozen=True)
class Media:
    mime_type: str
    data: bytes


class IntakeError(Exception):
    """`code` is safe to store and show; it never contains the citizen's text."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class Analyser(Protocol):
    async def analyse(self, description: str, media: list[Media]) -> IntakeResult: ...


class UnconfiguredAnalyser:
    """Used when there is no API key. It fails openly instead of faking a result."""

    async def analyse(self, description: str, media: list[Media]) -> IntakeResult:
        raise IntakeError("AI_NOT_CONFIGURED")


class AdkAnalyser:
    def __init__(self, agent: LlmAgent, timeout_seconds: float):
        self._agent = agent
        self._timeout = timeout_seconds

    async def analyse(self, description: str, media: list[Media]) -> IntakeResult:
        parts = [types.Part.from_bytes(data=m.data, mime_type=m.mime_type) for m in media]
        parts.append(
            types.Part.from_text(
                text=f"<complaint>\n{description or '(no text supplied)'}\n</complaint>"
            )
        )
        try:
            async with asyncio.timeout(self._timeout):
                answer = await self._run(types.Content(role="user", parts=parts))
        except TimeoutError as error:
            raise IntakeError("AI_TIMEOUT") from error
        except IntakeError:
            raise
        except ValidationError as error:
            raise IntakeError("AI_INVALID_OUTPUT") from error
        except APIError as error:
            # 402 no credit, 429 rate limit, 401/403 bad key: retrying at once won't help.
            codes = {
                402: "AI_QUOTA",
                429: "AI_QUOTA",
                401: "AI_KEY_REJECTED",
                403: "AI_KEY_REJECTED",
            }
            raise IntakeError(codes.get(error.code, "AI_UNAVAILABLE")) from error
        except Exception as error:
            # Any provider or network failure: the report is kept and can be retried.
            raise IntakeError("AI_UNAVAILABLE") from error

        try:
            return IntakeResult.model_validate_json(answer)
        except ValidationError as error:
            raise IntakeError("AI_INVALID_OUTPUT") from error

    async def _run(self, message: types.Content) -> str:
        # A fresh runner per report, so one citizen's data never reaches another's session.
        async with InMemoryRunner(agent=self._agent, app_name="civic_signal") as runner:
            session = await runner.session_service.create_session(
                app_name="civic_signal", user_id="intake"
            )
            answer, failed = "", False
            async for event in runner.run_async(
                user_id="intake", session_id=session.id, new_message=message
            ):
                # ADK reports an error event first, then raises the exception that says why.
                failed = failed or bool(event.error_code)
                if event.is_final_response() and event.content and event.content.parts:
                    answer = "".join(
                        p.text for p in event.content.parts if p.text and not p.thought
                    )
            if failed:
                raise IntakeError("AI_UNAVAILABLE")
            return answer
