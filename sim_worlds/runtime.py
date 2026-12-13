"""Locations for generated experiment logs and local counters."""

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def get_api_key():
    name = "OPENROUTER_API_KEY"
    key = os.environ.get(name, "").strip()
    if key:
        return key

    try:
        with (PROJECT_ROOT / ".env").open(encoding="utf-8-sig") as config:
            for line in config:
                setting, separator, value = line.partition("=")
                if separator and setting.strip() == name:
                    value = value.strip()
                    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                        value = value[1:-1]
                    return value.strip()
    except FileNotFoundError:
        pass
    return ""


def data_file(filename, *, legacy_dir):
    previous = legacy_dir / filename
    if previous.is_file():
        return previous
    DATA_DIR.mkdir(exist_ok=True)
    return DATA_DIR / filename
