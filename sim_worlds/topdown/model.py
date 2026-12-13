"""State, movement, and resource contests for the top-down world."""

import json
import math
import queue
import random
import threading
from collections import deque
from uuid import uuid4

from ..openrouter import ProposalError
from .config import CHARACTERS, GOAL_AMOUNT, KINDS, MOCK_OPTIONS, NAMES, RES
from .proposals import DAILY_LIMIT, ask_options, option_request, valid_rating


def clamp(x, low=0.0, high=1.0):
    return max(low, min(high, x))


class Node:
    def __init__(self, res, x, y):
        self.res, self.x, self.y, self.stock = res, x, y, 10
        self.contested = False
        self.capacity, self.refill = 10, 1


class Person:
    def __init__(self, name, color, goal, res, values, rng, hormones_off):
        self.name, self.color, self.goal, self.goal_res = name, color, goal, res
        self.prompt = f"You are {name}. Your goal: {goal}"
        self.rng, self.hormones_off = rng, hormones_off
        self.base = dict.fromkeys(NAMES, 0.5) if hormones_off else dict(zip(NAMES, values))
        self.h = dict(self.base)
        self.x, self.y = rng.uniform(80, 620), rng.uniform(80, 440)
        self.inv = {r: 0 for r in RES}
        self.pref = {r: (1.0 if r == res else 0.25) for r in RES}
        self.hunger, self.energy = 0.2, 1.0
        self.memories, self.trust = [], {}
        self.target, self.busy, self.cooldown, self.work = None, False, 0, 0
        self.say, self.say_time = "", 0
        self.say_start = 0

    def bump(self, **changes):
        if not self.hormones_off:
            for k, v in changes.items():
                self.h[k] = clamp(self.h[k] + v)

    def progress(self):
        return min(1.0, self.inv[self.goal_res] / GOAL_AMOUNT)

    def pick_target(self, nodes):
        sight = 120 + 500 * self.h["noradrenaline"]          # Visibility radius
        seen = [n for n in nodes if n.stock and math.dist((n.x, n.y), (self.x, self.y)) < sight]

        def value(n):
            want = self.pref[n.res] + (2 * self.hunger if n.res == "food" else 0)
            far = math.dist((n.x, n.y), (self.x, self.y)) / 600
            return want - (1.1 - self.h["dopamine"]) * far + self.rng.uniform(0, 0.3)

        self.target = max(seen, key=value) if seen else Node("", self.rng.uniform(40, 660), self.rng.uniform(40, 480))

    def move(self, nodes):
        if self.busy:
            return
        for k in NAMES:                                      # Return toward baseline
            self.h[k] += (self.base[k] - self.h[k]) * 0.002
        self.hunger = clamp(self.hunger + 0.0004)
        self.energy = clamp(self.energy + 0.0008)
        self.cooldown = max(0, self.cooldown - 1)
        if self.hunger > 0.6:
            if self.inv["food"]:
                self.inv["food"] -= 1
                self.hunger = 0.1
            else:
                self.bump(cortisol=0.001, serotonin=-0.0005)
        impatient = self.rng.random() < 0.006 * (1 - self.h["serotonin"])
        if self.target is None or impatient or (self.target.res and not self.target.stock):
            previous = self.target
            self.pick_target(nodes)
            if self.target is not previous:
                self.work = 0
        d = math.dist((self.x, self.y), (self.target.x, self.target.y))
        if d > 26:
            speed = (0.8 + 1.8 * self.h["adrenaline"]) * (0.5 + 0.5 * self.energy)
            self.x += speed * (self.target.x - self.x) / d
            self.y += speed * (self.target.y - self.y) / d
        elif not self.target.res:
            self.target = None
        elif not self.target.contested:
            self.work += 1
            if self.work >= 50:
                self.work = 0
                self.target.stock -= 1
                self.inv[self.target.res] += 1

    def recall(self, other):
        def score(m):
            recency = math.exp(-(len(self.memories) - 1 - m["i"]) / 12)
            return (m["other"] == other) + recency + 2 * self.h["cortisol"] * max(0, -m["value"])
        return [m["text"] for m in sorted(self.memories, key=score, reverse=True)[:3]]


