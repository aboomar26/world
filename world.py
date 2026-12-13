"""Launch the classic simulation from the project root."""

from sim_worlds.classic.cli import main, run_comparison, run_headless
from sim_worlds.classic.model import Person, World, make_people
from sim_worlds.classic.proposals import OpenRouter, parse_options
from sim_worlds.classic.ui import run_window

__all__ = ["main", "World", "Person", "make_people", "OpenRouter", "parse_options",
           "run_headless", "run_comparison", "run_window"]


if __name__ == "__main__":
    raise SystemExit(main())
