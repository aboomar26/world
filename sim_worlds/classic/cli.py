"""Command-line entry point and paired experiment for the classic world."""

import argparse
import random
from pathlib import Path
from uuid import uuid4

from ..runtime import data_file, get_api_key
from .config import KINDS
from .model import World
from .proposals import OpenRouter
from .ui import run_window


def run_headless(world, ticks):
    for now in range(1, ticks + 1):
        world.advance()
        pair = world.find_pair()
        if pair is not None:
            world.start_encounter(pair, now)
        if world.router and not world.router.can_meet():
            break
    decisions = sum(world.counts.values())
    print(f"Seed: {world.seed} | Decisions: {decisions} | Canceled encounters: {world.failures}")
    print(world.status())
    for message in world.messages:
        print(message)
    for person in world.people:
        print(f"{person.name}: {person.money} credits")
    return int(bool(world.router and (world.router.halted or (world.failures and not decisions))))


def run_comparison(seed, log, ticks):
    comparison_id = uuid4().hex
    active = World(seed, True, log, comparison_id=comparison_id)
    control = World(seed, False, log, comparison_id=comparison_id)
    changed = 0
    for now in range(1, ticks + 1):
        active.advance()
        control.advance()
        # Replay the same encounters with separate memories and trust.
        pair = active.find_pair()
        if pair is not None:
            with_hormones = active.start_encounter(pair, now)
            without_hormones = control.start_encounter(pair, now)
            changed += sum(left != right for left, right in zip(with_hormones, without_hormones))

    print(f"Seed: {seed} | Shared encounters: {active.encounters}")
    print(f"Changed decisions: {changed}/{sum(active.counts.values())}")
    for label, world in (("Hormones on", active), ("Hormones off", control)):
        counts = ", ".join(f"{kind}={world.counts[kind]}" for kind in KINDS)
        print(f"{label}: {counts}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Simulate a small world with three characters and memory.")
    parser.add_argument("--mock", action="store_true", help="Use local proposals without the API.")
    parser.add_argument("--headless", action="store_true", help="Run without opening the browser.")
    parser.add_argument("--no-hormones", action="store_true", help="Disable hormone effects.")
    parser.add_argument("--compare", action="store_true", help="Replay the same mock encounters with hormone effects on and off.")
    parser.add_argument("--seed", type=int, help="Set the random seed.")
    parser.add_argument("--ticks", type=int, default=1500, help="Set the number of headless steps.")
    parser.add_argument("--log", type=Path, help="Set the JSONL output path.")
    parser.add_argument("--port", type=int, default=8765, help="Set the local browser port.")
    parser.add_argument("--no-browser", action="store_true", help="Start the local server without opening a tab.")
    args = parser.parse_args(argv)
    if args.ticks < 1:
        parser.error("--ticks must be at least 1.")
    if args.compare and (not args.mock or args.no_hormones):
        parser.error("--compare needs --mock and already runs both hormone settings.")

    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535.")
    seed = args.seed if args.seed is not None else random.SystemRandom().getrandbits(64)

    try:
        api_key = "" if args.mock else get_api_key()
        if not args.mock and not api_key:
            parser.error("Set OPENROUTER_API_KEY in .env or run with --mock.")
        router = None if args.mock else OpenRouter(api_key)
        log_path = args.log or data_file("log.jsonl", legacy_dir=Path.cwd())
        with log_path.open("a", encoding="utf-8", newline="\n") as log:
            if args.compare:
                run_comparison(seed, log, args.ticks)
            else:
                world = World(seed, not args.no_hormones, log, router)
                if args.headless:
                    return run_headless(world, args.ticks)
                run_window(world, port=args.port, open_browser=not args.no_browser)
    except OSError as error:
        parser.exit(1, f"Could not start the simulation: {error}\n")
    return 0
