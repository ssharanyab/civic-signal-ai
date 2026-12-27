import io
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image

from civic_signal.api import create_app
from civic_signal.config import Settings
from civic_signal.schemas import AuthorityResult, DraftText, IntakeResult, OfficialContact

BACKEND = Path(__file__).resolve().parents[1]


def result(**changes) -> IntakeResult:
    values = {
        "category": "STREET_LIGHTING",
        "subtype": "STREETLIGHT_OUT",
        "severity": 2,
        "summary": "The citizen reports a streetlight that is not working.",
        "language": "English",
        "is_emergency": False,
        "needs_clarification": False,
    }
    return IntakeResult(**values | changes)


class FakeAnalyser:
    """MOCK: stands in for Gemini. Says nothing about real AI quality."""

    def __init__(self):
        self.outcomes = [result()]
        self.calls = []

    async def analyse(self, description, media):
        self.calls.append((description, media))
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeFinder:
    """MOCK: stands in for the Authority Finder. The contact below is not real."""

    def __init__(self):
        self.outcome = AuthorityResult(
            found=True,
            authority_id="GBA",
            authority_name="Mock authority",
            reason="Mock reason",
            contacts=[
                OfficialContact(
                    channel="PHONE",
                    value="0000",
                    quote="Mock helpline 0000",
                    source_url="https://mock.gov.in/",
                    checked_at="2026-12-22T00:00:00Z",
                )
            ],
            rejected_contacts=0,
        )
        self.calls = []

    async def find(self, issue):
        self.calls.append(issue)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class FakeDrafter:
    """MOCK: stands in for the Communication agent."""

    def __init__(self):
        self.outcome = DraftText(subject="Mock subject", body="Mock body.")

    async def draft(self, issue, words, authority):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@pytest.fixture
def drafter():
    return FakeDrafter()


@pytest.fixture
def finder():
    return FakeFinder()


@pytest.fixture
def settings(tmp_path):
    return Settings(
        gemini_api_key="",
        demo_mode=True,
        demo_email="demo@example.com",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        media_dir=tmp_path / "media",
    )


@pytest.fixture
def migrated(settings):
    # Use the real migrations, so tests fail if they drift from the code.
    config = Config(BACKEND / "alembic.ini")
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    config.attributes["database_url"] = settings.database_url
    command.upgrade(config, "head")
    return config


@pytest.fixture
def analyser():
    return FakeAnalyser()


@pytest.fixture
def client(settings, migrated, analyser, finder, drafter):
    with TestClient(create_app(settings, analyser, finder, drafter)) as test_client:
        yield test_client


@pytest.fixture
def photo_with_gps():
    image = Image.new("RGB", (40, 20), "red")
    exif = Image.Exif()
    exif.get_ifd(0x8825)[2] = (12.0, 58.0, 0.0)
    exif[0x010F] = "SecretPhone"
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()