def choose(me, other, options):
    """Choose locally based on the character state."""
    h, trust = me.h, me.trust.get(other, 0.0)

    def score(o):
        s = (0.5 + h["dopamine"]) * o["gain"] - (0.3 + 1.4 * h["cortisol"]) * o["risk"] + 0.8 * o["goal"]
        if o["kind"] in ("share", "negotiate"):
            s += 0.8 * h["oxytocin"] + 0.6 * trust
        if o["kind"] == "grab":
            s += 0.8 * h["adrenaline"] - 0.8 * h["serotonin"] - 0.4 * trust
        return s

    temp = 0.08 + 0.35 * h["noradrenaline"]
    scores = [score(o) for o in options]
    top = max(scores)
    weights = [math.exp((s - top) / temp) for s in scores]
    return me.rng.choices(options, weights=weights)[0]


class World:
    def __init__(self, seed, hormones_off, log, router=None, headless=False):
        self.seed, self.hormones_off, self.log = seed, hormones_off, log
        self.router, self.headless = router, headless
        self.rng, self.run_id = random.Random(seed), uuid4().hex
        self.people = [Person(*c, self.rng, hormones_off) for c in CHARACTERS]
        self.nodes = [Node("gold", 110, 100), Node("gold", 590, 420), Node("food", 580, 100),
                      Node("food", 120, 410), Node("wood", 350, 70), Node("wood", 350, 450)]
        self.t, self.news, self.results = 0, deque(maxlen=6), queue.Queue()
        self.planning, self.pending_contests, self.completed, self.failed = 0, 0, 0, 0
        self.conversations = deque(maxlen=6)

    def run_async(self, tag, fn, *args):
        def job():
            try:
                self.results.put((tag, fn(*args), None))
            except ProposalError as error:
                self.results.put((tag, None, str(error)))
        if self.headless:
            job()
        else:
            threading.Thread(target=job, daemon=True).start()

    def plan(self):
        """Ask the model for resource priorities once per character."""
        if self.router is None:
            return
        self.planning = len(self.people)
        for p in self.people:
            user = ('Rate each resource for your goal from 0 to 1. Return JSON only: '
                    '{"gold":0.5,"food":0.5,"wood":0.5}')
            self.run_async(("plan", p), self.router.request_json, p.prompt, user, 0.3)

    def start_contest(self, a, b, node):
        c = {"a": a, "b": b, "node": node, "requests": {}, "start": self.t}
        node.contested = True
        for me, other in ((a, b), (b, a)):
            me.busy, me.work = True, 0
            c["requests"][me.name] = option_request(me, other.name, node.res)
        if self.router is None:
            c["options"] = {name: self.rng.sample(MOCK_OPTIONS, count)
                            for name, (_, count, _) in c["requests"].items()}
            self.finish_contest(c)
            return

        def fetch_options():
            return {name: ask_options(self.router, request, count)
                    for name, (request, count, _) in c["requests"].items()}

        self.pending_contests += 1
        self.run_async(("contest", c), fetch_options)

    def finish_contest(self, c):
        a, b, node = c["a"], c["b"], c["node"]
        pa = choose(a, b.name, c["options"][a.name])
        pb = choose(b, a.name, c["options"][b.name])
        before = {p.name: {k: round(v, 4) for k, v in p.h.items()} for p in (a, b)}
        amount, ka, kb = min(6, node.stock), pa["kind"], pb["kind"]
        got = {a.name: 0, b.name: 0}
        if ka == "leave" or kb == "leave":
            if ka != kb:
                got[(b if ka == "leave" else a).name] = amount
        elif ka == "grab" and kb == "grab":                  # Both try to grab the resource.
            win, lose = self.rng.choices([(a, b), (b, a)], [p.h["adrenaline"] + p.energy for p in (a, b)])[0]
            got[win.name] = amount
            for p in (a, b):
                p.energy = clamp(p.energy - 0.4)
                p.bump(adrenaline=0.25, cortisol=0.15)
            lose.bump(cortisol=0.15, dopamine=-0.15)
        elif "grab" in (ka, kb):
            thief, victim, pick = (a, b, pa) if ka == "grab" else (b, a, pb)
            if self.rng.random() > 0.7 * pick["risk"]:
                got[thief.name] = amount
                victim.bump(cortisol=0.25, serotonin=-0.15, oxytocin=-0.15)
            else:
                got[victim.name] = amount
                thief.bump(cortisol=0.2, dopamine=-0.15)
        else:                                                # Split the resource.
            got[a.name], got[b.name] = (amount + 1) // 2, amount // 2
            for p in (a, b):
                p.bump(oxytocin=0.15, serotonin=0.1, cortisol=-0.1)
        node.stock -= sum(got.values())
        node.contested = False
        for turn, (me, other, mine, theirs) in enumerate(((a, b, pa, pb), (b, a, pb, pa))):
            n = got[me.name]
            me.inv[node.res] += n
            if n:
                me.bump(dopamine=0.03 * n)
            change = -0.4 if theirs["kind"] == "grab" else 0.25 if theirs["kind"] in ("share", "negotiate") else 0
            me.trust[other.name] = clamp(me.trust.get(other.name, 0) + change, -1, 1)
            value = -0.8 if theirs["kind"] == "grab" else n / 6
            me.memories.append({"other": other.name, "value": value, "i": len(me.memories),
                                "text": f"{other.name} chose to {KINDS[theirs['kind']]}; I received {n} {RES[node.res]}."})
            me.say, me.say_time, me.busy, me.cooldown, me.target = mine["say"], self.t + 120, False, 500, None
            me.say_start = self.t + turn * 32
        self.news.append(f"{RES[node.res]} contest: {a.name} chose {KINDS[ka]}, {b.name} chose {KINDS[kb]}.")
        self.completed += 1
        dialogue = [{"speaker": person.name, "line": action["say"], "start": person.say_start}
                    for person, action in ((a, pa), (b, pb))]
        self.conversations.append({"id": self.completed, "resource": RES[node.res], "lines": dialogue})
        row = {"run_id": self.run_id, "seed": self.seed, "contest": self.completed,
               "t": self.t, "started_at": c["start"], "resource": node.res, "node": [node.x, node.y],
               "people": [a.name, b.name], "before": before, "options": c["options"],
               "memories": {name: memories for name, (_, _, memories) in c["requests"].items()},
               "temperature": {name: request[2] for name, (request, _, _) in c["requests"].items()}
               if self.router else None,
               "choices": [ka, kb], "got": got, "dialogue": dialogue,
               "hormones_off": self.hormones_off, "mock": self.router is None}
        self.log.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.log.flush()

    def handle_results(self):
        while not self.results.empty():
            tag, value, error = self.results.get()
            kind, subject = tag
            if kind == "plan":
                self.planning -= 1
                if isinstance(value, dict) and all(valid_rating(value.get(r)) for r in RES):
                    subject.pref = {r: value[r] for r in RES}
                    subject.pref[subject.goal_res] = max(subject.pref[subject.goal_res], 0.9)
                else:
                    self.news.append(f"{subject.name}'s plan: {error or 'Invalid response.'} Using default priorities.")
            else:
                self.pending_contests -= 1
                c = subject
                if error:
                    self.failed += 1
                    self.news.append(f"Contest canceled: {error}")
                    c["node"].contested = False
                    for p in (c["a"], c["b"]):
                        p.busy, p.cooldown, p.target = False, 900, None
                else:
                    c["options"] = value
                    self.finish_contest(c)

    def step(self):
        self.handle_results()
        if self.planning:
            return
        self.t += 1
        for n in self.nodes:
            if self.t % 120 == 0 and not n.contested:
                n.stock = min(n.capacity, n.stock + n.refill)
        for p in self.people:
            if self.headless or self.t >= p.say_time:
                p.move(self.nodes)
        for node in self.nodes:
            if self.router and (self.router.halted or self.pending_contests or
                                self.router.calls_today() + 2 > DAILY_LIMIT):
                break
            if node.contested or node.stock < 2:
                continue
            near = [p for p in self.people
                    if not p.busy and not p.cooldown and math.dist((p.x, p.y), (node.x, node.y)) < 45]
            if len(near) >= 2:
                self.start_contest(near[0], near[1], node)
        if self.headless:
            self.handle_results()

    def status(self):
        if self.router is None:
            return "Mock mode"
        if self.router.halted:
            return self.router.halted
        status = f"OpenRouter requests today {self.router.calls_today()}/{DAILY_LIMIT}"
        if self.planning:
            return f"{status} | Planning resource priorities"
        if self.router.calls_today() + 2 > DAILY_LIMIT and not self.pending_contests:
            return f"{status} | No requests left for a full contest"
        return status
