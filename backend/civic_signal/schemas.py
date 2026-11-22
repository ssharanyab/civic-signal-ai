from typing import Literal
from pydantic import BaseModel, Field

CivicCategory = Literal[
    "ROADS",
    "STREET_LIGHTING",
    "SOLID_WASTE",
    "WATER_SEWAGE",
    "DRAINAGE",
    "TREES",
    "TRAFFIC",
    "OTHER",
]

class IntakeResult(BaseModel):
    category: CivicCategory = Field(
        description="Category of the civic issue"
    )
    subtype: str = Field(
        description="Specific type of the civic issue"
    )
    severity: int = Field(
        ge=1,
        le=3,
        description="Severity rating from 1 to 3"
    )
    summary: str = Field(
        description="Brief summary of the civic issue"
    )
    visual_signature: str = Field(
        description= ("Distinctive visible physical characteristics"
            "useful for comparing reports of the same issue."
        )
    )
    need_clarification: bool = Field(
        description="Indicates if the issue needs further clarification"
    )
