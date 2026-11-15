#!/usr/bin/env python3
"""
=============================================================================
SCRIPT NAME: scripts/loop/bbg_budget.py
=============================================================================

INPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/config/bloomberg_budget.yaml
    Per-family on/off switches for the nightly loop's Bloomberg collectors.

OUTPUT FILES: none (pure reader; no Bloomberg, no DuckDB, no file writes).

VERSION: 1.0
LAST UPDATED: 2026-11-14
AUTHOR: Arjun Divecha (built by agent session, Bloomberg name-budget cuts)

DESCRIPTION:
One place that answers "is this Bloomberg family switched on?" for the loop
collectors and for the brief/price-state builders that must not present a
paused family's frozen values as current. Bloomberg bills by distinct
security per month, so research-only families are paused in
config/bloomberg_budget.yaml (2026-11-14); see that file for how to
re-enable one.

FAIL-IS-FAIL: a missing or malformed config, or an unknown family key, raises
— it never silently defaults to "on" (which would spend names) or "off"
(which would silently drop a live input).

DEPENDENCIES:
- pyyaml (present in both the project venv and the OpusBloomberg env)

USAGE:
  from scripts.loop.bbg_budget import family_enabled, skip_message
  if not family_enabled("eco_surprise"):
      print(skip_message("eco_surprise")); sys.exit(0)

  python scripts/loop/bbg_budget.py      # print every family's state
=============================================================================
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml

BASE_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_PATH = BASE_DIR / "config" / "bloomberg_budget.yaml"


class BloombergBudgetConfigError(RuntimeError):
    """bloomberg_budget.yaml is missing, malformed, or lacks a family."""


def load_config(path: Path | None = None) -> dict[str, Any]:
    path = Path(path) if path is not None else CONFIG_PATH  # resolved at call time (tests patch it)
    if not path.exists():
        raise BloombergBudgetConfigError(f"missing {path}")
    data = yaml.safe_load(Path(path).read_text())
    if not isinstance(data, dict) or not isinstance(data.get("families"), dict):
        raise BloombergBudgetConfigError(f"{path}: no 'families' mapping")
    for name, spec in data["families"].items():
        if not isinstance(spec, dict) or not isinstance(spec.get("enabled"), bool):
            raise BloombergBudgetConfigError(
                f"{path}: family {name!r} needs a boolean 'enabled'")
    return data


def family_enabled(family: str, path: Path | None = None) -> bool:
    families = load_config(path)["families"]
    if family not in families:
        raise BloombergBudgetConfigError(
            f"{path or CONFIG_PATH}: unknown Bloomberg family {family!r} (known: {sorted(families)})")
    return families[family]["enabled"]


def paused_families(path: Path | None = None) -> set[str]:
    return {n for n, s in load_config(path)["families"].items() if not s["enabled"]}


def skip_message(family: str, path: Path | None = None) -> str:
    spec = load_config(path)["families"].get(family, {})
    names = spec.get("names")
    cost = f" (~{names} names/month)" if names is not None else ""
    return (f"skipped: disabled in bloomberg_budget.yaml — family '{family}'{cost}; "
            f"no Bloomberg request sent. Re-enable in {path or CONFIG_PATH}")


def main() -> int:
    cfg = load_config()
    for name, spec in cfg["families"].items():
        state = "ON " if spec["enabled"] else "OFF"
        print(f"{state} {name:22s} names={spec.get('names')!s:>4}  {spec.get('collector', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
