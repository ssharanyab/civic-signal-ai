"""Emergency check that runs before, and independently of, any AI model.

It leans towards false alarms: a needless "call 112" notice costs one tap, a missed
emergency can cost a life. The citizen can dismiss it (`not_emergency=true`).
The Hindi and Kannada phrases still need review by fluent speakers.
"""

import re

_PERSON = (
    r"(him|her|them|me|us|someone|somebody|people|each other|an? (man|woman|boy|girl|child|person))"
)

_ENGLISH = re.compile(
    r"\b("
    # Fire and explosions
    r"on fire|(house|building|shop|car|vehicle|electrical) fire|fire (has )?(broke|broken|started)"
    r"|(a|big|huge|there is|there's) fire(?! (hydrant|station|extinguisher))"
    r"|explosion|exploded|gas leak\w*"
    # Violence and crime
    r"|fight|fighting|fights|stabbed|stabbing|shooting|gunshots?|robbery|kidnap\w*|assault\w*"
    r"|attacking|attacked|molest\w*|riot|rioting"
    rf"|(hitting|beating|punching|kicking|slapping|thrashing|threatening) {_PERSON}"
    r"|being (beaten|robbed|threatened|followed|chased)"
    r"|(with|has|have|holding|carrying) (a |an )?(knife|knives|sword|swords|gun|guns|weapons?)"
    # Injury and danger to life
    r"|bleeding|unconscious|not breathing|injured|heart attack|electrocut\w*|electric shock"
    r"|live wires?|trapped|drowning|suicide"
    r"|(building|wall|bridge) (has )?collapsed"
    r"|(man|woman|boy|girl|child|person|someone) (has )?(just )?collapsed"
    r"|(man|woman|boy|girl|child|person|someone|people) (was|were|got|has been|is) hit by"
    r"|(road|car|bike|bus|truck|auto) accident(?! prone)|accident (has )?just happened"
    r")\b",
    re.IGNORECASE,
)
# \b does not work reliably with Indic vowel signs, so these are plain substrings.
# "Accident" is left out: ordinary pothole complaints often say one *could* happen.
_INDIC = (
    *("आग लग", "मारपीट", "झगड़ा", "घायल", "मार रहे हैं", "खून बह", "चाकू"),
    *("ಬೆಂಕಿ", "ಜಗಳ", "ಹೊಡೆದಾಟ", "ಗಾಯಗೊಂಡ", "ಹೊಡೆಯುತ್ತಿದ್ದಾರೆ", "ಚಾಕು"),
)


def looks_like_emergency(text: str) -> bool:
    return bool(_ENGLISH.search(text)) or any(phrase in text for phrase in _INDIC)
