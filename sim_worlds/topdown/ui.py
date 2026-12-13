"""Browser adapter for the top-down resource world."""

from ..web import character_state, run_web
from .config import GOAL_AMOUNT, NAMES, RES
from .proposals import valid_rating


def apply_controls(world, settings):
    kind = settings.get("kind")
    if kind == "resource":
        index = settings.get("site")
        if type(index) is not int or not 0 <= index < len(world.nodes):
            raise ValueError("Choose a resource site.")
        node = world.nodes[index]
        if node.contested:
            raise ValueError("Wait for this site's contest to finish before editing it.")
        capacity = settings.get("capacity", node.capacity)
        stock = settings.get("stock", node.stock)
        refill = settings.get("refill", node.refill)
        if any(type(value) is not int for value in (capacity, stock, refill)) or not (
            1 <= capacity <= 100 and 0 <= stock <= capacity and 0 <= refill <= 100
        ):
            raise ValueError("Capacity must be 1–100, stock must fit the capacity, and refill must be 0–100.")
        node.capacity, node.stock, node.refill = capacity, stock, refill
    elif kind == "character":
        person = next((p for p in world.people if p.name == settings.get("name")), None)
        if person is None:
            raise ValueError("Choose a character.")
        prompt = settings.get("prompt")
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 1500:
            raise ValueError("Enter a character prompt between 1 and 1,500 characters.")

        hormones = settings.get("hormones")
        changes = {}
        if hormones is not None:
            if world.hormones_off:
                raise ValueError("This run keeps all hormones fixed at 0.5.")
            if not isinstance(hormones, dict) or hormones.keys() != set(NAMES) or not all(map(valid_rating, hormones.values())):
                raise ValueError("Enter all six hormone values from 0 to 1.")
            changes = {key: value for key, value in hormones.items() if person.base[key] != value}
            if changes and person.busy:
                raise ValueError("Wait for this character's contest to finish before editing hormones.")
        person.prompt = prompt.strip()
        person.base.update(changes)
        person.h.update(changes)
    else:
        raise ValueError("Choose a character or a resource site.")


def run_window(world, *, port=8766, open_browser=True):
    def snapshot():
        characters = []
        for person in world.people:
            if person.busy:
                speech = "Considering options…"
            else:
                speech = person.say if person.say_start <= world.t < person.say_time else None
            gathered = person.inv[person.goal_res]
            characters.append(character_state(
                person, details={"Goal": person.goal, "Progress": f"{gathered}/{GOAL_AMOUNT} {RES[person.goal_res].lower()}"},
                meters={"Hunger": person.hunger, "Energy": person.energy} | person.h,
                equipment={RES[key]: amount for key, amount in person.inv.items()}, speech=speech,
            ) | {"prompt": person.prompt, "baselines": None if world.hormones_off else person.base})
        hormones = "Hormones fixed at 0.5" if world.hormones_off else "Adaptive hormones"
        return dict(title="Resource Town", mode="topdown", width=700, height=500, tick=world.t,
                    status=world.status(), hormones=hormones, characters=characters, events=list(world.news),
                    conversations=list(world.conversations),
                    sites=[dict(id=index, label=RES[node.res], kind=node.res, stock=node.stock, x=node.x, y=node.y,
                                contested=node.contested, capacity=node.capacity, refill=node.refill)
                           for index, node in enumerate(world.nodes)])

    run_web(world.step, snapshot, interval=0.04, port=port, open_browser=open_browser, on_start=world.plan,
            speed=0.5, controls=lambda settings: apply_controls(world, settings))
