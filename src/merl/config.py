"""Paths and settings shared by every command."""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("MERL_ROOT", Path(__file__).resolve().parents[2]))
DATA = Path(os.environ.get("MERL_DATA", ROOT / "data"))
REFERENCE = ROOT / "data" / "reference"
# Everything a run creates, never committed. Each run name has its own folder, warehouse and Central
# project, so a fresh run never touches an old one.
RUN = DATA / "run" / os.environ.get("MERL_RUN", "demo")
TRUTH = RUN / "truth"       # what the generator seeded; the pipeline never reads it
DB_PATH = Path(os.environ.get("MERL_DB", RUN / "merl.duckdb"))
EXPORTS = ROOT / "exports"  # small aggregated files that Power BI and the report read
FORM_ID = "facility_readiness"


@cache
def programme() -> dict:
    return yaml.safe_load((ROOT / "config" / "programme.yaml").read_text())


@cache
def items() -> dict:
    """Readiness items by domain, the single source for the form, the generator and dbt."""
    return yaml.safe_load((ROOT / "config" / "readiness_items.yaml").read_text())


def districts() -> list[dict]:
    return programme()["districts"]


def load_env() -> None:
    """Read .env into the environment without overwriting what is already set."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())
