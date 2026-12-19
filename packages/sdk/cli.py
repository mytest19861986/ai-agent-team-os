"""Command-line entry point: serve, demo, test, doctor, version."""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def _cmd_serve(args: argparse.Namespace) -> int:
    os.environ.setdefault("AITOS_HOST", args.host)
    os.environ.setdefault("AITOS_PORT", str(args.port))
    import uvicorn

    uvicorn.run(
        "apps.api.main:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    script = ROOT / "scripts" / "smoke_demo.py"
    print("Running the SIMULATED provider demo (no real AI provider is called).")
    return subprocess.run([sys.executable, "-u", str(script)], cwd=str(ROOT)).returncode


def _cmd_test(args: argparse.Namespace) -> int:
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    if args.path:
        cmd.extend(args.path)
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def _cmd_doctor(args: argparse.Namespace) -> int:
    import importlib.util

    checks = [
        ("Python", sys.version.split()[0], True),
        ("FastAPI", "installed" if importlib.util.find_spec("fastapi") else "missing", importlib.util.find_spec("fastapi") is not None),
        ("Playwright", "installed" if importlib.util.find_spec("playwright") else "missing", importlib.util.find_spec("playwright") is not None),
        ("SQLAlchemy", "installed" if importlib.util.find_spec("sqlalchemy") else "missing", importlib.util.find_spec("sqlalchemy") is not None),
        ("Docker", shutil.which("docker") or "not installed", bool(shutil.which("docker"))),
        ("Git", shutil.which("git") or "not installed", bool(shutil.which("git"))),
    ]
    print("AI Agent Team OS doctor")
    print("=" * 44)
    for name, value, ok in checks:
        print(f"{'OK ' if ok else 'WARN'}  {name:12s} {value}")
    try:
        import httpx

        try:
            r = httpx.get("http://localhost:11434/api/tags", timeout=2)
            print(f"INFO  Ollama       reachable ({r.status_code})")
        except Exception:
            print("INFO  Ollama       not running (optional)")
    except Exception:
        pass
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            print(f"INFO  Chromium     {p.chromium.executable_path}")
    except Exception as exc:
        print(f"WARN  Chromium     not available: {exc}")
    print("\nNext: aitos serve --host 127.0.0.1 --port 8123")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aitos", description="AI Agent Team OS")
    parser.add_argument("--version", action="version", version="aitos 0.2.0")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="run the API + dashboard")
    serve.add_argument("--host", default=os.environ.get("AITOS_HOST", "127.0.0.1"))
    serve.add_argument("--port", type=int, default=int(os.environ.get("AITOS_PORT", "8123")))
    serve.add_argument("--reload", action="store_true")
    serve.set_defaults(func=_cmd_serve)

    demo = sub.add_parser("demo", help="run the simulated end-to-end demo")
    demo.set_defaults(func=_cmd_demo)

    test = sub.add_parser("test", help="run the test suite")
    test.add_argument("path", nargs="*")
    test.set_defaults(func=_cmd_test)

    doctor = sub.add_parser("doctor", help="check the environment")
    doctor.set_defaults(func=_cmd_doctor)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
