#!/usr/bin/env python3
"""Compatibility entrypoint; the self-contained implementation lives in the skill."""

import runpy
from pathlib import Path


if __name__ == "__main__":
    runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "aov-ipa-menu-analysis/scripts/rebuild_primary_startup.py"),
        run_name="__main__",
    )
