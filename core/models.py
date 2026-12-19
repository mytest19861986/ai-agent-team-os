"""SQLAlchemy domain models: providers, agents, projects, runs, tasks, messages, memory, audit."""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Enum as SAEnum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from packages.shared.utils import new_id, utcnow


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------- enums ---


class ProviderKind(str, enum.Enum):
    browser = "browser"
    api = "api"
    ollama = "ollama"
    manual = "manual"
    scripted = "scripted"


class HealthState(str, enum.Enum):
    unknown = "unknown"
    logged_in = "logged_in"
    needs_login = "needs_login"
    ok = "ok"
    unavailable = "unavailable"
    error = "error"
    disabled = "disabled"


class ProjectStatus(str, enum.Enum):
    draft = "draft"
    running = "running"
    paused = "paused"
    awaiting_approval = "awaiting_approval"
    delivered = "delivered"
    failed = "failed"
    cancelled = "cancelled"


class RunStatus(str, enum.Enum):
    running = "running"
    finished = "finished"
    failed = "failed"
    cancelled = "cancelled"


class TaskStatus(str, enum.Enum):
    queued = "queued"
    assigned = "assigned"
    running = "running"
    review = "review"
    passed = "passed"
    failed = "failed"
    blocked = "blocked"
    cancelled = "cancelled"


class MsgKind(str, enum.Enum):
    system = "system"
    text = "text"
    request = "request"
    response = "response"
    broadcast = "broadcast"
    vote = "vote"
    artifact = "artifact"


class ApprovalStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    expired = "expired"


# ------------------------------------------------------------- providers ---


class ProviderAccount(Base):
    __tablename__ = "provider_accounts"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("prov"))
    service: Mapped[str] = mapped_column(String(40))  # chatgpt | claude | ... | openai | ollama | manual | scripted
    label: Mapped[str] = mapped_column(String(120), default="")
    kind: Mapped[str] = mapped_column(SAEnum(ProviderKind))
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # base_url, model, headless, ...
    secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)  # encrypted api key
    health: Mapped[str] = mapped_column(SAEnum(HealthState), default=HealthState.unknown)
    health_detail: Mapped[str] = mapped_column(Text, default="")
    last_health_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    calls_count: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    agents: Mapped[list["Agent"]] = relationship(back_populates="account")


# ---------------------------------------------------------------- agents ---


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("agent"))
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(40), index=True)  # role key from roles.py
    description: Mapped[str] = mapped_column(Text, default="")
    account_id: Mapped[str | None] = mapped_column(
        ForeignKey("provider_accounts.id"), nullable=True
    )
    model: Mapped[str] = mapped_column(String(80), default="")
    system_prompt: Mapped[str] = mapped_column(Text, default="")
    tools_override: Mapped[list] = mapped_column(JSON, default=list)  # [] -> role defaults
    team_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="idle")  # idle|busy|error
    max_parallel_tasks: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    account: Mapped[ProviderAccount | None] = relationship(back_populates="agents")


# -------------------------------------------------------------- projects ---


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("prj"))
    title: Mapped[str] = mapped_column(String(200))
    goal: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(SAEnum(ProjectStatus), default=ProjectStatus.draft)
    phase: Mapped[str] = mapped_column(String(40), default="USER_GOAL", index=True)
    phase_attempts: Mapped[dict] = mapped_column(JSON, default=dict)  # phase -> attempts
    requirements: Mapped[dict] = mapped_column(JSON, default=dict)  # requirements doc
    acceptance_criteria: Mapped[list] = mapped_column(JSON, default=list)
    budget: Mapped[dict] = mapped_column(JSON, default=dict)  # max_minutes/calls/messages
    usage: Mapped[dict] = mapped_column(JSON, default=dict)  # provider_calls, messages, ...
    workspace: Mapped[str] = mapped_column(String(300), default="")  # rel path under workspaces
    team_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    runs: Mapped[list["ProjectRun"]] = relationship(back_populates="project")


class ProjectRun(Base):
    __tablename__ = "project_runs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("run"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    status: Mapped[str] = mapped_column(SAEnum(RunStatus), default=RunStatus.running)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    note: Mapped[str] = mapped_column(Text, default="")

    project: Mapped[Project] = relationship(back_populates="runs")


