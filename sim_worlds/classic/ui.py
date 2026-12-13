"""Browser adapter for the three-character world."""

from ..web import character_state, run_web
from .config import PLACES


def run_window(world, *, port=8765, open_browser=True):
    tick = 0

    def advance():
        nonlocal tick
        tick += 1
        world.poll()
        world.advance()
        pair = world.find_pair()
        if pair is not None:
            world.start_encounter(pair, tick, background=True)

    def snapshot():
        characters = [
            character_state(person, details={"Balance": f"{person.money} credits", "Destination": person.target},
                            meters={"Hunger": person.hunger} | (person.h if world.enabled else {}))
            for person in world.people
        ]
        return dict(title="Small World", mode="classic", width=600, height=370, tick=tick,
                    status=world.status(), hormones="Adaptive hormones" if world.enabled else "Hormones off",
                    characters=characters, events=list(world.messages),
                    sites=[dict(label=label, x=x, y=y) for label, (x, y) in PLACES.items()])

    run_web(advance, snapshot, interval=0.15, port=port, open_browser=open_browser)
