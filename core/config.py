"""Runtime settings (env-driven, prefix AITOS_). See .env.example for documentation."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AITOS_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- core ---
    data_dir: Path = Path("var")
    db_url: str = ""  # empty -> sqlite inside data_dir
    api_token: str | None = None
    master_key: str | None = None
    log_level: str = "INFO"

    # --- browser / providers ---
    browser_headless: bool = True
    browser_timeout_ms: int = 180_000
    browser_min_interval_ms: int = 4_000
    provider_max_concurrency: int = 4
    browser_remote_enabled: bool = True
    # Linux without a display: start Xvfb on this display for headed login flows
    xvfb_display: str = ":99"
    # graceful backoff when a provider says "rate limited"
    rate_limit_cooldown_s: int = 30

    # --- agents / project loop ---
    max_fix_attempts: int = 3
    max_phase_attempts: int = 3
    discussion_rounds: int = 2
    context_max_chars: int = 24_000
    max_messages_per_task: int = 40
    max_messages_per_project: int = 600
    max_provider_calls_per_project: int = 200
    auto_resume: bool = True
    default_max_minutes: int = 90

    # --- sandbox ---
    sandbox_mode: Literal["local", "docker"] = "local"
    sandbox_timeout_s: int = 120
    sandbox_network: Literal["none", "allowlist"] = "none"
    sandbox_allow_hosts: str = ""  # comma separated, used only in docker mode
    sandbox_max_output_bytes: int = 200_000
    sandbox_memory_mb: int = 1024
    sandbox_cpu_s: int = 60
    sandbox_allow_git: bool = True

    # --- human approval (policy for sensitive actions) ---
    human_approval_required: bool = True
    approval_policy: dict[str, bool] = {
        "delete_project": True,
        "delete_outside_workspace": True,
        "external_send": True,
        "payment": True,
        "publish": True,
        "provider_secret_change": True,
    }

    # --- optional integrations (OFF unless configured) ---
    # OpenAI-compatible speech endpoints; audio stays local when unset.
    voice_stt_url: str = ""
    voice_stt_token: str = ""
    voice_tts_url: str = ""
    voice_tts_token: str = ""
    voice_max_bytes: int = 25_000_000
    # Generic HTTP collector for the JSONL trace export (Langfuse/OTel sidecar).
    trace_export_url: str = ""
    trace_export_token: str = ""

    # --- server ---
    host: str = "127.0.0.1"
    port: int = 8123
    cors_origins: str = ""  # comma separated; empty = same-origin only

    # ---- derived paths -------------------------------------------------
    @property
    def resolved_db_url(self) -> str:
        if self.db_url:
            return self.db_url
        sqlite_path = (self.data_dir / "aitos.db").resolve()
        return f"sqlite+aiosqlite:///{sqlite_path}"

    @property
    def keys_dir(self) -> Path:
        return self.data_dir / "keys"

    @property
    def profiles_dir(self) -> Path:
        return self.data_dir / "profiles"

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"

    @property
    def workspaces_dir(self) -> Path:
        return self.data_dir / "workspaces"

    @property
    def repos_dir(self) -> Path:
        return self.data_dir / "repos"

    @property
    def artifacts_dir(self) -> Path:
        return self.data_dir / "artifacts"

    @property
    def web_dir(self) -> Path:
        return REPO_ROOT / "apps" / "web" / "static"

    @property
    def db_path(self) -> Path | None:
        if self.resolved_db_url.startswith("sqlite"):
            return Path(self.resolved_db_url.split("///", 1)[1])
        return None

    def ensure_dirs(self) -> None:
        for path in (
            self.data_dir,
            self.keys_dir,
            self.profiles_dir,
            self.sessions_dir,
            self.workspaces_dir,
            self.repos_dir,
            self.artifacts_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)
            try:
                path.chmod(0o700)
            except OSError:
                pass


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    return s
