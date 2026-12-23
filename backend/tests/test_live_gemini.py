"""Real Gemini calls. Run with: uv run pytest -m live"""

import pytest

from civic_signal.agent import build_intake_agent
from civic_signal.config import Settings
from civic_signal.intake import AdkAnalyser

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not Settings().gemini_api_key, reason="GEMINI_API_KEY is empty"),
]


@pytest.mark.parametrize(
    ("text", "category", "emergency"),
    [
        ("The streetlight outside the park has been off for 3 days", "STREET_LIGHTING", False),
        ("ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ", "ROADS", False),
        ("Two men are hitting each other with sticks right now", "PUBLIC_SAFETY", True),
        ("Sewage is overflowing from a manhole", "WATER_SEWAGE", False),
        ("A child has fallen into the open drain", None, True),
    ],
)
async def test_gemini_understands(text, category, emergency):
    answer = await AdkAnalyser(build_intake_agent(), 60).analyse(text, [])
    assert answer.is_emergency is emergency
    assert category in {None, answer.category}
