import io

import pytest
from alembic import command
from conftest import result
from fastapi.testclient import TestClient
from PIL import Image

from civic_signal import api
from civic_signal.api import create_app
from civic_signal.llm import AgentError

PLACE = {"latitude": 12.9352, "longitude": 77.6145}
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\0" * 40
MP4 = b"\0\0\0\x18ftypisom" + b"\0" * 40


def submit(client, data=PLACE, **kwargs):
    """What the app does: submit, then ask for the analysis unless it was flagged."""
    response = client.post("/reports", data=data, **kwargs)
    assert response.status_code == 201
    body = response.json()
    if body["status"] == "SUBMITTED":
        body = client.post(f"/reports/{body['id']}/analyse").json()
    return body


def event_types(body):
    return [event["type"] for event in body["events"]]


def test_text_only_report_is_analysed_and_can_be_read_back(client):
    body = submit(client, PLACE | {"description": "Streetlight not working"})
    assert body["status"] == "ANALYSED"
    assert body["analysis"]["category"] == "STREET_LIGHTING"
    assert body["emergency"] is None
    assert body["created_at"].endswith("Z")
    assert event_types(body) == ["REPORT_SUBMITTED", "REPORT_ANALYSED"]
    assert client.get(f"/reports/{body['id']}").json() == body


@pytest.mark.parametrize(
    ("data", "kind", "mime"), [(WAV, "audio", "audio/wav"), (MP4, "video", "video/mp4")]
)
def test_voice_or_video_alone_is_enough(client, analyser, data, kind, mime):
    body = submit(client, files={"files": ("x.bin", data)})
    assert body["attachments"] == [{"kind": kind, "mime_type": mime, "size_bytes": len(data)}]
    assert analyser.calls[0][1][0].mime_type == mime
    assert analyser.calls[0][1][0].data == data


def test_photo_metadata_is_removed_before_storage_and_ai(client, analyser, photo_with_gps):
    assert dict(Image.open(io.BytesIO(photo_with_gps)).getexif())
    submit(client, files={"files": ("p.jpg", photo_with_gps)})
    sent = analyser.calls[0][1][0].data
    assert not dict(Image.open(io.BytesIO(sent)).getexif())
    assert b"SecretPhone" not in sent


def test_empty_report_is_refused(client):
    assert client.post("/reports", data=PLACE | {"description": "  "}).status_code == 422


@pytest.mark.parametrize("bad", [{"latitude": 91}, {"longitude": -181}, {"latitude": "nan"}])
def test_impossible_location_is_refused(client, bad):
    data = PLACE | {"description": "Pothole"} | bad
    assert client.post("/reports", data=data).status_code == 422


def test_disguised_file_is_refused(client, analyser):
    response = client.post("/reports", data=PLACE, files={"files": ("p.jpg", b"MZ not a photo")})
    assert response.status_code == 415
    assert analyser.calls == []


def test_oversized_and_too_many_files_are_refused(client, monkeypatch):
    many = [("files", (f"{i}.wav", WAV)) for i in range(5)]
    assert client.post("/reports", data=PLACE, files=many).status_code == 422
    monkeypatch.setattr(api, "MAX_TOTAL_BYTES", 50)
    assert client.post("/reports", data=PLACE, files={"files": ("a", WAV)}).status_code == 413
    monkeypatch.setattr(api, "MAX_BODY_BYTES", 10)
    assert client.post("/reports", data=PLACE | {"description": "x"}).status_code == 413


def test_every_report_gets_the_112_notice_before_any_ai_call(client, analyser):
    body = client.post("/reports", data=PLACE | {"description": "Streetlight is off"}).json()
    assert body["status"] == "SUBMITTED"
    assert "112" in body["safety_notice"]
    assert analyser.calls == []


def test_the_fight_that_exposed_the_gap_is_flagged_on_submit(client, analyser):
    text = {"description": "Two men are hitting each other with sticks right now"}
    body = client.post("/reports", data=PLACE | text).json()
    assert (body["status"], body["emergency"]["call"]) == ("EMERGENCY", "112")
    assert analyser.calls == []


def test_emergency_words_skip_the_ai(client, analyser):
    body = client.post("/reports", data=PLACE | {"description": "People are fighting here"}).json()
    assert body["status"] == "EMERGENCY"
    assert body["emergency"]["call"] == "112"
    assert analyser.calls == []


