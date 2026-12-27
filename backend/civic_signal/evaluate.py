"""Scores the agents on labelled complaints. Makes real Gemini calls.

uv run python -m civic_signal.evaluate ../evaluation/new_complaints.csv
uv run python -m civic_signal.evaluate ../evaluation/new_complaints.csv --compare --rounds 3
"""

import argparse
import asyncio
import csv
import json
import logging
import statistics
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
from .schemas import AuthorityId, AuthorityResult, CivicCategory, IntakeResult
from .single_agent import SingleAgent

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


class CallCounter(logging.Handler):
    """Counts AI calls and tokens from the log line that llm.py writes for every call."""

    def __init__(self):
        super().__init__()
        self.reset()

    def reset(self) -> None:
        self.calls = self.failed_calls = self.tokens = 0

    def emit(self, record: logging.LogRecord) -> None:
        if str(record.msg).startswith("llm_call"):
            _model, outcome, _seconds, tokens_in, tokens_out = record.args
            self.calls += 1
            self.failed_calls += outcome != "ok"
            self.tokens += (tokens_in or 0) + (tokens_out or 0)


class TwoAgents:
    """What the app does: the Finder sees only the Intake agent's summary."""

    def __init__(self, analyser: AdkAnalyser, finder: AuthorityFinder):
        self._analyser = analyser
        self._finder = finder
        self.issue: IntakeResult | None = None

    async def run(self, complaint: str) -> tuple[IntakeResult, AuthorityResult]:
        self.issue = None
        self.issue = await self._analyser.analyse(complaint, [])
        return self.issue, await self._finder.find(self.issue)


async def run_one(row: dict, system: TwoAgents | SingleAgent, counter: CallCounter) -> dict:
    record = {**row, "category": None, "authority": None, "contacts": [], "error": None}
    counter.reset()
    started = time.perf_counter()
    issue = None
    try:
        issue, found = await system.run(row["complaint"])
        record |= {
            "authority": found.authority_id,
            "reason": found.reason,
            "contacts": [contact.model_dump(mode="json") for contact in found.contacts],
            "rejected_contacts": found.rejected_contacts,
        }
    except AgentError as error:
        record["error"] = error.code
        issue = getattr(system, "issue", None)  # Intake may have worked before the Finder failed.
    record["total_seconds"] = round(time.perf_counter() - started, 2)
    if issue:
        record |= {"category": issue.category, "is_emergency": issue.is_emergency}
    record |= {
        "ai_calls": counter.calls,
        "failed_ai_calls": counter.failed_calls,
        "tokens": counter.tokens,
    }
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
        "ai_calls": sum(r.get("ai_calls", 0) for r in records),
        "tokens": sum(r.get("tokens", 0) for r in records),
    }


async def main(path: Path, compare: bool, rounds: int) -> None:
    rows = load(path)
    settings = Settings()
    counter = CallCounter()
    log = logging.getLogger("civic_signal.llm")
    log.setLevel(logging.INFO)
    log.addHandler(counter)
    web = OfficialWeb()
    intake_limit = settings.analysis_timeout_seconds
    finder_limit = settings.authority_timeout_seconds
    systems = {
        "two_agents": TwoAgents(
            AdkAnalyser(build_intake_agent(), intake_limit), AuthorityFinder(web, finder_limit)
        )
    }
    if compare:
        systems["single_agent"] = SingleAgent(web, intake_limit + finder_limit)
    folder = path.parent / "results"
    folder.mkdir(exist_ok=True)
    last_start = -float(SECONDS_BETWEEN_STARTS)
    for number in range(1, rounds + 1):
        records = {name: [] for name in systems}
        for position, row in enumerate(rows):
            # Take turns going first. Both share one page cache, so the second one starts warm.
            order = list(systems) if (position + number) % 2 else list(systems)[::-1]
            for name in order:
                wait = last_start + SECONDS_BETWEEN_STARTS - time.monotonic()
                await asyncio.sleep(max(0, wait))
                last_start = time.monotonic()
                records[name].append(await run_one(row, systems[name], counter))
        # Saved after every round, so a later failure cannot lose finished work.
        for name, done in records.items():
            _save(folder, path, name, number, done, settings)


def _save(
    folder: Path, path: Path, system: str, number: int, records: list[dict], settings: Settings
) -> None:
    now = datetime.now(UTC)
    report = {
        "run_at": now.isoformat(),
        "system": system,
        "round": number,
        "complaints_file": path.name,
        "model": settings.gemini_model,
        "fallback_model": settings.gemini_fallback_model,
        "data": "synthetic complaints; see evaluation/README.md for how labels were made",
        "summary": summarise(records),
        "records": records,
    }
    target = folder / f"{now:%Y%m%d-%H%M%S}-{system}.json"
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(system, "round", number, json.dumps(report["summary"], indent=2), flush=True)
    print(f"Details: {target}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("complaints", type=Path)
    parser.add_argument("--compare", action="store_true", help="also run the single agent")
    parser.add_argument("--rounds", type=int, default=1)
    options = parser.parse_args()
    asyncio.run(main(options.complaints, options.compare, options.rounds))
