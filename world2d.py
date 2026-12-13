"""Launch the top-down simulation from the project root."""

from sim_worlds.topdown.cli import main
from sim_worlds.topdown.config import CHARACTERS
from sim_worlds.topdown.model import Node, Person, World
from sim_worlds.topdown.proposals import OpenRouter
from sim_worlds.topdown.ui import run_window

__all__ = ["main", "CHARACTERS", "World", "Person", "Node", "OpenRouter", "run_window"]


if __name__ == "__main__":
    raise SystemExit(main())
