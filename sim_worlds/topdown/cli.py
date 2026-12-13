"""Command-line entry point for the top-down world."""

import argparse
import random
import sqlite3
from pathlib import Path

from ..runtime import PROJECT_ROOT, data_file, get_api_key
from .model import World
from .proposals import OpenRouter
from .ui import run_window


def main(argv=None):
    parser = argparse.ArgumentParser(description="Simulate four characters competing for resources in a top-down town.")
    parser.add_argument("--mock", action="store_true", help="Use local proposals without the API.")
    parser.add_argument("--no-hormones", action="store_true", help="Set all six hormone values to 0.5.")
    parser.add_argument("--headless", action="store_true", help="Run without opening the browser.")
    parser.add_argument("--seed", type=int, help="Set the random seed.")
    parser.add_argument("--ticks", type=int, default=6000, help="Set the number of headless steps.")
    parser.add_argument("--log", type=Path, help="Set the contest JSONL output path.")
    parser.add_argument("--port", type=int, default=8766, help="Set the local browser port.")
    parser.add_argument("--no-browser", action="store_true", help="Start the local server without opening a tab.")
    args = parser.parse_args(argv)
    if args.ticks < 1:
        parser.error("--ticks must be at least 1.")
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535.")
    seed = args.seed if args.seed is not None else random.SystemRandom().getrandbits(64)
    try:
        key = "" if args.mock else get_api_key()
        if not args.mock and not key:
            parser.error("Set OPENROUTER_API_KEY in .env or run with --mock.")
        router = None if args.mock else OpenRouter(key, data_file("usage2d.sqlite3", legacy_dir=PROJECT_ROOT))
        log_path = args.log or data_file("log2d.jsonl", legacy_dir=Path.cwd())
        with log_path.open("a", encoding="utf-8", newline="\n") as log:
            world = World(seed, args.no_hormones, log, router, args.headless)
            if args.headless:
                world.plan()
                for _ in range(args.ticks):
                    world.step()
                print(f"Seed: {seed} | Contests: {world.completed} | Canceled: {world.failed}")
                print(world.status())
                for message in world.news:
                    print(message)
                for p in world.people:
                    print(p.name, p.inv, {k: round(v, 2) for k, v in p.h.items()})
                if router and router.halted:
                    return 1
            else:
                run_window(world, port=args.port, open_browser=not args.no_browser)
    except (OSError, sqlite3.Error) as error:
        parser.exit(1, f"Could not start the simulation: {error}\n")
    return 0
