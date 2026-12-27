# CivicSignal AI

A multi-agent system for reporting civic problems in Bengaluru. Describe a problem in text, or add a
photo, video or voice note. AI agents work out what it is, find the responsible authority on official
government websites, and draft a complaint. You approve it and send it yourself.

![Demo: a factory smoke complaint, then a fight that stops with the 112 notice](docs/demo.gif)

*Recorded on an Android emulator with real Gemini calls. Pauses between taps are cut; the AI wait is
not. [Video](docs/demo.mp4) · [How to give the demo](docs/DEMO.md)*

CivicSignal is a personal project, not affiliated with any government body. It never sends a
complaint and does not contact emergency services. In an emergency in India, call 112.

## How it works

```mermaid
flowchart TD
    A[Report: text, photo, video or voice] --> B{Emergency words?}
    B -- yes --> E[Show the 112 notice and stop]
    B -- no --> C[Intake agent<br/>category, summary, emergency check]
    C -- danger --> E
    C -- unclear --> Q[Ask the citizen one question]
    Q --> B
    C --> D[Authority Finder agent<br/>reads .gov.in and .nic.in pages with a tool]
    D --> V[Code check<br/>drops contacts not on a page it read]
    V -- none left --> N[Say so. Never guess]
    V --> F[Communication agent<br/>drafts the complaint]
    F --> H[Citizen edits and approves]
    H --> O[Opens the citizen's own mail, WhatsApp or official page]
```

Ordinary code controls the order of the steps. The AI makes three judgements: what the problem is,
who is responsible, and how to word the complaint. Only the Authority Finder chooses its own actions.

**Built with:** Python, FastAPI, SQLAlchemy, SQLite, Google ADK, Gemini, Flutter, Docker, GitHub
Actions.

## Decisions worth knowing

- **Contacts are checked by code, not trusted from the AI.** A phone number or email must be on an
  official page read during that search, or it is dropped.
- **Approval belongs to one exact text.** Any edit cancels it.
- **Drafts are checked too.** If the AI adds a number, link or serious claim the citizen did not make,
  a plain template is used and labelled as one.
- **Failures are visible.** A slow or failed AI call gets one try on a backup model. After that the
  report is kept and the citizen can try again. No result is faked.

## Results

On 20 new synthetic complaints that were not used to build the agents, each run three times:

| | Two agents (this app) | One agent doing both jobs |
|---|---|---|
| Right authority | 20, 19, 20 of 20 | 19, 19, 19 of 20 |
| Right authority and a contact that passed the check | 18, 18, 17 of 20 | 13, 13, 14 of 20 |
| Median time per complaint | 12.7, 8.4, 5.7 s | 6.3, 4.8, 4.5 s |
| AI calls, all three rounds | 233 | 144 |

Splitting the work made little difference to choosing the authority. It gave more usable contacts,
but it is slower and makes more AI calls. The set is small. An AI
drafted its labels and the project owner reviewed them. See
[the method and its limits](evaluation/README.md).

Not measured: draft quality, and accuracy on photos, videos or voice notes.

## Limits

- Bengaluru only. Drafts and app screens are in English only.
- **Do not make the backend public.** It has no login.
- Android only, not in any app store, and tested on an emulator rather than a real phone. Video, the
  gallery and real speech have not been tested in the app, nor has the filled-in email it opens.
- The choice of authority is the AI's judgement and can be wrong.
- The app does not keep a list of past reports.
- Use made-up reports with a free Gemini key. Google may use free-tier content to improve its products
  and [people may read it](https://ai.google.dev/gemini-api/terms).
- `DEMO_MODE` is on by default: email goes to a reserved test address, WhatsApp has no recipient and
  phone numbers cannot be tapped. **Links to official web pages open the real page.**

## Run the backend

Needs [uv](https://docs.astral.sh/uv/). From `backend/`:

```
uv sync
cp .env.example .env        # then add your Gemini API key
uv run alembic upgrade head
uv run uvicorn civic_signal.api:create_app --factory
```

Open http://127.0.0.1:8000/docs to try it. `POST /reports` saves the report and returns the
112 notice immediately; `POST /reports/{id}/analyse` then runs the AI,
and `POST /reports/{id}/authority` looks for the official contact. After that come `/draft`
(`POST` to create, `PUT` to edit), `/approve` and `/handover`. Without a key, reports are saved
but marked `ANALYSIS_FAILED`; no result is ever faked.

To run it in Docker, or to put a private copy on Cloud Run, see [DEPLOY.md](DEPLOY.md).

## Run the Android app

Needs Flutter 3.27 and a running backend. From `mobile_app/`:

```
flutter run                                                   # Android emulator
adb reverse tcp:8000 tcp:8000                                 # real phone over USB, then:
flutter run --dart-define=API_URL=http://localhost:8000
```

The backend only covers Bengaluru, so set the emulator's location there:
`adb emu geo fix 77.6145 12.9352`.

## Test

```
uv run pytest               # mock model, no key needed
uv run pytest -m live       # real Gemini calls, needs a key and may cost money
```

From `mobile_app/`:

```
flutter test                # fake backend and fake phone
```

GitHub Actions (`.github/workflows/ci.yml`) runs the mock tests, the app tests and a Docker start-up
check on every pull request and every push to `main`. It never calls Gemini.