# ----------------------------------------------------------------- tasks ---


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (Index("ix_tasks_project_status", "project_id", "status"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("task"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    run_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    phase: Mapped[str] = mapped_column(String(40), default="")
    role: Mapped[str] = mapped_column(String(40), index=True)
    assignee_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(SAEnum(TaskStatus), default=TaskStatus.queued)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    depends_on: Mapped[list] = mapped_column(JSON, default=list)  # task ids
    acceptance: Mapped[list] = mapped_column(JSON, default=list)
    result_summary: Mapped[str] = mapped_column(Text, default="")
    artifacts: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    conversation_id: Mapped[str] = mapped_column(String(300), default="")


# -------------------------------------------------------------- messages ---


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_channel_ts", "channel", "created_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("msg"))
    project_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    run_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    channel: Mapped[str] = mapped_column(String(120), index=True)
    sender_agent_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    sender_name: Mapped[str] = mapped_column(String(80), default="system")
    recipient: Mapped[str] = mapped_column(String(80), default="group")  # 'group'|agent id|'user'|'system'
    kind: Mapped[str] = mapped_column(SAEnum(MsgKind), default=MsgKind.text)
    content: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    in_reply_to: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------- memory / docs ---


class MemoryEntry(Base):
    __tablename__ = "memory_entries"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("mem"))
    project_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    agent_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)  # None = shared
    kind: Mapped[str] = mapped_column(String(20), default="note")  # fact|decision|lesson|note
    content: Mapped[str] = mapped_column(Text)
    importance: Mapped[int] = mapped_column(Integer, default=1)  # 1..5
    tags: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("doc"))
    project_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(300))
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---------------------------------------------------------- audit / appr. ---


class AuditEntry(Base):
    __tablename__ = "audit_entries"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("aud"))
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    actor_type: Mapped[str] = mapped_column(String(10), default="system")  # user|agent|system
    actor_id: Mapped[str] = mapped_column(String(40), default="")
    action: Mapped[str] = mapped_column(String(80))
    target: Mapped[str] = mapped_column(String(200), default="")
    outcome: Mapped[str] = mapped_column(String(20), default="ok")  # ok|denied|error
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("appr"))
    project_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    run_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    requested_by: Mapped[str] = mapped_column(String(40), default="system")  # agent id or 'system'
    action: Mapped[str] = mapped_column(String(40), default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(SAEnum(ApprovalStatus), default=ApprovalStatus.pending)
    decided_by: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)


# ------------------------------------------------------------- telemetry ---


class ProviderCall(Base):
    """One outbound model call. Recorded before the caller changes task state,
    so a crash cannot turn an unknown result into a duplicate send."""

    __tablename__ = "provider_calls"
    __table_args__ = (Index("ix_provider_calls_project_ts", "project_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("call"))
    project_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    run_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    task_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    account_id: Mapped[str] = mapped_column(String(40), index=True)
    agent_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    request_id: Mapped[str] = mapped_column(String(40), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    prompt_chars: Mapped[int] = mapped_column(Integer, default=0)
    response_chars: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    conversation_id: Mapped[str] = mapped_column(String(300), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ManualRequest(Base):
    """A provider request waiting for a human pasted answer (manual mode).

    Persisted so a restart can show what is still pending; the response is
    delivered in-process, so an unanswered request after a restart is expired.
    """

    __tablename__ = "manual_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # request_id
    account_id: Mapped[str] = mapped_column(String(40), index=True)
    project_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    task_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    agent_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    prompt: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|answered|expired
    response: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Artifact(Base):
    """Lightweight index of generated files (content lives in the workspace)."""

    __tablename__ = "artifacts"
    __table_args__ = (Index("ix_artifacts_project", "project_id", "path"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("art"))
    project_id: Mapped[str] = mapped_column(String(40), index=True)
    task_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    path: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(20), default="file")  # file|doc|report|patch|voice
    sha256: Mapped[str] = mapped_column(String(64), default="")
    bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ------------------------------------------------------------ evaluation ---


class EvaluationRun(Base):
    """One Promptfoo-style evaluation run against a single provider account.

    `simulated` is copied from the provider results so a run against the
    scripted/demo provider can never be reported as a live-model evaluation.
    `results` keeps per-case outcomes (pass/fail, reason, latency, text head);
    prompts and secrets are not stored here.
    """

    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("eval"))
    account_id: Mapped[str] = mapped_column(String(40), index=True)
    service: Mapped[str] = mapped_column(String(40), default="")
    suite: Mapped[str] = mapped_column(String(40))
    trace_key: Mapped[str] = mapped_column(String(80), default="")  # ProviderCall.project_id of this run
    total: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    results: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
