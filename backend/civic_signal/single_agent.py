"""One agent that does the Intake and Authority Finder jobs together.

Only the evaluation uses it, to test whether splitting the work helps. It gets the same rules,
model, tool, page limit and contact check as the two agents, so only the split differs.
"""

from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.genai import types
from pydantic import ValidationError

from .agent import INTAKE_INSTRUCTION
from .authority import INSTRUCTION, PageReader, verify
from .llm import AgentError, default_model, run_agent
from .official_web import OfficialWeb
from .schemas import AuthorityProposal, AuthorityResult, IntakeResult

# This Intake rule would forbid the second half of the job.
_SPLIT_ONLY = "- Never name an authority or contact, and never draft a complaint.\n"
assert _SPLIT_ONLY in INTAKE_INSTRUCTION

SINGLE_INSTRUCTION = f"""
You do two jobs for one complaint, in this order, and return both results in one answer.

JOB 1
{INTAKE_INSTRUCTION.replace(_SPLIT_ONLY, "")}
JOB 2
{INSTRUCTION}
Always do job 2, even when job 1 finds an emergency or needs clarification.
"""


# Pydantic lists the last base first, so the model fills in the Intake fields before the authority.
class SingleAnswer(AuthorityProposal, IntakeResult):
    pass


class SingleAgent:
    def __init__(self, web: OfficialWeb, timeout_seconds: float, model: BaseLlm | None = None):
        self._web = web
        self._timeout = timeout_seconds
        self._model = model

    async def run(self, complaint: str) -> tuple[IntakeResult, AuthorityResult]:
        reader = PageReader(self._web)
        agent = LlmAgent(
            name="single_agent",
            model=self._model or default_model(),
            instruction=SINGLE_INSTRUCTION,
            tools=[reader.read_page],
            output_schema=SingleAnswer,
            generate_content_config=types.GenerateContentConfig(
                temperature=0.1, max_output_tokens=4096
            ),
        )
        text = f"<complaint>\n{complaint}\n</complaint>"
        answer = await run_agent(agent, [types.Part.from_text(text=text)], self._timeout)
        try:
            both = SingleAnswer.model_validate_json(answer)
        except ValidationError as error:
            raise AgentError("AI_INVALID_OUTPUT") from error
        if not reader.pages and reader.errors:
            raise AgentError("OFFICIAL_SITES_UNREACHABLE")
        return IntakeResult.model_validate(
            both.model_dump(include=set(IntakeResult.model_fields))
        ), verify(both, reader.pages)
