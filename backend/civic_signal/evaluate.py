"""Scores the agents on labelled complaints. Makes real Gemini calls.

uv run python -m civic_signal.evaluate ../evaluation/complaints.csv
"""

import asyncio
import csv
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

from .agent import build_intake_agent
from .authority import AuthorityFinder
from .config import Settings
from .intake import AdkAnalyser
from .llm import AgentError
from .official_web import OfficialWeb
from .schemas import AuthorityId, CivicCategory

ALLOWED = {
    "expected_category": set(get_args(CivicCategory)),
    "expected_authority": set(get_args(AuthorityId)),
}
# Gemini's free tier allows 15 requests a minute per model, and one complaint needs several.
# The wait is between complaints, so it does not change the measured times.
SECONDS_BETWEEN_STARTS = 25


def load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    problems = []
    for row in rows:
        for column, allowed in ALLOWED.items():
            labels = {part.strip().upper() for part in (row[column] or "").split("|")} - {""}
            if not labels:
                problems.append(f"complaint {row['id']}: {column} is empty")
            elif labels - allowed:
                problems.append(f"complaint {row['id']}: unknown {column} {labels - allowed}")
            row[column] = sorted(labels)
    if problems:
        raise SystemExit("Finish the labels first:\n  " + "\n  ".join(problems))
    return rows


async def run_one(row: dict, analyser: AdkAnalyser, finder: AuthorityFinder) -> dict:
    record = {**row, "category": None, "authority": None, "contacts": [], "error": None}
    started = time.perf_counter()
    try:
        issue = await analyser.analyse(row["complaint"], [])
        record |= {"category": issue.category, "is_emergency": issue.is_emergency}
        record["intake_seconds"] = round(time.perf_counter() - started, 2)
        found = await finder.find(issue)
        record |= {
            "authority": found.authority_id,
            "reason": found.reason,
            "contacts": [contact.model_dump(mode="json") for contact in found.contacts],
            "rejected_contacts": found.rejected_contacts,
        }
    except AgentError as error:
        record["error"] = error.code
    record["total_seconds"] = round(time.perf_counter() - started, 2)
    return record


def summarise(records: list[dict]) -> dict:
    """Failures count as wrong, so an outage can never improve the score."""
    seconds = [r["total_seconds"] for r in records]
    return {
        "complaints": len(records),
        "category_correct": sum(r["category"] in r["expected_category"] for r in records),
        "authority_correct": sum(r["authority"] in r["expected_authority"] for r in records),
        "right_authority_with_checked_contact": sum(
            r["authority"] in r["expected_authority"] and bool(r["contacts"]) for r in records
        ),
        "contacts_rejected_by_code": sum(r.get("rejected_contacts", 0) for r in records),
        "errors": sum(r["error"] is not None for r in records),
        "median_seconds": round(statistics.median(seconds), 1),
        "slowest_seconds": max(seconds),
    }


async def main(path: Path) -> None:
    rows, settings = load(path), Settings()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is empty.")
    analyser = AdkAnalyser(build_intake_agent(), settings.analysis_timeout_seconds)
    finder = AuthorityFinder(OfficialWeb(), settings.authority_timeout_seconds)
    records = []
    for row in rows:
        if records:
            await asyncio.sleep(max(0, SECONDS_BETWEEN_STARTS - records[-1]["total_seconds"]))
        records.append(await run_one(row, analyser, finder))
    now = datetime.now(UTC)
    report = {
        "run_at": now.isoformat(),
        "model": settings.gemini_model,
        "fallback_model": settings.gemini_fallback_model,
        "data": "synthetic complaints; labels AI-drafted, human-reviewed",
        "summary": summarise(records),
        "records": records,
    }
    folder = path.parent / "results"
    folder.mkdir(exist_ok=True)
    target = folder / f"{now:%Y%m%d-%H%M%S}.json"
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    print(f"Details: {target}")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
