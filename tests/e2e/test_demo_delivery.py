"""E2E: the full autonomous loop with real files, real pytest, real fix and delivery.

The model layer is the labeled SIMULATED provider; this test does NOT claim a
live ChatGPT/Claude connection. It proves the platform mechanics end to end.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def test_scripted_demo_delivers_real_project() -> None:
    proc = subprocess.run(
        [sys.executable, "-u", "scripts/smoke_demo.py"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=240,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out[-4000:]
    assert "final status: delivered" in out
    assert "delivery report exists: True" in out
    assert "README exists: True" in out
    assert "app main status 201: True" in out
    assert "simulated:" in out
    assert "tests history:" in out
