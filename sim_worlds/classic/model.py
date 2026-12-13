"""State, characters, and the encounter loop for the classic world."""

import json
import math
import random
from collections import Counter, deque
from concurrent.futures import Future
from itertools import combinations
from threading import Thread
from uuid import uuid4

from ..openrouter import ProposalError
from .config import MOCK_OPTIONS, PLACES
from .proposals import MAX_CALLS


def clamp(value):
    return max(0.0, min(1.0, value))


def chemistry(cortisol, dopamine, noradrenaline):
    return dict(cortisol=cortisol, dopamine=dopamine, noradrenaline=noradrenaline)


class Person:
    def __init__(self, name, color, base, sensitivity, recovery, caution, greed, rng, enabled):
        self.name, self.color = name, color
        self.base, self.h = base, base.copy()
        self.sensitivity, self.recovery = sensitivity, recovery
        self.caution, self.greed = caution, greed
        self.hormones_enabled = enabled
        self.x, self.y = rng.choice(tuple(PLACES.values()))
        self.target = rng.choice(tuple(PLACES))
        self.hunger, self.money = 0.2, 100
        self.memories, self.trust = [], {}
        self.busy, self.cooldown = False, 0

    def tick(self, rng):
        if self.busy:
            return
        if self.hormones_enabled:
            for name, baseline in self.base.items():
                self.h[name] += (baseline - self.h[name]) * self.recovery
        self.hunger = clamp(self.hunger + 0.004)
        if self.hunger > 0.7:
            if self.hormones_enabled:
                self.h["cortisol"] = clamp(self.h["cortisol"] + 0.004)
            self.target = "Food"
        self.cooldown = max(0, self.cooldown - 1)
        tx, ty = PLACES[self.target]
        distance = math.hypot(tx - self.x, ty - self.y)
        if distance < 8:
            if self.target == "Food" and self.money >= 10 and self.hunger > 0.3:
                self.money -= 10
                self.hunger = 0.0
            self.target = rng.choice(tuple(PLACES))
        else:
            self.x += 6 * (tx - self.x) / distance
            self.y += 6 * (ty - self.y) / distance

    def recall(self, other, now):
        cortisol = self.h["cortisol"] if self.hormones_enabled else 0.0

        def score(memory):
            relevance = 1.0 if memory["other"] == other else 0.2
            recency = math.exp(-(now - memory["t"]) / 300)
            return relevance + recency + 2 * cortisol * max(0, -memory["value"])

        return [item["text"] for item in sorted(self.memories, key=score, reverse=True)[:3]]

    def option_count(self):
        cortisol = self.h["cortisol"] if self.hormones_enabled else 0.0
        if cortisol >= 0.7:
            return 2
        if cortisol >= 0.4:
            return 3
        return 4

    def choose(self, other, options, rng):
        trust = self.trust.get(other, 0.0)
        gain_weight, risk_weight, temperature = self.greed, self.caution, 0.1
        if self.hormones_enabled:
            gain_weight *= 0.5 + self.h["dopamine"]
            risk_weight *= 0.5 + self.h["cortisol"]
            temperature += 0.4 * self.h["noradrenaline"]

        scores = []
        for option in options:
            social = 0.0
            if option["kind"] in ("cooperate", "trade"):
                social = trust
            elif option["kind"] == "compete":
                social = -trust
            scores.append(gain_weight * option["gain"] - risk_weight * option["risk"] + 0.5 * social)
        top = max(scores)
        weights = [math.exp((score - top) / temperature) for score in scores]
        return rng.choices(options, weights=weights)[0]

    def apply_outcome(self, other, option, now, rng):
        kind = option["kind"]
        success = rng.random() > option["risk"] * 0.7
        value = option["gain"] if success else -option["risk"]
        if kind == "avoid":
            value = 0.0
            result = "avoided"
        else:
            result = "succeeded" if success else "failed"
            trust = self.trust.get(other, 0.0) + 0.3 * value
            self.trust[other] = max(-1.0, min(1.0, trust))
        self.money = max(0, self.money + round(20 * value))
        if self.hormones_enabled:
            self.update_hormones(value)
        self.memories.append({"other": other, "value": value, "t": now,
                              "text": f"With {other}: I chose {kind} and {result}."})
        return result, value

    def update_hormones(self, value):
        sensitivity = self.sensitivity
        if value < 0:
            self.h["cortisol"] = clamp(self.h["cortisol"] - value * sensitivity["cortisol"])
            self.h["noradrenaline"] = clamp(self.h["noradrenaline"] - value * sensitivity["noradrenaline"])
            self.h["dopamine"] = clamp(self.h["dopamine"] + value * sensitivity["dopamine"] * 0.5)
        else:
            self.h["dopamine"] = clamp(self.h["dopamine"] + value * sensitivity["dopamine"])
            self.h["cortisol"] = clamp(self.h["cortisol"] - value * 0.2)


