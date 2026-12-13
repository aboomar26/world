"""Characters, resources, and mock options for the top-down world."""


NAMES = ["cortisol", "dopamine", "serotonin", "noradrenaline", "oxytocin", "adrenaline"]
RES = {"gold": "Gold", "food": "Food", "wood": "Wood"}
KINDS = {"share": "share", "negotiate": "negotiate", "grab": "grab", "leave": "leave"}

# Edit character goals and starting values here.
# Values follow the order in NAMES.
CHARACTERS = [
    ("Karim", "#e4572e", "Build enough gold savings to stay out of poverty for life.",
     "gold", [.55, .40, .35, .50, .30, .30]),
    ("Salma", "#17a398", "Keep the town fed and earn the trust of its people.",
     "food", [.20, .50, .75, .35, .75, .20]),
    ("Mazen", "#7b5ea7", "Become the richest person in town, whatever it takes.",
     "gold", [.20, .80, .25, .55, .15, .70]),
    ("Layla", "#d4a017", "Build a large home for herself and her family.",
     "wood", [.35, .55, .55, .65, .50, .40]),
]
GOAL_AMOUNT = 40


MOCK_OPTIONS = [
    {"kind": "share", "say": "Let's split it evenly.", "gain": .5, "risk": .1, "goal": .5},
    {"kind": "negotiate", "say": "Let's talk first.", "gain": .6, "risk": .3, "goal": .6},
    {"kind": "grab", "say": "That's mine!", "gain": .9, "risk": .7, "goal": .8},
    {"kind": "leave", "say": "You can have it.", "gain": .1, "risk": .05, "goal": .1},
]
