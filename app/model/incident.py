from pydantic import BaseModel


class Incident(BaseModel):
    incident_id: int
    category: str
    description: str
    latitude: float
    longitude: float
    report_ids: list[int]
    status: str