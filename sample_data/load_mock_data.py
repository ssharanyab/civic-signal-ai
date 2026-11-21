
import json
from pathlib import Path

from app.model.report import Report
from app.model.incident import Incident

BASE_DIR = Path(__file__).parent


def load_reports() -> list[Report]:
    print(f"Loading mock reports from {BASE_DIR / 'mock_report.json'}")
    with open(BASE_DIR / "mock_report.json", encoding="utf-8") as file:
        data = json.load(file)

    return [Report.model_validate(item) for item in data["reports"]]


def load_incidents() -> list[Incident]:
    with open(BASE_DIR / "mock_incidents.json", encoding="utf-8") as file:
        data = json.load(file)

    return [Incident.model_validate(item) for item in data["incidents"]]


if __name__ == "__main__":
    reports = load_reports()
    incidents = load_incidents()

    print(f"Loaded {len(reports)} reports")
    print(f"Loaded {len(incidents)} incidents")
