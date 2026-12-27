from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CivicCategory = Literal[
    "ROADS",
    "STREET_LIGHTING",
    "SOLID_WASTE",
    "WATER_SEWAGE",
    "DRAINAGE",
    "TREES",
    "TRAFFIC",
    "PUBLIC_SAFETY",
    "OTHER",
]


class IntakeResult(BaseModel):
    """What the Intake agent must return."""

    category: CivicCategory = Field(description="Category of the civic issue")
    subtype: str = Field(description="Specific problem, e.g. POTHOLE or SIGNAL_FAILURE")
    severity: int = Field(ge=1, le=3, description="1 low, 2 moderate, 3 high")
    summary: str = Field(description="One factual sentence in English")
    language: str = Field(description="Main language the citizen used, or 'none'")
    is_emergency: bool = Field(
        description="True if people may be in immediate danger or a crime is in progress"
    )
    needs_clarification: bool = Field(
        description="True if there is too little information to classify the issue reliably"
    )
    clarification_question: str | None = Field(
        default=None, description="One short question for the citizen, in their language"
    )


AuthorityId = Literal["GBA", "BSWML", "BWSSB", "BESCOM", "BTP", "KSPCB", "FOREST", "IPGRS"]
Channel = Literal["PHONE", "EMAIL", "WHATSAPP", "WEB_FORM"]


class ContactProposal(BaseModel):
    channel: Channel
    value: str = Field(description="The phone number, email address or form address")
    quote: str = Field(description="Exact words copied from the page, including the contact")
    source_url: str = Field(description="Address of the page, as returned by read_page")


class AuthorityProposal(BaseModel):
    """What the Authority Finder agent returns. Not trusted until it has been checked."""

    # The reason comes first on purpose: the model must think before it commits to an answer.
    reason: str = Field(
        description="First compare the plausible authorities, then conclude, in 1-3 sentences"
    )
    authority_id: AuthorityId = Field(description="The authority the reason concluded on")
    found: bool = Field(
        description="True only if an official contact for that authority was read on a page"
    )
    contacts: list[ContactProposal] = Field(default_factory=list, max_length=4)


class OfficialContact(BaseModel):
    channel: Channel
    value: str
    quote: str
    source_url: str
    checked_at: datetime


class AuthorityResult(BaseModel):
    """Contacts here were found, word for word, on an official page."""

    found: bool
    authority_id: AuthorityId
    authority_name: str
    # The match itself is the AI's judgement; only the contacts are checked by code.
    reason: str
    contacts: list[OfficialContact]
    rejected_contacts: int = Field(description="Contacts the AI gave that failed the check")


class DraftText(BaseModel):
    """What the Communication agent returns, and what the citizen may edit."""

    subject: str = Field(min_length=1, max_length=150)
    body: str = Field(min_length=1, max_length=4000)


class Draft(DraftText):
    # Room for the lines the app adds around the AI's text.
    body: str = Field(min_length=1, max_length=5000)
    # Goes up with every change, so approval always refers to one exact text.
    version: int
    written_by: Literal["AI", "TEMPLATE", "CITIZEN"]
    ai_problem: str | None = Field(default=None, description="Why the template was used")
    approved_at: datetime | None = None


class DraftEdit(BaseModel):
    subject: str = Field(min_length=1, max_length=150)
    body: str = Field(min_length=1, max_length=5000)
    version: int = Field(description="The version the citizen was editing")


class ApprovalIn(BaseModel):
    version: int = Field(description="The version the citizen read")


class HandoverIn(BaseModel):
    contact: int = Field(ge=0, description="Position in authority.contacts")


class HandoverOut(BaseModel):
    channel: Channel
    official_contact: str
    source_url: str
    link: str | None = Field(description="Opens the citizen's own app. Null when not available.")
    subject: str
    body: str
    demo: bool
    note: str


class EmergencyNotice(BaseModel):
    call: str = "112"
    message: str = (
        "This may be an emergency. Call 112 now. "
        "CivicSignal does not contact emergency services for you."
    )


class ClarificationIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: str
    mime_type: str
    size_bytes: int


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    type: str
    details: dict
    created_at: datetime


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: str
    description: str
    latitude: float
    longitude: float
    analysis: IntakeResult | None
    authority: AuthorityResult | None
    draft: Draft | None
    # Always present, whatever the rules or the AI decide.
    safety_notice: str = "In danger? Call 112 now."
    emergency: EmergencyNotice | None = None
    message: str | None = Field(default=None, description="What to tell the citizen now")
    attachments: list[AttachmentOut]
    events: list[EventOut]
    created_at: datetime
