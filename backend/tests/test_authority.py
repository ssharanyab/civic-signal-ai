"""All page contents and contacts here are MOCK data. No network or Gemini is used."""

import json

import httpx
import pytest
from conftest import result
from google.adk.models import BaseLlm, LlmResponse
from google.genai import types
from pydantic import PrivateAttr

from civic_signal.authority import AuthorityFinder, excerpt, in_area, verify
from civic_signal.llm import AgentError
from civic_signal.official_web import OfficialWeb, Page, PageError, official_url
from civic_signal.schemas import AuthorityProposal

URL = "https://bwssb.gov.in/contact"
PAGE = Page(
    url=URL,
    title="Mock",
    text=(
        "Mock Board helpline number 080-1234 5678 for complaints. Email help@mock.gov.in today. "
        "WhatsApp complaints 98765 43210. Ambulance number 108. Visitors: 4321 1999"
    ),
    links={"https://bwssb.gov.in/complain": "Register complaint"},
)


def claim(channel, value, quote="", url=URL):
    return {"channel": channel, "value": value, "quote": quote, "source_url": url}


def check(*claims, found=True):
    proposal = AuthorityProposal(
        found=found, authority_id="BWSSB", reason="r", contacts=list(claims)
    )
    return verify(proposal, {URL: PAGE})


@pytest.mark.parametrize(
    "good",
    [
        claim("PHONE", "08012345678", "Mock Board helpline number 080-1234 5678"),
        claim("PHONE", "080-1234 5678", "mock board  HELPLINE number 080-1234 5678"),
        claim("EMAIL", "help@mock.gov.in", "Email help@mock.gov.in today"),
        claim("WHATSAPP", "9876543210", "WhatsApp complaints 98765 43210"),
        claim("WEB_FORM", "https://bwssb.gov.in/complain"),
    ],
)
def test_contacts_on_the_page_are_kept_with_their_source(good):
    outcome = check(good)
    assert outcome.found and outcome.rejected_contacts == 0
    assert outcome.contacts[0].source_url == URL
    assert outcome.contacts[0].checked_at == PAGE.checked_at


@pytest.mark.parametrize(
    "bad",
    [
        claim("PHONE", "1800999", "Mock Board helpline number 1800999"),  # invented quote
        claim("PHONE", "1800999", "Mock Board helpline number"),  # number not in the quote
        claim("PHONE", "1234", "Mock Board helpline number 080-1234 5678"),  # part of a number
        claim("PHONE", "4321", "4321"),  # no words to show whose number it is
        claim("PHONE", "108", "Ambulance number 108"),  # emergency line
        claim("WHATSAPP", "08012345678", "Mock Board helpline number 080-1234 5678"),
        claim("EMAIL", "p@mock.gov.in", "Email help@mock.gov.in today"),  # end of another email
        claim("WEB_FORM", "https://mock.gov.in/invented"),
        claim("WEB_FORM", "https://evil.example/complain"),
        claim("EMAIL", "help@mock.gov.in", "Email help@mock.gov.in", "https://other.gov.in/"),
    ],
)
def test_unsupported_contacts_are_dropped(bad):
    outcome = check(bad)
    assert (outcome.found, outcome.contacts, outcome.rejected_contacts) == (False, [], 1)


PORTAL = "https://ipgrs.karnataka.gov.in/"
PORTAL_PAGE = Page(
    url=PORTAL,
    title="Mock portal",
    text="Praja Seve helpline 7000. Departments: Food 7111 BWSSB 7222 BESCOM 7333",
    links={PORTAL + "form": "Fill the form"},
)


@pytest.mark.parametrize(
    ("contact", "kept"),
    [
        (claim("PHONE", "7222", "Food 7111 BWSSB 7222 BESCOM 7333", PORTAL), True),
        (claim("PHONE", "7000", "Praja Seve helpline 7000", PORTAL), False),
        (claim("PHONE", "7333", "BWSSB 7222 BESCOM 7333", PORTAL), False),
        (claim("WEB_FORM", PORTAL + "form", "Fill the form", PORTAL), False),
    ],
)
def test_shared_portal_contacts_must_carry_the_authority_name(contact, kept):
    proposal = AuthorityProposal(found=True, authority_id="BWSSB", reason="r", contacts=[contact])
    assert verify(proposal, {PORTAL: PORTAL_PAGE}).found is kept


HOME = "https://bwssb.karnataka.gov.in/en"


@pytest.mark.parametrize(
    ("text", "contact", "kept"),
    [
        ("Help line for sanitary workers 98765 43210", claim("PHONE", "9876543210"), False),
        ("Help line for sanitary workers. Public complaints 98765 43210", None, True),
        ("Help line for workers 98765 43210. Citizens can call 98765 43210", None, True),
        ("Complaint lines: 1 98765 43210", None, True),  # "1" is a list number
        ("Complaints", claim("WEB_FORM", HOME, "Complaints"), False),
        ("Complaints", claim("WEB_FORM", HOME + "/form", "Complaints"), True),
        ("Complaints", claim("WEB_FORM", "https://cms.bwssb.gov.in/", "Complaints"), True),
    ],
)
def test_staff_lines_and_home_pages_are_not_citizen_contacts(text, contact, kept):
    contact = contact or claim("PHONE", "9876543210")
    # The quote may leave out "for sanitary workers", so the page itself is checked.
    quote = contact["quote"] or text[-28:]
    page = Page(
        url=HOME,
        title="Mock",
        text=text,
        links={HOME + "/form": "Form", "https://cms.bwssb.gov.in/": "CMS"},
    )
    proposal = AuthorityProposal(
        found=True,
        authority_id="BWSSB",
        reason="r",
        contacts=[contact | {"quote": quote, "source_url": HOME}],
    )
    assert verify(proposal, {HOME: page}).found is kept


