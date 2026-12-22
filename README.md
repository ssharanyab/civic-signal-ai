# CivicSignal AI

Report any civic issue by text, photo, video or voice note. AI agents work out what it is,
find the responsible authority from official public sources, and draft a complaint for the
citizen to approve.

**Status: early development.** Working today: the report API and the emergency check. The Intake
agent is built and tested against a mock model; it has not yet been measured on real Gemini
output. Authority search, complaint drafts and the mobile app are not built yet.

CivicSignal is not affiliated with any government body and does not contact emergency
services. In an emergency in India, call 112.

## Run the backend

Needs [uv](https://docs.astral.sh/uv/). From `backend/`:

```
uv sync
cp .env.example .env        # then add your Gemini API key
uv run alembic upgrade head
uv run uvicorn civic_signal.api:create_app --factory
```

Open http://127.0.0.1:8000/docs to try it. `POST /reports` saves the report and returns the
112 notice immediately; `POST /reports/{id}/analyse` then runs the AI. Without a key, reports are saved but marked
`ANALYSIS_FAILED`; no result is ever faked.

## Test

```
uv run pytest               # mock model, no key needed
uv run pytest -m live       # real Gemini calls, needs a key and may cost money
```
