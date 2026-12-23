"""HTTP API. Run with: uv run uvicorn civic_signal.api:create_app --factory"""

import logging
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from .agent import build_intake_agent
from .authority import AuthorityFinder, Finder, in_area
from .config import Settings
from .database import make_engine
from .intake import AdkAnalyser, Analyser, Media, UnconfiguredAnalyser
from .llm import AgentError
from .media import MAX_FILES, MAX_TOTAL_BYTES, CheckedMedia, MediaError, check_media
from .models import Attachment, Event, Report, ReportStatus, new_id
from .official_web import OfficialWeb
from .safety import looks_like_emergency
from .schemas import ClarificationIn, EmergencyNotice, IntakeResult, ReportOut

logger = logging.getLogger("civic_signal")

# Form fields and multipart boundaries need a little room beyond the files.
MAX_BODY_BYTES = MAX_TOTAL_BYTES + 1024 * 1024


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


def get_report(report_id: str, session: Annotated[Session, Depends(get_session)]) -> Report:
    report = session.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found.")
    return report


SessionDep = Annotated[Session, Depends(get_session)]
ReportDep = Annotated[Report, Depends(get_report)]


def create_app(
    settings: Settings | None = None,
    analyser: Analyser | None = None,
    finder: Finder | None = None,
) -> FastAPI:
    _show_logs()
    settings = settings or Settings()
    if analyser is None:
        if settings.gemini_api_key:
            analyser = AdkAnalyser(build_intake_agent(), settings.analysis_timeout_seconds)
        else:
            logger.warning("GEMINI_API_KEY is empty: reports are saved but not analysed")
            analyser = UnconfiguredAnalyser()
    finder = finder or AuthorityFinder(OfficialWeb(), settings.authority_timeout_seconds)
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        engine.dispose()

    app = FastAPI(title="CivicSignal AI", version="0.1.0", lifespan=lifespan)
    app.state.sessions = sessionmaker(engine, expire_on_commit=False)
    app.state.analyser = analyser
    app.state.media_dir = settings.media_dir

    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        # Refuse oversized uploads before reading them. Chunked bodies declare no length,
        # so require one.
        if request.method == "POST":
            length = request.headers.get("content-length")
            if length is None and "transfer-encoding" in request.headers:
                return JSONResponse({"detail": "Content-Length is required."}, 411)
            if length and int(length) > MAX_BODY_BYTES:
                return JSONResponse({"detail": "The upload is too large."}, 413)
        return await call_next(request)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "ai_configured": not isinstance(analyser, UnconfiguredAnalyser)}

    @app.post("/reports", status_code=201)
    async def create_report(
        request: Request,
        session: SessionDep,
        latitude: Annotated[float, Form(ge=-90, le=90, allow_inf_nan=False)],
        longitude: Annotated[float, Form(ge=-180, le=180, allow_inf_nan=False)],
        description: Annotated[str, Form(max_length=5000)] = "",
        not_emergency: Annotated[bool, Form()] = False,
        files: Annotated[list[UploadFile] | None, File()] = None,
    ) -> ReportOut:
        description = description.strip()
        checked = await _read_files(files or [])
        if not description and not checked:
            raise HTTPException(422, "Add a description, photo, video or voice note.")

        report = Report(
            id=new_id(),
            description=description,
            latitude=latitude,
            longitude=longitude,
            not_emergency=not_emergency,
        )
        report.events.append(Event(type="REPORT_SUBMITTED"))
        folder = request.app.state.media_dir / report.id
        for position, media in enumerate(checked):
            name = f"{position}.{media.extension}"
            await run_in_threadpool(_write, folder / name, media.data)
            report.attachments.append(
                Attachment(
                    position=position,
                    kind=media.kind,
                    mime_type=media.mime_type,
                    file_name=name,
                    size_bytes=len(media.data),
                )
            )
        session.add(report)
        _flag_by_rules(report)
        # Answer now, without the AI: the citizen must see the 112 notice at once, and an
        # AI failure must never lose a report. The app then calls /analyse.
        session.commit()
        return _to_out(report)

    @app.get("/reports/{report_id}")
    def read_report(report: ReportDep) -> ReportOut:
        return _to_out(report)

    @app.post("/reports/{report_id}/clarifications")
    async def clarify(
        request: Request, session: SessionDep, report: ReportDep, body: ClarificationIn
    ) -> ReportOut:
        if report.status != ReportStatus.NEEDS_CLARIFICATION:
            raise HTTPException(409, "This report is not waiting for more details.")
        text = body.text.strip()
        if not text:
            raise HTTPException(422, "Add some details.")
        report.description = f"{report.description}\n{text}".strip()
        report.events.append(Event(type="CLARIFICATION_ADDED"))
        session.commit()
        await _analyse(request, session, report)
        return _to_out(report)

    @app.post("/reports/{report_id}/not-emergency")
    async def dismiss_emergency(
        request: Request, session: SessionDep, report: ReportDep
    ) -> ReportOut:
        if report.status != ReportStatus.EMERGENCY:
            raise HTTPException(409, "This report is not marked as an emergency.")
        report.not_emergency = True
        report.events.append(Event(type="EMERGENCY_DISMISSED_BY_CITIZEN"))
        session.commit()
        await _analyse(request, session, report)
        return _to_out(report)

    @app.post("/reports/{report_id}/analyse")
    async def analyse_report(request: Request, session: SessionDep, report: ReportDep) -> ReportOut:
        if report.status not in {ReportStatus.SUBMITTED, ReportStatus.ANALYSIS_FAILED}:
            raise HTTPException(409, "This report does not need another analysis.")
        await _analyse(request, session, report)
        return _to_out(report)

    @app.post("/reports/{report_id}/authority")
    async def find_authority(session: SessionDep, report: ReportDep) -> ReportOut:
        if report.status not in {ReportStatus.ANALYSED, ReportStatus.AUTHORITY_NOT_FOUND}:
            raise HTTPException(409, "This report is not ready for an authority search.")
        if not in_area(report.latitude, report.longitude):
            raise HTTPException(422, "Authority search only covers Bengaluru for now.")
        if isinstance(analyser, UnconfiguredAnalyser):
            raise HTTPException(503, "The AI is not configured.")
        try:
            result = await finder.find(IntakeResult.model_validate(report.analysis))
        except AgentError as error:
            logger.warning("authority search failed report=%s code=%s", report.id, error.code)
            report.events.append(
                Event(type="AUTHORITY_SEARCH_FAILED", details={"code": error.code})
            )
            session.commit()
            return _to_out(report)
        report.authority = result.model_dump(mode="json")
        report.status = (
            ReportStatus.AUTHORITY_FOUND if result.found else ReportStatus.AUTHORITY_NOT_FOUND
        )
        details = {"id": result.authority_id, "rejected_contacts": result.rejected_contacts}
        report.events.append(Event(type=str(report.status), details=details))
        session.commit()
        return _to_out(report)

    return app