def test_one_bad_contact_does_not_remove_a_good_one():
    good = claim("EMAIL", "help@mock.gov.in", "Email help@mock.gov.in today")
    outcome = check(good, claim("PHONE", "999999", "Call 999999"))
    assert (len(outcome.contacts), outcome.rejected_contacts) == (1, 1)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "https://gov.in.example.com",
        "https://fakegov.in",
        "https://user:pass@mock.gov.in",
        "https://mock.gov.in:8080",
        "file:///etc/passwd",
        "http://127.0.0.1",
        "http://169.254.169.254/latest",
        "https://[bad",
    ],
)
def test_unofficial_addresses_are_refused(url):
    with pytest.raises(PageError):
        official_url(url)


def web(handler):
    return OfficialWeb(httpx.MockTransport(handler))


def html(text, status=200, kind="text/html"):
    return httpx.Response(status, text=text, headers={"content-type": kind})


async def test_page_text_and_official_links_are_read_once():
    hits = []

    def handler(request):
        hits.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return html(
            "<title>T</title><script>secret()</script><p>Call  us</p>"
            "<a href='/form'>Complain</a><a href='https://x.com'>X</a>"
        )

    subject = web(handler)
    page = await subject.read("http://mock.gov.in/a")
    await subject.read("https://mock.gov.in/a")
    assert (page.title, page.text) == ("T", "T Call us Complain X")
    assert page.links == {"https://mock.gov.in/form": "Complain"}
    assert hits == ["/robots.txt", "/a"]


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(302, headers={"location": "https://evil.example/"}),
        httpx.Response(302, headers={"location": "/loop"}),
        html("x", status=500),
        html("x", kind="application/pdf"),
        html("x" * (3 * 1024 * 1024 + 1)),
    ],
)
async def test_unsafe_or_broken_pages_are_refused(answer):
    def handler(request):
        return httpx.Response(404) if request.url.path == "/robots.txt" else answer

    with pytest.raises(PageError):
        await web(handler).read("https://mock.gov.in/a")


async def test_robots_rules_are_respected():
    def handler(request):
        assert request.url.path == "/robots.txt"
        return httpx.Response(200, text="User-agent: *\nDisallow: /")

    with pytest.raises(PageError, match="asks automated tools"):
        await web(handler).read("https://mock.gov.in/a")


def test_long_pages_are_cut_around_useful_words():
    text = "filler " * 3000 + "streetlamp desk " + "filler " * 3000 + "Helpline 5555 " + "z " * 3000
    short = excerpt(text, "streetlamp")
    assert "streetlamp desk" in short and "Helpline 5555" in short
    assert len(short) < 7000


def test_area_check():
    assert in_area(12.9352, 77.6145)
    assert not in_area(28.61, 77.2)


class MockLlm(BaseLlm):
    """Opens one page, then answers. MOCK: says nothing about real Gemini quality."""

    model: str = "mock"
    page: str
    answer: dict
    _requests: list = PrivateAttr(default_factory=list)

    @property
    def capabilities(self):
        return super().capabilities.model_copy(update={"output_schema_and_tools": True})

    async def generate_content_async(self, llm_request, stream=False):
        self._requests.append(llm_request)
        if len(self._requests) == 1:
            args = {"url": self.page, "search_for": "helpline"}
            part = types.Part.from_function_call(name="read_page", args=args)
        else:
            part = types.Part.from_text(text=json.dumps(self.answer))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def answer(**changes):
    contact = claim("PHONE", "5555", "Mock Board helpline 5555", "https://bwssb.gov.in/")
    return {"reason": "r", "authority_id": "BWSSB", "found": True, "contacts": [contact]} | changes


def handler(request):
    if request.url.path == "/robots.txt":
        return httpx.Response(404)
    return html("<p>Mock Board helpline 5555</p>")


async def test_agent_reads_a_page_and_only_checked_contacts_come_out():
    invented = claim("PHONE", "7777", "Mock Board helpline 7777", "https://bwssb.gov.in/")
    contacts = [*answer()["contacts"], invented]
    model = MockLlm(page="https://bwssb.gov.in/", answer=answer(contacts=contacts))
    outcome = await AuthorityFinder(web(handler), 10, model).find(result())
    assert [c.value for c in outcome.contacts] == ["5555"]
    assert outcome.rejected_contacts == 1


async def test_contact_from_memory_without_reading_the_page_is_dropped():
    model = MockLlm(page="https://evil.example/", answer=answer())
    # Every page failed, so this is reported as an outage rather than "no contact exists".
    with pytest.raises(AgentError) as caught:
        await AuthorityFinder(web(handler), 10, model).find(result())
    assert caught.value.code == "OFFICIAL_SITES_UNREACHABLE"
