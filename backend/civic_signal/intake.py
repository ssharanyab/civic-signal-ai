"""Runs the Intake agent once for one report."""

from dataclasses import dataclass
from typing import Protocol

from google.adk.agents import LlmAgent
from google.genai import types
from pydantic import ValidationError

from .llm import AgentError, run_agent
from .schemas import IntakeResult


@dataclass(frozen=True)
class Media:
    mime_type: str
    data: bytes


class Analyser(Protocol):
    async def analyse(self, description: str, media: list[Media]) -> IntakeResult: ...


class UnconfiguredAnalyser:
    """Used when there is no API key. It fails openly instead of faking a result."""

    async def analyse(self, description: str, media: list[Media]) -> IntakeResult:
        raise AgentError("AI_NOT_CONFIGURED")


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
        answer = await run_agent(self._agent, parts, self._timeout)
        try:
            return IntakeResult.model_validate_json(answer)
        except ValidationError as error:
            raise AgentError("AI_INVALID_OUTPUT") from error
