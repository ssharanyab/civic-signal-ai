import pytest

from civic_signal.safety import looks_like_emergency


@pytest.mark.parametrize(
    "text",
    [
        "There is a fight near the bus stop",
        "A car is ON FIRE",
        "There is fire in the shop",
        "live wire hanging on the footpath",
        "Someone is injured",
        "Two men are hitting each other with sticks right now",
        "He is beating a woman near the shop",
        "A man with a knife is outside",
        "A child was hit by a bus",
        "An old woman has collapsed",
        "There was a road accident here",
        "वे उसे मार रहे हैं",
        "ಇಬ್ಬರು ಹೊಡೆಯುತ್ತಿದ್ದಾರೆ",
        "ಬೆಂಕಿ ಬಿದ್ದಿದೆ",
        "यहाँ मारपीट हो रही है",
    ],
)
def test_emergencies_are_flagged(text):
    assert looks_like_emergency(text)


@pytest.mark.parametrize(
    "text",
    [
        "Streetlight not working",
        "Traffic signal is off at the junction",
        "There is a fire hydrant leaking water",
        "Garbage not collected for a week",
        "Potholes here cause accidents every month",
        "This is an accident prone road",
        "The streetlight pole was hit by a truck",
        "Rain water is hitting the wall",
        "यहाँ गड्ढे से दुर्घटना हो सकती है",
        "ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ",
        "",
    ],
)
def test_ordinary_complaints_are_not(text):
    assert not looks_like_emergency(text)
