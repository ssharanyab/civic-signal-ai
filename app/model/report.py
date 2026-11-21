
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    evidence_id: str
    evidence_type: Literal["IMAGE", "TEXT", "AUDIO", "VIDEO"]
    file_path: str | None = None
    description: str | None = None


class Report(BaseModel):
    report_id: str
    original_text: str
    language: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    evidence: list[Evidence] = Field(default_factory=list)
    created_at: datetime
