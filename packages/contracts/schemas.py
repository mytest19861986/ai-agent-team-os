"""Typed contracts used across the platform (provider results, task specs, phase outcomes)."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any


class ProviderStatus(str, enum.Enum):
    OK = "ok"
    LOGIN_REQUIRED = "login_required"
    RATE_LIMITED = "rate_limited"
    TIMEOUT = "timeout"
    ERROR = "error"


@dataclass
class ConversationRef:
    """Opaque reference to a conversation on a provider (URL or server-side id)."""

    conversation_id: str
    url: str | None = None
    title: str | None = None


@dataclass
class ProviderResult:
    status: ProviderStatus
    text: str = ""
    conversation: ConversationRef | None = None
    error: str | None = None
    duration_ms: int = 0
    raw: dict[str, Any] = field(default_factory=dict)
    simulated: bool = False

    @property
    def ok(self) -> bool:
        return self.status is ProviderStatus.OK and bool(self.text.strip())


@dataclass
class HealthReport:
    # logged_in | needs_login | ok | unavailable | error | disabled | unknown
    state: str
    detail: str = ""


@dataclass
class ProviderRequest:
    request_id: str
    project_id: str
    task_id: str
    provider: str
    prompt: str
    conversation_id: str | None = None
    timeout_ms: int = 180_000
    attachments: list[str] = field(default_factory=list)  # absolute paths inside workspace


@dataclass
class TaskSpec:
    title: str
    description: str
    role: str
    depends_on: list[str] = field(default_factory=list)
    acceptance: list[str] = field(default_factory=list)
    priority: int = 0
    max_attempts: int = 3


@dataclass
class PhaseOutcome:
    phase: str
    success: bool
    summary: str = ""
    artifacts: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    # next phase override (e.g. route into ERROR_DETECTION); None = default transition
    next_phase: str | None = None
    # set when human approval is required before continuing
    approval_request_id: str | None = None
    # pause the project (login required, rate limit) instead of retrying
    pause_project: bool = False


@dataclass
class FilePatch:
    path: str
    content: str = ""
    operation: str = "write"  # write|delete|move
    new_path: str | None = None


@dataclass
class ProviderCapabilities:
    service: str
    kind: str  # browser|api|ollama|manual|scripted
    supports_files: bool = False
    supports_conversation: bool = True
    requires_login: bool = True
    simulated: bool = False
