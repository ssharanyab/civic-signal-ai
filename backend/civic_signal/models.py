"""Database tables."""

import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String, Text, TypeDecorator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class UTCDateTime(TypeDecorator):
    """SQLite drops time zones; store UTC and always hand back aware datetimes."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("datetime must be timezone-aware")
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class ReportStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    ANALYSED = "ANALYSED"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    EMERGENCY = "EMERGENCY"
    ANALYSIS_FAILED = "ANALYSIS_FAILED"
    AUTHORITY_FOUND = "AUTHORITY_FOUND"
    AUTHORITY_NOT_FOUND = "AUTHORITY_NOT_FOUND"
    DRAFTED = "DRAFTED"
    APPROVED = "APPROVED"
    # The citizen was given a link to their own app. We cannot know whether they sent it.
    HANDED_OVER = "HANDED_OVER"


def new_id() -> str:
    # Random, so one citizen cannot guess another citizen's report address.
    return str(uuid.uuid4())


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_reports_latitude"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_reports_longitude"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    description: Mapped[str] = mapped_column(Text, default="")
    latitude: Mapped[float]
    longitude: Mapped[float]
    status: Mapped[str] = mapped_column(String(32), default=ReportStatus.SUBMITTED, index=True)
    # The citizen reviewed the 112 notice and said this is not an emergency.
    not_emergency: Mapped[bool] = mapped_column(default=False)
    analysis: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    authority: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    draft: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, onupdate=now)

    attachments: Mapped[list["Attachment"]] = relationship(order_by="Attachment.position")
    events: Mapped[list["Event"]] = relationship(order_by="Event.id")


class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(String(8))
    mime_type: Mapped[str] = mapped_column(String(32))
    file_name: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int]


class Event(Base):
    """Append-only history of what happened to a report."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"), index=True)
    type: Mapped[str] = mapped_column(String(48))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
