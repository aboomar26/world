"""Map and mock options for the three-character world."""


PLACES = {"Market": (300, 90), "Food": (90, 310), "Home": (500, 310)}
MOCK_OPTIONS = [
    {"kind": "cooperate", "say": "Let's work together.", "gain": 0.6, "risk": 0.3},
    {"kind": "trade", "say": "I have a deal for you.", "gain": 0.8, "risk": 0.6},
    {"kind": "compete", "say": "I'll get to the customer first.", "gain": 0.7, "risk": 0.8},
    {"kind": "avoid", "say": "I'm busy right now.", "gain": 0.1, "risk": 0.05},
]
KINDS = tuple(option["kind"] for option in MOCK_OPTIONS)
