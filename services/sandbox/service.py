"""Secure-ish local and Docker sandbox execution.

What this service guarantees:
- runs inside the project workspace with a scrubbed environment (no AITOS/secret vars)
- CPU / address-space / file-size / process limits, hard timeout, output cap
- blocks clearly destructive or secret-reading commands
- never mounts the AITOS data dir, Docker socket or the user's home

What it does NOT guarantee in local mode:
- network isolation (needs namespaces; unavailable in this environment)
- a separate OS user or a filesystem boundary stronger than the current user
For those guarantees use AITOS_SANDBOX_MODE=docker or a VM/OpenSandbox.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from core.security import redact_secrets, scrub_env
from packages.shared.utils import utcnow

log = logging.getLogger(__name__)

# Patterns that are never legitimate for an agent-generated command.
BLOCKED_PATTERNS = [
    r"(?i)\brm\s+-rf\s+/(\s|$)",
    r"(?i)\brm\s+-rf\s+~",
    r"(?i)\bmkfs(\.|\s)",
    r"(?i)\bdd\s+if=",
    r"(?i)\bsudo\b",
    r"(?i)\bsu\s+-?\s",
    r"(?i)\bchmod\s+(-R\s+)?777\s+/",
    r"(?i)\b(curl|wget)\b.{0,200}\|\s*(ba)?sh",
    r"(?i)\bshutdown\b|\breboot\b|\bpoweroff\b",
    r"(?i)\bkill\s+-9\s+-1\b",
    r"(?i)\bcontainerd|\bdocker\.sock",
    r"(?i)/etc/(shadow|passwd|sudoers)",
    r"(?i)\.ssh/",
    r"(?i)\.aws/credentials",
    r"(?i)(master\.key|aitos\.db|/profiles/|/sessions/|\.env\b)",
    r"(?i)\bsetenforce\s+0\b",
    r"(?i)\bnsenter\b|\bunshare\b",
]
BLOCKED_RE = re.compile(
    "|".join(p.replace("(?i)", "") for p in BLOCKED_PATTERNS),
    re.IGNORECASE | re.DOTALL,
)


@dataclass
class SandboxResult:
    command: str
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    blocked: bool = False
    blocked_reason: str = ""
    duration_ms: int = 0
    mode: str = "local"
    network_isolated: bool = False
    raw: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out and not self.blocked

    def summary(self) -> dict:
        return {
            "command": self.command,
            "exit_code": self.exit_code,
            "timed_out": self.timed_out,
            "blocked": self.blocked,
            "blocked_reason": self.blocked_reason,
            "duration_ms": self.duration_ms,
            "mode": self.mode,
            "network_isolated": self.network_isolated,
            "stdout_tail": self.stdout[-2000:],
            "stderr_tail": self.stderr[-2000:],
        }


def summarize_tests(stdout: str) -> dict:
    def find(pattern: str) -> int:
        m = re.search(pattern, stdout or "")
        return int(m.group(1)) if m else 0

    passed = find(r"(\d+) passed")
    failed = find(r"(\d+) failed")
    errors = find(r"(\d+) errors?")
    skipped = find(r"(\d+) skipped")
    warnings = find(r"(\d+) warnings?")
    # pytest -q twice (e.g. repo addopts -q + command -q) can suppress the
    # summary line; fall back to counting progress dots before [100%].
    if not passed and not failed and not errors and "[100%]" in (stdout or ""):
        progress = (stdout or "").split("[100%]", 1)[0]
        passed = len(re.findall(r"\.", progress))
    return {
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "warnings": warnings,
        "passed_total": passed,
        "failed_total": failed + errors,
    }


class SandboxService:
    def __init__(self, settings, bus=None) -> None:
        self.settings = settings
        self.bus = bus
        self._unshare_checked = False
        self._unshare_ok = False

    # ------------------------------------------------------------- validation
    def _workspace(self, workspace: Path | str) -> Path:
        ws = Path(workspace).resolve()
        root = self.settings.workspaces_dir.resolve()
        if root != ws and root not in ws.parents:
            raise ValueError("workspace must live under the AITOS workspaces directory")
        if not ws.exists():
            ws.mkdir(parents=True, exist_ok=True)
        return ws

    def _check_command(self, command: str) -> str | None:
        if not command or not command.strip():
            return "empty command"
        m = BLOCKED_RE.search(command)
        if m:
            return f"blocked command pattern: {m.group(0)[:80]}"
        return None

    def _network_isolation(self) -> bool:
        if self.settings.sandbox_network == "allowlist":
            return False
        if not self._unshare_checked:
            self._unshare_checked = True
            unshare = shutil.which("unshare")
            if unshare:
                try:
                    r = subprocess.run([unshare, "-n", "true"], capture_output=True, timeout=3)
                    self._unshare_ok = r.returncode == 0
                except Exception:
                    self._unshare_ok = False
        return self._unshare_ok

    # ------------------------------------------------------------------ run
    async def run(
        self,
        workspace: Path | str,
        command: str,
        *,
        timeout_s: int | None = None,
        env_extra: dict[str, str] | None = None,
        cwd: str = ".",
        network: str | None = None,
        max_output_bytes: int | None = None,
    ) -> SandboxResult:
        started = time.monotonic()
        ws = self._workspace(workspace)
        command = (command or "").strip()
        blocked = self._check_command(command)
        max_out = max_output_bytes or self.settings.sandbox_max_output_bytes
        if blocked:
            result = SandboxResult(
                command=redact_secrets(command),
                exit_code=126,
                stdout="",
                stderr="blocked by policy",
                blocked=True,
                blocked_reason=blocked,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            if self.bus:
                await self.bus.publish("sandbox.run", **result.summary())
            return result

        if self.settings.sandbox_mode == "docker":
            result = self._run_docker(ws, command, timeout_s, env_extra, max_out)
        else:
            result = await self._run_local(ws, command, timeout_s, env_extra, cwd, network, max_out)
        result.duration_ms = int((time.monotonic() - started) * 1000)
        if self.bus:
            await self.bus.publish("sandbox.run", **result.summary())
        return result

    async def _run_local(
        self,
        ws: Path,
        command: str,
        timeout_s: int | None,
        env_extra: dict | None,
        cwd: str,
        network: str | None,
        max_out: int,
    ) -> SandboxResult:
        timeout = timeout_s or self.settings.sandbox_timeout_s
        home = ws / ".home"
        tmp = ws / ".tmp"
        home.mkdir(exist_ok=True)
        tmp.mkdir(exist_ok=True)
        env = scrub_env(os.environ)
        env.update(env_extra or {})
        env["HOME"] = str(home)
        env["TMPDIR"] = str(tmp)
        env["PYTHONPATH"] = str(ws)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_CONFIG_GLOBAL"] = "/dev/null"

        use_unshare = (network or self.settings.sandbox_network) == "none" and self._network_isolation()
        prefix = ["unshare", "-n", "--"] if use_unshare else []
        argv = [*prefix, "/bin/sh", "-c", command]
        cwd_path = (ws / cwd).resolve() if cwd and cwd != "." else ws
        if ws not in cwd_path.parents and cwd_path != ws:
            cwd_path = ws

        cpu = self.settings.sandbox_cpu_s
        mem_bytes = self.settings.sandbox_memory_mb * 1024 * 1024
        nofile = 256
        fsize = 200 * 1024 * 1024

        def limits() -> None:  # executed in the child
            try:
                os.setsid()
            except Exception:
                pass
            import resource

            for res, value in (
                (resource.RLIMIT_CPU, (cpu, cpu + 1)),
                (resource.RLIMIT_AS, (mem_bytes, mem_bytes)),
                (resource.RLIMIT_NOFILE, (nofile, nofile)),
                (resource.RLIMIT_FSIZE, (fsize, fsize)),
                (resource.RLIMIT_NPROC, (128, 128)),
            ):
                try:
                    resource.setrlimit(res, value)
                except Exception:
                    pass

        try:
            proc = subprocess.Popen(
                argv,
                cwd=str(cwd_path),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
                preexec_fn=limits,
            )
        except Exception as exc:
            return SandboxResult(
                command=redact_secrets(command),
                exit_code=127,
                stdout="",
                stderr=f"failed to start: {exc}",
                mode="local",
            )
        timed_out = False
        try:
            out, err = await _communicate(proc, timeout)
        except (TimeoutError, subprocess.TimeoutExpired):
            timed_out = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                proc.kill()
            out, err = await asyncio.to_thread(proc.communicate)
        out = _decode(out)[:max_out]
        err = _decode(err)[:max_out]
        return SandboxResult(
            command=redact_secrets(command),
            exit_code=proc.returncode if not timed_out else 124,
            stdout=redact_secrets(out),
            stderr=redact_secrets(err),
            timed_out=timed_out,
            mode="local",
            network_isolated=use_unshare,
        )

    def _run_docker(self, ws: Path, command: str, timeout_s, env_extra, max_out: int) -> SandboxResult:
        if not shutil.which("docker"):
            return SandboxResult(
                command=redact_secrets(command),
                exit_code=125,
                stdout="",
                stderr="docker mode requested but docker is not installed",
                mode="docker",
            )
        env_args = []
        for k, v in (env_extra or {}).items():
            env_args += ["-e", f"{k}={v}"]
        cmd = [
            "docker", "run", "--rm",
            "--network", "none" if self.settings.sandbox_network == "none" else "bridge",
            "--memory", f"{self.settings.sandbox_memory_mb}m",
            "--cpus", "1",
            "--pids-limit", "128",
            "--read-only",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "-v", f"{ws}:/workspace:rw",
            "-w", "/workspace",
            "-e", "HOME=/tmp",
            "-e", "PYTHONPATH=/workspace",
            *env_args,
            "python:3.12-slim",
            "sh", "-c", command,
        ]
        try:
            r = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout_s or self.settings.sandbox_timeout_s
            )
            return SandboxResult(
                command=redact_secrets(command),
                exit_code=r.returncode,
                stdout=redact_secrets(r.stdout)[:max_out],
                stderr=redact_secrets(r.stderr)[:max_out],
                mode="docker",
                network_isolated=self.settings.sandbox_network == "none",
            )
        except subprocess.TimeoutExpired:
            return SandboxResult(
                command=redact_secrets(command),
                exit_code=124,
                stdout="",
                stderr="docker execution timed out",
                timed_out=True,
                mode="docker",
            )
        except Exception as exc:
            return SandboxResult(
                command=redact_secrets(command),
                exit_code=125,
                stdout="",
                stderr=f"{type(exc).__name__}: {exc}",
                mode="docker",
            )

    # --------------------------------------------------------------- helpers
    async def run_tests(
        self,
        workspace: Path | str,
        command: str = "python -m pytest -q -p no:cacheprovider",
        timeout_s: int | None = None,
    ) -> tuple[SandboxResult, dict]:
        result = await self.run(workspace, command, timeout_s=timeout_s)
        return result, summarize_tests(result.stdout + "\n" + result.stderr)

    async def compile(self, workspace: Path | str, target: str = "app") -> SandboxResult:
        return await self.run(workspace, f"python -m compileall -q {target}")


async def _communicate(proc, timeout: int) -> tuple[bytes, bytes]:
    # subprocess.Popen.communicate is blocking; keep the event loop responsive.
    return await asyncio.to_thread(proc.communicate, timeout=timeout)


def _decode(data: bytes | str | None) -> str:
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    return data.decode("utf-8", errors="replace")
