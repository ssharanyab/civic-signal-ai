"""MOCK model and pages: these check the comparison itself, not AI quality."""

import logging

from conftest import result
from test_authority import MockLlm, answer, claim, handler, web

from civic_signal.evaluate import CallCounter, run_one
from civic_signal.llm import AgentError
from civic_signal.single_agent import SINGLE_INSTRUCTION, SingleAgent

ROW = {"complaint": "c", "expected_category": ["ROADS"], "expected_authority": ["BWSSB"]}


async def test_single_agent_gets_the_same_contact_check():
    invented = claim("PHONE", "7777", "Mock Board helpline 7777", "https://bwssb.gov.in/")
    both = result().model_dump() | answer(contacts=[*answer()["contacts"], invented])
    model = MockLlm(page="https://bwssb.gov.in/", answer=both)
    issue, found = await SingleAgent(web(handler), 10, model).run("a complaint")
    assert issue == result()
    assert [c.value for c in found.contacts] == ["5555"]
    assert found.rejected_contacts == 1


def test_single_agent_is_not_told_to_avoid_authorities():
    assert "Never name an authority" not in SINGLE_INSTRUCTION
    assert "Never guess the location" in SINGLE_INSTRUCTION


async def test_intake_result_still_counts_when_the_finder_fails():
    class HalfBroken:
        issue = result(category="ROADS")

        async def run(self, complaint):
            raise AgentError("AI_TIMEOUT")

    record = await run_one(ROW, HalfBroken(), CallCounter())
    assert (record["category"], record["authority"]) == ("ROADS", None)
    assert record["error"] == "AI_TIMEOUT"


def test_calls_and_tokens_are_counted_from_the_real_log_line():
    counter, log = CallCounter(), logging.getLogger("test_counter")
    log.addHandler(counter)
    log.setLevel(logging.INFO)
    line = "llm_call model=%s outcome=%s seconds=%.2f input_tokens=%s output_tokens=%s"
    log.info(line, "m", "http_429", 0.1, None, None)
    log.info(line, "m", "ok", 1.0, 100, 20)
    assert (counter.calls, counter.failed_calls, counter.tokens) == (2, 1, 120)