def make_people(rng, enabled):
    return [
        # Karim is cautious, Salma is calm, and Mazen is adventurous.
        Person("Karim", "#e4572e", chemistry(.45, .4, .4), chemistry(.6, .3, .4), .01, 1.3, .8, rng, enabled),
        Person("Salma", "#17a398", chemistry(.2, .5, .3), chemistry(.2, .3, .2), .05, .9, 1.0, rng, enabled),
        Person("Mazen", "#7b5ea7", chemistry(.2, .7, .5), chemistry(.3, .5, .3), .03, .5, 1.4, rng, enabled),
    ]


class World:
    def __init__(self, seed, enabled, log, router=None, comparison_id=None):
        streams = random.Random(seed)
        self.movement_rng = random.Random(streams.getrandbits(64))
        self.decision_rng = random.Random(streams.getrandbits(64))
        self.people = make_people(self.movement_rng, enabled)
        self.seed, self.enabled, self.log, self.router = seed, enabled, log, router
        self.run_id, self.comparison_id = uuid4().hex, comparison_id
        self.messages = deque(maxlen=6)
        self.counts = Counter()
        self.encounters, self.failures = 0, 0
        self.pending = None

    def advance(self):
        for person in self.people:
            person.tick(self.movement_rng)

    def find_pair(self):
        if self.pending is not None or (self.router and not self.router.can_meet()):
            return None
        for i, j in combinations(range(len(self.people)), 2):
            first, second = self.people[i], self.people[j]
            if not (first.cooldown or second.cooldown) and math.hypot(first.x - second.x, first.y - second.y) < 35:
                return i, j
        return None

    def start_encounter(self, pair, now, background=False):
        first, second = (self.people[index] for index in pair)
        participants = ((first, second.name), (second, first.name))
        requests = [(me.name, other, me.recall(other, now), me.option_count()) for me, other in participants]
        self.encounters += 1
        first.busy = second.busy = True
        if self.router is None:
            options = []
            for _, _, _, count in requests:
                pool = MOCK_OPTIONS.copy()
                self.decision_rng.shuffle(pool)
                options.append(pool[:count])
            return self.finish_encounter(participants, requests, now, options)

        if background:
            future = Future()

            def fetch():
                try:
                    future.set_result([self.router.propose(*request) for request in requests])
                except Exception as error:
                    future.set_exception(error)

            self.pending = future, participants, requests, now
            Thread(target=fetch, daemon=True).start()
            return None

        try:
            options = [self.router.propose(*request) for request in requests]
        except ProposalError as error:
            return self.fail_encounter(participants, error)
        return self.finish_encounter(participants, requests, now, options)

    def poll(self):
        if self.pending is None or not self.pending[0].done():
            return
        future, participants, requests, now = self.pending
        self.pending = None
        try:
            options = future.result()
        except ProposalError as error:
            self.fail_encounter(participants, error)
            return
        self.finish_encounter(participants, requests, now, options)

    def fail_encounter(self, participants, error):
        self.failures += 1
        self.messages.append(f"Encounter canceled for {participants[0][0].name} and {participants[1][0].name}: {error}")
        for me, _ in participants:
            me.busy, me.cooldown = False, 60

    def finish_encounter(self, participants, requests, now, proposals):
        records = []
        for (me, other), (_, _, memories, count), options in zip(participants, requests, proposals):
            before = {name: round(value, 4) for name, value in me.h.items()} if self.enabled else None
            pick = me.choose(other, options, self.decision_rng)
            result, value = me.apply_outcome(other, pick, now, self.decision_rng)
            self.counts[pick["kind"]] += 1
            self.messages.append(f"{me.name} → {other}: {pick['say']} ({pick['kind']}, {result})")
            me.busy, me.cooldown = False, 60
            records.append(dict(
                run_id=self.run_id, comparison_id=self.comparison_id, seed=self.seed,
                encounter=self.encounters, t=now, who=me.name, other=other,
                source="llm" if self.router else "mock", hormones_enabled=self.enabled,
                hormones=before, memories=memories, requested_options=count, options=options,
                choice=pick["kind"], result=result, value=value, money=me.money,
            ))
        self.log.write("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records))
        self.log.flush()
        return tuple(record["choice"] for record in records)

    def status(self):
        if self.router is None:
            return "Mock mode"
        status = f"OpenRouter requests this run: {self.router.calls}/{MAX_CALLS}"
        if self.router.halted:
            return f"{status} | {self.router.halted}"
        if not self.router.can_meet() and self.pending is None:
            return f"{status} | No requests left for a full encounter"
        return status
