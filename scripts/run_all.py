"""Run the whole pipeline in order: data, extraction, analysis, figures, dashboard.

    python scripts/run_all.py

The notebook and the README have their own builders because they need nbconvert and
the report tables respectively; `make all` runs those too.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STEPS = [
    [sys.executable, "data/download_raw.py"],
    [sys.executable, "-m", "evm.extract"],
    [sys.executable, "-m", "evm.analyze"],
    [sys.executable, "-m", "evm.figures"],
    [sys.executable, "-m", "evm.dashboard"],
]


def main() -> int:
    for step in STEPS:
        print("$", " ".join(step), flush=True)
        result = subprocess.run(step, cwd=REPO, env={**__import__("os").environ, "PYTHONPATH": "src"})
        if result.returncode != 0:
            print(f"step failed: {' '.join(step)}", file=sys.stderr)
            return result.returncode
    print("pipeline complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
