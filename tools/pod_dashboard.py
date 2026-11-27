#!/usr/bin/env python3
"""Compatibility command for the installed Research Pods runtime."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from research_pods.cli.dashboard import main
from research_pods.pod.registry import Store as Store
from research_pods.pod.runner import run_process as run_process

if __name__ == "__main__":
    raise SystemExit(main())
