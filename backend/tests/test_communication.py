"""Drafting, approval and handover. All contacts and AI answers here are MOCK data."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import result
from google.adk.models import BaseLlm, LlmResponse
from google.genai import types

from civic_signal.communication import CommunicationAgent, handover, unsupported
from civic_signal.llm import AgentError
from civic_signal.schemas import Draft, DraftText, OfficialContact

PLACE = {"latitude": 12.9352, "longitude": 77.6145}


def text(body, subject="Streetlight not working"):
    return DraftText(subject=subject, body=body)


@pytest.mark.parametrize(
    ("body", "words", "problem"),
    [
        ("It has been off for 7 days.", "Off for 7 days", None),
        ("It has been off for 7 days.", "೭ ದಿನದಿಂದ ಇಲ್ಲ", None),  # same number, Kannada digit
        ("It has been off for 7 days.", "Off for a while", "new_number"),
        ("An accident happened here.", "It is dark here", "new_serious_claim"),
        ("An accident happened here.", "There was an accident", None),
        ("See https://evil.example now.", "It is dark", "link_or_email"),
        ("Write to a@b.in today.", "It is dark", "link_or_email"),
        ("Call Ravi on 98765 01234.", "Ravi 98765 01234 fell", "phone_number"),
        ("Regards, [Your name]", "It is dark", "placeholder"),
    ],
)
def test_invented_facts_are_caught(body, words, problem):
    assert unsupported(text(body), words) == problem


class MockLlm(BaseLlm):
    answer: str

    async def generate_content_async(self, llm_request, stream=False):
        part = types.Part.from_text(text=self.answer)
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


async def ask(answer):
    agent = CommunicationAgent(5, MockLlm(model="mock", answer=answer))
    return await agent.draft(result(), "Off for a week", "Mock authority")


async def test_agent_returns_a_checked_draft():
    good = {"subject": "Streetlight off", "body": "The streetlight is off. Please fix it."}
    assert (await ask(json.dumps(good))).subject == "Streetlight off"
    with pytest.raises(AgentError, match="DRAFT_UNSUPPORTED"):
        await ask(json.dumps(good | {"body": "Off for 90 days."}))
    with pytest.raises(AgentError):
        await ask("not json")


def contact(channel, value):
    return OfficialContact(
        channel=channel,
        value=value,
        quote="mock",
        source_url="https://mock.gov.in/",
        checked_at="2026-12-25T00:00:00Z",
    )


DRAFT = Draft(subject="A & B", body="Line 1\nLine 2 ಕನ್ನಡ", version=1, written_by="AI")


def test_email_link_opens_with_the_exact_text():
    link = handover(contact("EMAIL", "real@mock.gov.in"), DRAFT, None).link
    parts = urlsplit(link)
    assert (parts.scheme, parts.path) == ("mailto", "real@mock.gov.in")
    fields = parse_qs(parts.query)
    assert fields == {"subject": ["A & B"], "body": ["Line 1\r\nLine 2 ಕನ್ನಡ"]}


@pytest.mark.parametrize(
    ("channel", "value", "start"),
    [
        ("WHATSAPP", "98765 43210", "https://wa.me/919876543210?text="),
        ("WHATSAPP", "+91 98765 43210", "https://wa.me/919876543210?text="),
        ("PHONE", "080-1234 5678", "tel:08012345678"),
        ("WEB_FORM", "https://mock.gov.in/form", "https://mock.gov.in/form"),
    ],
)
def test_other_links(channel, value, start):
    assert handover(contact(channel, value), DRAFT, None).link.startswith(start)


@pytest.mark.parametrize(
    ("channel", "value"),
    [("EMAIL", "real@mock.gov.in"), ("WHATSAPP", "98765 43210"), ("PHONE", "080-1234 5678")],
)
def test_demo_links_never_point_at_the_real_authority(channel, value):
    out = handover(contact(channel, value), DRAFT, "demo@example.com")
    assert out.demo and out.note.startswith("DEMO")
    link = out.link or ""
    assert "real" not in link and "43210" not in link and "tel:" not in link


def drafted(client):
    data = PLACE | {"description": "Streetlight is off"}
    url = f"/reports/{client.post('/reports', data=data).json()['id']}"
    for step in ("analyse", "authority", "draft"):
        body = client.post(f"{url}/{step}").json()
    return url, body


def test_whole_path_from_draft_to_handover(client):
    url, body = drafted(client)
    assert (body["status"], body["draft"]["written_by"]) == ("DRAFTED", "AI")
    letter = body["draft"]["body"]
    assert "Mock body." in letter and "q=12.93520,77.61450" in letter
    assert client.post(f"{url}/handover", json={"contact": 0}).status_code == 409

    body = client.post(f"{url}/approve", json={"version": 1}).json()
    assert body["status"] == "APPROVED" and body["draft"]["approved_at"]
    out = client.post(f"{url}/handover", json={"contact": 0}).json()
    assert (out["demo"], out["link"], out["official_contact"]) == (True, None, "0000")
    body = client.get(url).json()
    assert body["status"] == "HANDED_OVER"
    assert "cannot see whether you sent it" in body["message"]
    assert "Mock body" not in json.dumps(body["events"])
    assert client.post(f"{url}/handover", json={"contact": 9}).status_code == 422


def test_an_edit_cancels_the_approval(client):
    url, _ = drafted(client)
    client.post(f"{url}/approve", json={"version": 1})
    edit = {"subject": "My\nsubject", "body": "My own words", "version": 1}
    body = client.put(f"{url}/draft", json=edit).json()
    assert (body["status"], body["draft"]["approved_at"]) == ("DRAFTED", None)
    assert (body["draft"]["subject"], body["draft"]["written_by"]) == ("My subject", "CITIZEN")
    assert client.post(f"{url}/handover", json={"contact": 0}).status_code == 409
    # Approving or editing the old text is refused.
    assert client.post(f"{url}/approve", json={"version": 1}).status_code == 409
    assert client.put(f"{url}/draft", json=edit).status_code == 409
    assert client.post(f"{url}/approve", json={"version": 2}).json()["status"] == "APPROVED"


@pytest.mark.parametrize("code", ["AI_TIMEOUT", "DRAFT_UNSUPPORTED"])
def test_template_is_used_and_labelled_when_the_ai_fails(client, drafter, code):
    drafter.outcome = AgentError(code)
    _, body = drafted(client)
    draft = body["draft"]
    assert (draft["written_by"], draft["ai_problem"]) == ("TEMPLATE", code)
    assert "The citizen reports a streetlight that is not working." in draft["body"]


def test_no_draft_without_a_checked_contact(client, finder):
    finder.outcome = finder.outcome.model_copy(update={"found": False, "contacts": []})
    url, body = drafted(client)
    assert client.post(f"{url}/draft").status_code == 409
    assert client.get(url).json()["draft"] is None
