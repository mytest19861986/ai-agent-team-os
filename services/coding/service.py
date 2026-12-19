"""Workspace file operations, validated patch application, git and test runs.

Path safety: every file path is resolved under the project workspace. Symlinks
that escape are rejected. Generated content is scanned for real secret tokens
and never written when found. The workspace is a git repository with milestone
commits, giving a recovery point per phase.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Iterable

from packages.contracts.schemas import FilePatch
from packages.shared.utils import safe_slug, utcnow

from core.security import (
    is_sensitive_filename,
    looks_secret,
    redact_secrets,
    safe_join,
    scrub_env,
    sha256_file,
)

log = logging.getLogger(__name__)

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_FILES = 400
MAX_TOTAL_BYTES = 25 * 1024 * 1024
HARD_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----)")
BINARY_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz", ".tar",
    ".woff", ".woff2", ".ttf", ".otf", ".mp3", ".mp4", ".exe", ".so", ".pyc", ".db",
}


def _git_env(workspace: Path) -> dict[str, str]:
    env = scrub_env(os.environ)
    env.update(
        {
            "HOME": str(workspace / ".home"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "AITOS Agent",
            "GIT_AUTHOR_EMAIL": "agents@aitos.local",
            "GIT_COMMITTER_NAME": "AITOS Agent",
            "GIT_COMMITTER_EMAIL": "agents@aitos.local",
        }
    )
    return env


class CodingService:
    def __init__(self, settings, db=None, bus=None) -> None:
        self.settings = settings
        self.db = db
        self.bus = bus
        self.sandbox = None  # injected by the app to avoid a circular import

    # ------------------------------------------------------------- workspace
    def workspace(self, project) -> Path:
        pid = getattr(project, "id", "") or "unknown"
        ws = self.settings.workspaces_dir / pid / "workspace"
        ws.mkdir(parents=True, exist_ok=True)
        try:
            ws.chmod(0o755)
        except OSError:
            pass
        return ws

    def init_workspace(self, project) -> Path:
        ws = self.workspace(project)
        (ws / ".home").mkdir(exist_ok=True)
        (ws / ".tmp").mkdir(exist_ok=True)
        gitignore = ws / ".gitignore"
        if not gitignore.exists():
            gitignore.write_text(
                "\n".join(
                    [
                        "__pycache__/",
                        "*.py[cod]",
                        ".pytest_cache/",
                        ".venv/",
                        "node_modules/",
                        ".env",
                        ".home/",
                        ".tmp/",
                        "dist/",
                        "build/",
                        "",
                    ]
                )
            )
        if not (ws / ".git").exists() and self.settings.sandbox_allow_git:
            self._git(ws, ["init", "-q"], check=False)
            self._git(ws, ["config", "user.name", "AITOS Agent"], check=False)
            self._git(ws, ["config", "user.email", "agents@aitos.local"], check=False)
        return ws

    def ensure_workspace(self, project) -> Path:
        ws = self.workspace(project)
        if not (ws / ".gitignore").exists():
            self.init_workspace(project)
        return ws

    # ----------------------------------------------------------------- files
    def list_files(self, project, max_entries: int = 500) -> list[dict]:
        ws = self.ensure_workspace(project)
        out = []
        for root, dirs, files in os.walk(ws):
            dirs[:] = [d for d in dirs if d not in {".git", ".home", ".tmp", "__pycache__", "node_modules", ".pytest_cache"}]
            for name in files:
                p = Path(root) / name
                rel = p.relative_to(ws).as_posix()
                if is_sensitive_filename(rel):
                    continue
                try:
                    size = p.stat().st_size
                except OSError:
                    continue
                out.append({"path": rel, "size": size, "binary": p.suffix.lower() in BINARY_SUFFIXES})
            if len(out) >= max_entries:
                break
        return sorted(out, key=lambda x: x["path"])

    def read_file(self, project, path: str, max_chars: int = 100_000) -> str:
        ws = self.ensure_workspace(project)
        target = safe_join(ws, path)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(path)
        if target.stat().st_size > MAX_FILE_BYTES:
            raise ValueError("file too large to read")
        text = target.read_text(encoding="utf-8", errors="replace")
        if len(text) > max_chars:
            text = text[:max_chars] + "\n[truncated by platform]"
        return text

    def write_file(self, project, path: str, content: str, *, actor=None) -> dict:
        ws = self.ensure_workspace(project)
        target = safe_join(ws, path)
        if is_sensitive_filename(path):
            raise PermissionError("refusing to write a sensitive filename")
        if len(content.encode("utf-8")) > MAX_FILE_BYTES:
            raise ValueError("file exceeds size limit")
        hard = HARD_SECRET_RE.search(content or "")
        if hard:
            raise PermissionError("content contains a real secret token; secrets belong in the provider settings")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        info = {"path": path, "bytes": target.stat().st_size, "sha256": sha256_file(target)}
        if self.db:
            self._record_artifact(project, None, path, "file", info["sha256"], info["bytes"])
        if self.bus:
            self.bus.publish_nowait("file.changed", path=path, action="write", project_id=getattr(project, "id", None))
        return info

    def delete_file(self, project, path: str, *, actor=None) -> dict:
        ws = self.ensure_workspace(project)
        target = safe_join(ws, path)
        if target == ws or ".git" in target.parts:
            raise PermissionError("refusing to delete workspace root or git metadata")
        if not target.exists():
            return {"path": path, "deleted": False}
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        if self.bus:
            self.bus.publish_nowait("file.changed", path=path, action="delete", project_id=getattr(project, "id", None))
        return {"path": path, "deleted": True}

    # ----------------------------------------------------------------- patch
    def apply_patch(self, project, files: Iterable[FilePatch | dict], *, task=None, actor=None) -> dict:
        ws = self.ensure_workspace(project)
        written, deleted, errors = [], [], []
        total = 0
        for item in list(files)[:MAX_FILES]:
            f = item if isinstance(item, FilePatch) else FilePatch(**item)
            path = (f.path or "").strip().replace("\\", "/")
            if not path:
                errors.append({"path": path, "error": "empty path"})
                continue
            try:
                target = safe_join(ws, path)
            except Exception as exc:
                errors.append({"path": path, "error": str(exc)})
                continue
            if f.operation in ("delete", "remove"):
                try:
                    if target.exists():
                        target.unlink()
                    deleted.append(path)
                except Exception as exc:
                    errors.append({"path": path, "error": str(exc)})
                continue
            if f.operation == "move" and f.new_path:
                try:
                    dest = safe_join(ws, f.new_path)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.rename(dest)
                    written.append(f.new_path)
                except Exception as exc:
                    errors.append({"path": path, "error": str(exc)})
                continue
            content = f.content or ""
            size = len(content.encode("utf-8"))
            total += size
            if size > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
                errors.append({"path": path, "error": "file/patch size limit exceeded"})
                continue
            if is_sensitive_filename(path):
                errors.append({"path": path, "error": "sensitive filename refused"})
                continue
            if HARD_SECRET_RE.search(content):
                errors.append({"path": path, "error": "real secret token refused"})
                continue
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                written.append(path)
                if self.db:
                    self._record_artifact(project, task, path, "file", sha256_file(target), target.stat().st_size)
            except Exception as exc:
                errors.append({"path": path, "error": str(exc)})
        if written or deleted:
            self.git_commit(project, f"apply patch: {len(written)} written, {len(deleted)} deleted")
            if self.bus:
                self.bus.publish_nowait(
                    "file.changed", action="patch", project_id=getattr(project, "id", None), files=written[:50]
                )
        return {"written": written, "deleted": deleted, "errors": errors}

    def _record_artifact(self, project, task, path: str, kind: str, digest: str, size: int) -> None:
        # Artifact rows are written by the async workflow; kept as a sync hook.
        return None

    # ------------------------------------------------------------------ git
    def _git(self, ws: Path, args: list[str], check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args],
            cwd=str(ws),
            env=_git_env(ws),
            capture_output=True,
            text=True,
            timeout=60,
            check=check,
        )

    def git_commit(self, project, message: str) -> dict:
        ws = self.ensure_workspace(project)
        if not self.settings.sandbox_allow_git:
            return {"committed": False, "reason": "git disabled"}
        try:
            self._git(ws, ["add", "-A"], check=False)
            status = self._git(ws, ["status", "--porcelain"], check=False)
            if not status.stdout.strip():
                return {"committed": False, "reason": "nothing to commit"}
            self._git(ws, ["commit", "-q", "-m", message[:200]], check=False)
            head = self._git(ws, ["rev-parse", "--short", "HEAD"], check=False)
            return {"committed": True, "sha": head.stdout.strip()}
        except Exception as exc:
            return {"committed": False, "reason": str(exc)[:200]}

    def git_status(self, project) -> dict:
        ws = self.ensure_workspace(project)
        if not (ws / ".git").exists():
            return {"initialized": False, "changes": []}
        status = self._git(ws, ["status", "--porcelain"], check=False)
        head = self._git(ws, ["log", "-1", "--oneline"], check=False)
        return {
            "initialized": True,
            "head": head.stdout.strip(),
            "changes": [line for line in status.stdout.splitlines() if line.strip()][:200],
        }

    # --------------------------------------------------------------- context
    def collect_files(self, project, max_chars: int = 24_000, max_files: int = 12) -> dict:
        """Return a prompt-sized snapshot of the workspace for a model."""
        ws = self.ensure_workspace(project)
        files = self.list_files(project, max_entries=200)
        text_files = [f for f in files if not f["binary"] and f["path"].endswith((".py", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".html", ".css", ".js", ".ts"))]
        snapshot = {"tree": [f["path"] for f in files], "files": {}, "truncated": False}
        used = 0
        for f in text_files[:max_files]:
            path = f["path"]
            if is_sensitive_filename(path):
                continue
            try:
                content = self.read_file(project, path, max_chars=8000)
            except Exception:
                continue
            remaining = max_chars - used
            if remaining <= 200:
                snapshot["truncated"] = True
                break
            if len(content) > remaining:
                content = content[:remaining] + "\n# [truncated]"
                snapshot["truncated"] = True
            snapshot["files"][path] = content
            used += len(content)
        return snapshot

    # ------------------------------------------------------------- security
    def security_scan(self, project) -> dict:
        ws = self.ensure_workspace(project)
        findings = []
        patterns = [
            (r"\beval\s*\(", "high", "eval() executes arbitrary code"),
            (r"\bexec\s*\(", "high", "exec() executes arbitrary code"),
            (r"\bpickle\.loads?\s*\(", "high", "pickle deserialization of untrusted data"),
            (r"yaml\.load\s*\(", "medium", "yaml.load without SafeLoader"),
            (r"shell\s*=\s*True", "medium", "shell=True can enable command injection"),
            (r"os\.system\s*\(", "medium", "os.system command injection risk"),
            (r"verify\s*=\s*False", "medium", "TLS verification disabled"),
            (r"\bmd5\s*\(", "low", "MD5 is not a security hash"),
            (r"(?i)password\s*=\s*['\"][^'\"]{4,}['\"]", "high", "hardcoded password"),
            (r"(?i)api[_-]?key\s*=\s*['\"][A-Za-z0-9_\-]{16,}['\"]", "high", "hardcoded API key"),
        ]
        for f in self.list_files(project, max_entries=400):
            if f["binary"]:
                continue
            if not f["path"].endswith((".py", ".js", ".ts", ".java", ".go", ".php", ".rb", ".sh", ".env.example")):
                continue
            try:
                text = self.read_file(project, f["path"], max_chars=60_000)
            except Exception:
                continue
            for i, line in enumerate(text.splitlines(), 1):
                for pattern, severity, message in patterns:
                    if re.search(pattern, line):
                        findings.append(
                            {
                                "severity": severity,
                                "file": f["path"],
                                "line": i,
                                "issue": message,
                                "suggestion": "review and remove or contain this construct",
                            }
                        )
        findings.sort(key=lambda x: {"high": 0, "medium": 1, "low": 2}.get(x["severity"], 3))
        return {"findings": findings[:100], "count": len(findings), "scanned_files": len(self.list_files(project, max_entries=400))}

    # ------------------------------------------------------------- test logs
    def save_log(self, project, name: str, text: str) -> str:
        logs = self.settings.artifacts_dir / getattr(project, "id", "unknown") / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        path = logs / f"{safe_slug(name)}-{utcnow().strftime('%Y%m%d-%H%M%S')}.log"
        path.write_text(text, encoding="utf-8")
        return str(path)


def extract_patch(text: str) -> list[dict] | None:
    """Parse a model reply that contains a JSON object with a files array."""
    from packages.shared.utils import parse_json_block

    data = parse_json_block(text or "")
    if isinstance(data, dict) and isinstance(data.get("files"), list):
        return [f for f in data["files"] if isinstance(f, dict)]
    if isinstance(data, list):
        return [f for f in data if isinstance(f, dict)]
    return None
