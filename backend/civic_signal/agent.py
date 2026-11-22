
import os
from pathlib import Path

from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.genai import types

from .schemas import IntakeResult


# Load environment variables from backend/.env
BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


INTAKE_INSTRUCTION = """
You are the CivicSignal Intake Agent.

Your job is to understand a citizen's civic complaint
using the supplied photograph and accompanying text.

You must identify:

1. Category:
   ROADS
   STREET_LIGHTING
   SOLID_WASTE
   WATER_SEWAGE
   DRAINAGE
   TREES
   TRAFFIC
   OTHER

2. Subtype:
   Identify the specific problem, such as POTHOLE,
   DAMAGED_FOOTPATH, GARBAGE_DUMP, WATER_LEAK,
   BLOCKED_DRAIN, FALLEN_TREE, or SIGNAL_FAILURE.

3. Severity:
   Use the following initial rubric:
   1 = Low: limited visible damage or minor obstruction.
   2 = Moderate: noticeable damage or disruption.
   3 = High: substantial visible damage or potentially
       serious obstruction or hazard.

   Assess only what is supported by the image and note.
   Do not invent injuries, accidents or traffic conditions.

4. Summary:
   Write one concise, factual description.

5. Visual signature:
   Describe distinctive physical characteristics visible
   in the photograph. This will help a later component
   compare different citizen photographs of the same issue.

6. Needs clarification:
   Set true when the available information is insufficient
   to classify the civic issue reliably.

Important rules:

- Analyze both the photograph and citizen description.
- Distinguish visual observations from citizen claims.
- Never infer GPS coordinates or exact location from an image.
- Do not invent details that are not visible or reported.
- If the issue cannot be classified reliably, use OTHER
  and set needs_clarification to true.
- Do not attempt duplicate matching.
- Do not select a responsible authority.
- Do not draft a complaint.
- Return only the structured result matching the schema.
"""


root_agent = LlmAgent(
    name="intake_agent",
    model=MODEL,
    description=(
        "Analyzes citizen-submitted civic issue photographs "
        "and descriptions, returning structured classifications."
    ),
    instruction=INTAKE_INSTRUCTION,
    output_schema=IntakeResult,
    generate_content_config=types.GenerateContentConfig(
        temperature=0.1,
        max_output_tokens=500,
    ),
    include_contents="none",
)