def _show_logs() -> None:
    # Uvicorn only sets up its own loggers; without this, AI timings would be invisible.
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)


async def _read_files(files: list[UploadFile]) -> list[CheckedMedia]:
    if len(files) > MAX_FILES:
        raise HTTPException(422, f"Attach at most {MAX_FILES} files.")
    checked, total = [], 0
    for file in files:
        data = await file.read(MAX_TOTAL_BYTES + 1)
        try:
            media = await run_in_threadpool(check_media, data)
        except MediaError as error:
            raise HTTPException(415, str(error)) from error
        # Count both sizes: re-encoding a photo can make it larger.
        total += max(len(data), len(media.data))
        if total > MAX_TOTAL_BYTES:
            raise HTTPException(413, "The files are too large in total.")
        checked.append(media)
    return checked


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _flag_by_rules(report: Report) -> bool:
    if report.not_emergency or not looks_like_emergency(report.description):
        return False
    report.status = ReportStatus.EMERGENCY
    report.events.append(Event(type="EMERGENCY_FLAGGED", details={"by": "keyword_rule"}))
    return True


async def _analyse(request: Request, session: Session, report: Report) -> None:
    if _flag_by_rules(report):
        session.commit()
        return

    try:
        folder = request.app.state.media_dir / report.id
        media = [
            Media(a.mime_type, await run_in_threadpool((folder / a.file_name).read_bytes))
            for a in report.attachments
        ]
        result = await request.app.state.analyser.analyse(report.description, media)
    except (AgentError, OSError) as error:
        code = error.code if isinstance(error, AgentError) else "MEDIA_MISSING"
        # Log the ID and code only, never what the citizen wrote.
        logger.warning("analysis failed report=%s code=%s", report.id, code)
        report.status = ReportStatus.ANALYSIS_FAILED
        report.events.append(Event(type="ANALYSIS_FAILED", details={"code": code}))
        session.commit()
        return

    report.analysis = result.model_dump()
    if result.is_emergency and not report.not_emergency:
        report.status = ReportStatus.EMERGENCY
        report.events.append(Event(type="EMERGENCY_FLAGGED", details={"by": "intake_agent"}))
    elif result.needs_clarification:
        report.status = ReportStatus.NEEDS_CLARIFICATION
        report.events.append(Event(type="CLARIFICATION_REQUESTED"))
    else:
        report.status = ReportStatus.ANALYSED
        report.events.append(Event(type="REPORT_ANALYSED"))
    session.commit()


def _to_out(report: Report) -> ReportOut:
    out = ReportOut.model_validate(report)
    ai_says_emergency = out.analysis is not None and out.analysis.is_emergency
    if report.status == ReportStatus.EMERGENCY or ai_says_emergency:
        out.emergency = EmergencyNotice()
    out.message = _message(report)
    return out


def _message(report: Report) -> str | None:
    last = report.events[-1] if report.events else None
    if last and last.type in {"ANALYSIS_FAILED", "AUTHORITY_SEARCH_FAILED"}:
        if last.details.get("code") == "AI_TIMEOUT":
            return "Your report is saved. This is taking longer than usual. Please try again."
        return "Your report is saved, but this step did not work. Please try again later."
    if report.status == ReportStatus.AUTHORITY_NOT_FOUND:
        return "We could not find an official contact, so we are not showing a guess."
    return None