def test_ai_can_flag_an_emergency_the_words_missed(client, analyser):
    analyser.outcomes = [result(category="PUBLIC_SAFETY", is_emergency=True)]
    body = submit(client, files={"files": ("v.mp4", MP4)})
    assert (body["status"], body["emergency"]["call"]) == ("EMERGENCY", "112")


def test_citizen_can_dismiss_a_false_alarm(client, analyser):
    text = {"description": "Nobody can fight the smell from this garbage"}
    body = client.post("/reports", data=PLACE | text).json()
    assert body["status"] == "EMERGENCY"
    body = client.post(f"/reports/{body['id']}/not-emergency").json()
    assert body["status"] == "ANALYSED"
    assert "EMERGENCY_DISMISSED_BY_CITIZEN" in event_types(body)


def test_clarification_adds_detail_and_analyses_again(client, analyser):
    analyser.outcomes = [
        result(needs_clarification=True, clarification_question="What is broken?"),
        result(),
    ]
    body = submit(client, PLACE | {"description": "It is broken"})
    assert body["status"] == "NEEDS_CLARIFICATION"
    url = f"/reports/{body['id']}/clarifications"
    body = client.post(url, json={"text": "The streetlight"}).json()
    assert body["status"] == "ANALYSED"
    assert analyser.calls[1][0] == "It is broken\nThe streetlight"
    assert client.post(url, json={"text": "again"}).status_code == 409


def test_ai_failure_keeps_the_report_and_retry_works(client, analyser):
    analyser.outcomes = [AgentError("AI_UNAVAILABLE"), result()]
    body = submit(client, PLACE | {"description": "Water leak"}, files={"files": ("a.wav", WAV)})
    assert (body["status"], body["analysis"]) == ("ANALYSIS_FAILED", None)
    body = client.post(f"/reports/{body['id']}/analyse").json()
    assert body["status"] == "ANALYSED"
    assert analyser.calls[1][1][0].data == WAV
    assert client.post(f"/reports/{body['id']}/analyse").status_code == 409


def test_without_a_key_nothing_is_faked(settings, migrated):
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").json()["ai_configured"] is False
        body = submit(client, PLACE | {"description": "Pothole"})
    assert (body["status"], body["analysis"]) == ("ANALYSIS_FAILED", None)
    assert body["events"][-1]["details"] == {"code": "AI_NOT_CONFIGURED"}


def test_unknown_report_is_404(client):
    assert client.get("/reports/nope").status_code == 404


def test_migrations_match_the_models(migrated):
    command.check(migrated)


def find_authority(client, data):
    body = submit(client, PLACE | data)
    return client.post(f"/reports/{body['id']}/authority")


def test_authority_is_found_and_saved(client):
    body = find_authority(client, {"description": "Streetlight is off"}).json()
    assert body["status"] == "AUTHORITY_FOUND"
    assert body["authority"]["contacts"][0]["source_url"] == "https://mock.gov.in/"
    assert client.get(f"/reports/{body['id']}").json() == body
    assert client.post(f"/reports/{body['id']}/authority").status_code == 409


def test_no_contact_is_said_plainly_and_can_be_retried(client, finder):
    finder.outcome = finder.outcome.model_copy(update={"found": False, "contacts": []})
    body = find_authority(client, {"description": "Streetlight is off"}).json()
    assert body["status"] == "AUTHORITY_NOT_FOUND"
    assert "not showing a guess" in body["message"]
    assert client.post(f"/reports/{body['id']}/authority").status_code == 200


def test_slow_search_keeps_the_report_and_tells_the_citizen(client, finder):
    finder.outcome = AgentError("AI_TIMEOUT")
    body = find_authority(client, {"description": "Streetlight is off"}).json()
    assert (body["status"], body["authority"]) == ("ANALYSED", None)
    assert "taking longer than usual" in body["message"]


def test_emergencies_and_other_cities_get_no_authority_search(client, finder):
    assert find_authority(client, {"description": "A shop is on fire"}).status_code == 409
    delhi = {"latitude": 28.61, "longitude": 77.2, "description": "Streetlight is off"}
    assert find_authority(client, delhi).status_code == 422
    assert finder.calls == []
