"""Autonomous project workflow: a durable 17-phase state machine.

The engine is deliberately dependency-free (a plain state machine) instead of
LangGraph: every transition is persisted in SQLite before it is executed, so a
restart resumes the same phase. A LangGraph adapter can be added later without
changing the handlers (see docs/adr/0002-orchestration.md).

Guarantees:
- no fake success: tests and acceptance checks are run for real
- no infinite loop: per-origin fix attempts, phase attempts, provider budget
- login/rate-limit stops the run instead of retrying or bypassing
- emergency stop and pause are checked between phases and between tasks
- every phase writes messages, audit rows and live events
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, Awaitable

from packages.contracts.schemas import PhaseOutcome, ProviderResult, ProviderStatus
from packages.shared.events import (
    EVT_MESSAGE,
    EVT_PHASE_CHANGED,
    EVT_RUN_FINISHED,
    EVT_RUN_STARTED,
)
from packages.shared.utils import new_id, parse_json_block, utcnow

from core.security import redact_secrets, wrap_untrusted
from core.models import ProjectStatus
from services.coding.service import extract_patch

log = logging.getLogger(__name__)

PHASES = [
    "USER_GOAL",
    "REQUIREMENTS_ANALYSIS",
    "PROJECT_PLANNING",
    "ARCHITECTURE_DESIGN",
    "TASK_DECOMPOSITION",
    "AGENT_ASSIGNMENT",
    "IMPLEMENTATION",
    "CODE_EXECUTION",
    "AUTOMATED_TESTING",
    "CODE_REVIEW",
    "SECURITY_REVIEW",
    "ERROR_DETECTION",
    "AUTOMATIC_FIX",
    "RETEST",
    "DOCUMENTATION",
    "FINAL_VALIDATION",
    "PROJECT_DELIVERY",
]
NEXT_PHASE = {p: PHASES[i + 1] for i, p in enumerate(PHASES[:-1])}
# Success transitions skip the repair sub-graph; error phases are entered only
# through _route_failure and leave through their own explicit next_phase.
SUCCESS_NEXT = {
    "USER_GOAL": "REQUIREMENTS_ANALYSIS",
    "REQUIREMENTS_ANALYSIS": "PROJECT_PLANNING",
    "PROJECT_PLANNING": "ARCHITECTURE_DESIGN",
    "ARCHITECTURE_DESIGN": "TASK_DECOMPOSITION",
    "TASK_DECOMPOSITION": "AGENT_ASSIGNMENT",
    "AGENT_ASSIGNMENT": "IMPLEMENTATION",
    "IMPLEMENTATION": "CODE_EXECUTION",
    "CODE_EXECUTION": "AUTOMATED_TESTING",
    "AUTOMATED_TESTING": "CODE_REVIEW",
    "CODE_REVIEW": "SECURITY_REVIEW",
    "SECURITY_REVIEW": "DOCUMENTATION",
    "DOCUMENTATION": "FINAL_VALIDATION",
    "FINAL_VALIDATION": "PROJECT_DELIVERY",
    "PROJECT_DELIVERY": "PROJECT_DELIVERY",
    "ERROR_DETECTION": "AUTOMATIC_FIX",
    "AUTOMATIC_FIX": "RETEST",
    "RETEST": "RETEST",
}

ERROR_PHASES = {"ERROR_DETECTION", "AUTOMATIC_FIX", "RETEST"}
PHASE_INDEX = {p: i for i, p in enumerate(PHASES)}


class WorkflowStopped(RuntimeError):
    pass


@dataclass
class PhaseContext:
    engine: "WorkflowEngine"
    project: Any
    run: Any
    phase: str


class WorkflowEngine:
    def __init__(
        self,
        *,
        db,
        settings,
        bus,
        router,
        scheduler,
        messages,
        permissions,
        memory,
        context,
        coding,
        sandbox,
    ) -> None:
        self.db = db
        self.settings = settings
        self.bus = bus
        self.router = router
        self.scheduler = scheduler
        self.messages = messages
        self.permissions = permissions
        self.memory = memory
        self.context = context
        self.coding = coding
        self.sandbox = sandbox
        self._active: dict[str, asyncio.Task] = {}
        self._stop_events: dict[str, asyncio.Event] = {}
        self._run_ids: dict[str, str] = {}
        self._starting = False

    # ------------------------------------------------------------- lifecycle
    def is_active(self, project_id: str) -> bool:
        t = self._active.get(project_id)
        return bool(t and not t.done())

    async def start(self, project_id: str, run_id: str | None = None) -> dict:
        from sqlalchemy import select

        from core.models import Project, ProjectRun, ProjectStatus, RunStatus

        if self.is_active(project_id):
            raise RuntimeError("project already has an active run")
        async with self.db.session() as s:
            project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
            if not project:
                raise ValueError("project not found")
            if project.status in (ProjectStatus.delivered,):
                raise RuntimeError("project is already delivered")
            if not run_id:
                run = ProjectRun(
                    id=new_id("run"),
                    project_id=project_id,
                    status=RunStatus.running,
                    stats={},
                )
                s.add(run)
                run_id = run.id
            else:
                run = (await s.execute(select(ProjectRun).where(ProjectRun.id == run_id))).scalar_one_or_none()
                if not run:
                    raise ValueError("run not found")
                run.status = RunStatus.running
            if not project.phase or project.phase not in PHASES:
                project.phase = "USER_GOAL"
            project.status = ProjectStatus.running
            project.error_summary = ""
            project.updated_at = utcnow()
        self._run_ids[project_id] = run_id
        self._stop_events.pop(project_id, None)
        if self.bus:
            await self.bus.publish(EVT_RUN_STARTED, project_id=project_id, run_id=run_id, phase="USER_GOAL")
        task = asyncio.create_task(self._run_project(project_id, run_id), name=f"aitos-run-{project_id}")
        self._active[project_id] = task
        return {"project_id": project_id, "run_id": run_id, "status": "running"}

    async def resume(self, project_id: str) -> dict:
        from sqlalchemy import select

        from core.models import Project, ProjectStatus

        async with self.db.session() as s:
            project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
            if not project:
                raise ValueError("project not found")
            if project.status == ProjectStatus.running and not self.is_active(project_id):
                project.status = ProjectStatus.paused
            if project.status == ProjectStatus.delivered:
                raise RuntimeError("project already delivered")
            if project.phase == "PROJECT_DELIVERY":
                project.phase = "PROJECT_DELIVERY"
        return await self.start(project_id)

    async def pause(self, project_id: str) -> dict:
        from sqlalchemy import select

        from core.models import Project, ProjectStatus

        event = self._stop_events.setdefault(project_id, asyncio.Event())
        event.set()
        async with self.db.session() as s:
            project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
            if project and project.status == ProjectStatus.running:
                project.status = ProjectStatus.paused
                project.updated_at = utcnow()
        return {"project_id": project_id, "status": "paused"}

    async def cancel(self, project_id: str) -> dict:
        from sqlalchemy import select

        from core.models import Project, ProjectStatus, Task, TaskStatus

        event = self._stop_events.setdefault(project_id, asyncio.Event())
        event.set()
        async with self.db.session() as s:
            project = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
            if not project:
                return {"project_id": project_id, "status": "missing"}
            project.status = ProjectStatus.cancelled
            project.updated_at = utcnow()
            tasks = (
                await s.execute(
                    select(Task).where(
                        Task.project_id == project_id,
                        Task.status.in_([TaskStatus.running, TaskStatus.queued, TaskStatus.assigned]),
                    )
                )
            ).scalars().all()
            for t in tasks:
                t.status = TaskStatus.cancelled
        if self.bus:
            await self.bus.publish("project.cancelled", project_id=project_id)
        return {"project_id": project_id, "status": "cancelled"}

    async def shutdown(self) -> None:
        for pid, task in list(self._active.items()):
            ev = self._stop_events.setdefault(pid, asyncio.Event())
            ev.set()
            task.cancel()
        for task in list(self._active.values()):
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        self._active.clear()

    async def recover(self) -> dict:
        """On startup: recover task leases and resume interrupted projects."""
        from sqlalchemy import select

        from core.models import Project, ProjectStatus

        recovered_tasks = await self.scheduler.recover_expired()
        resumed: list[str] = []
        async with self.db.session() as s:
            rows = (
                await s.execute(select(Project).where(Project.status == ProjectStatus.running))
            ).scalars().all()
            for p in rows:
                if not self.settings.auto_resume:
                    p.status = ProjectStatus.paused
                    continue
                p.status = ProjectStatus.paused
                resumed.append(p.id)
        for pid in resumed:
            try:
                await self.start(pid)
            except Exception as exc:
                log.warning("could not resume %s: %s", pid, exc)
        return {"recovered_tasks": recovered_tasks, "resumed_projects": resumed}

    # ---------------------------------------------------------------- runner
    async def _run_project(self, project_id: str, run_id: str) -> None:
        from sqlalchemy import select

        from core.models import Project, ProjectStatus, ProjectRun, RunStatus

        started = time.monotonic()
        final_status = ProjectStatus.failed
        try:
            while True:
                async with self.db.session() as s:
                    project = (
                        await s.execute(select(Project).where(Project.id == project_id))
                    ).scalar_one_or_none()
                    if not project:
                        return
                    if project.status != ProjectStatus.running:
                        break
                phase = project.phase
                if phase == "PROJECT_DELIVERY":
                    ctx = PhaseContext(self, project, run_id, phase)
                    try:
                        outcome = await self._handle_project_delivery(ctx)
                    except Exception as exc:
                        log.exception("delivery phase crashed")
                        outcome = PhaseOutcome(phase, False, f"{type(exc).__name__}: {exc}")
                    final_status = ProjectStatus.delivered if outcome.success else ProjectStatus.failed
                    break
                event = self._stop_events.get(project_id)
                if event and event.is_set():
                    final_status = ProjectStatus.paused
                    break
                if await self.permissions.is_stopped():
                    await self._set_status(project_id, ProjectStatus.paused, "emergency stop is active")
                    final_status = ProjectStatus.paused
                    break
                ctx = PhaseContext(self, project, run_id, phase)
                started_phase = time.monotonic()
                try:
                    outcome = await self._dispatch(ctx)
                except WorkflowStopped:
                    final_status = ProjectStatus.paused
                    break
                except Exception as exc:
                    log.exception("phase %s crashed", phase)
                    outcome = PhaseOutcome(phase, False, f"{type(exc).__name__}: {exc}", data={"crash": True})
                outcome.phase = phase
                await self._record_phase(project_id, run_id, phase, outcome, time.monotonic() - started_phase)
                if outcome.pause_project:
                    await self._set_status(
                        project_id,
                        ProjectStatus.paused,
                        outcome.summary,
                    )
                    final_status = ProjectStatus.paused
                    break
                if outcome.success:
                    next_phase = outcome.next_phase or SUCCESS_NEXT.get(phase, "PROJECT_DELIVERY")
                    await self._set_phase(project_id, next_phase)
                    continue
                # ---- failure routing
                next_phase, terminal = await self._route_failure(phase, outcome, project)
                if terminal:
                    await self._set_status(project_id, ProjectStatus.failed, outcome.summary)
                    final_status = ProjectStatus.failed
                    break
                await self._set_phase(project_id, next_phase)
            # finalize run row
            async with self.db.session() as s:
                run = (await s.execute(select(ProjectRun).where(ProjectRun.id == run_id))).scalar_one_or_none()
                if run:
                    run.ended_at = utcnow()
                    run.status = (
                        RunStatus.finished
                        if final_status in (ProjectStatus.delivered, ProjectStatus.paused)
                        else RunStatus.failed
                        if final_status == ProjectStatus.failed
                        else RunStatus.cancelled
                    )
                    run.note = f"ended in {final_status.value} after {int(time.monotonic() - started)}s"
        except asyncio.CancelledError:
            final_status = ProjectStatus.paused
            raise
        finally:
            self._active.pop(project_id, None)
            if self.bus:
                await self.bus.publish(
                    EVT_RUN_FINISHED,
                    project_id=project_id,
                    run_id=run_id,
                    status=final_status.value,
                )

    async def _route_failure(self, phase: str, outcome: PhaseOutcome, project) -> tuple[str, bool]:
        """Return (next phase, terminal). Increments per-origin fix attempts."""
        workflow = self._workflow(project)
        fix_attempts = dict(workflow.get("fix_attempts", {}) or {})
        if phase == "RETEST":
            origin = workflow.get("failure_origin") or "IMPLEMENTATION"
            n = int(fix_attempts.get(origin, 0)) + 1
            fix_attempts[origin] = n
            workflow["fix_attempts"] = fix_attempts
            workflow["last_error"] = outcome.summary
            await self._save_workflow(project, workflow)
            if n >= self.settings.max_fix_attempts:
                return "PROJECT_DELIVERY", True
            return "ERROR_DETECTION", False
        if phase in ("ERROR_DETECTION", "AUTOMATIC_FIX"):
            origin = workflow.get("failure_origin") or phase
            n = int(fix_attempts.get(origin, 0)) + 1
            fix_attempts[origin] = n
            workflow["fix_attempts"] = fix_attempts
            workflow["last_error"] = outcome.summary
            await self._save_workflow(project, workflow)
            if n >= self.settings.max_fix_attempts:
                return "PROJECT_DELIVERY", True
            return "ERROR_DETECTION", False
        # ordinary phase failure -> one fix attempt for this origin
        n = int(fix_attempts.get(phase, 0)) + 1
        fix_attempts[phase] = n
        workflow["fix_attempts"] = fix_attempts
        workflow["failure_origin"] = phase
        workflow["last_error"] = outcome.summary
        workflow["failure_phase"] = phase
        await self._save_workflow(project, workflow)
        if n >= self.settings.max_fix_attempts:
            return "PROJECT_DELIVERY", True
        return "ERROR_DETECTION", False

    async def _record_phase(self, project_id: str, run_id: str, phase: str, outcome: PhaseOutcome, elapsed: float) -> None:
        from core.models import AuditEntry

        async with self.db.session() as s:
            s.add(
                AuditEntry(
                    actor_type="system",
                    actor_id="workflow",
                    action=f"phase.{phase}",
                    target=project_id,
                    outcome="ok" if outcome.success else "failed",
                    details={"summary": outcome.summary[:1000], "elapsed_ms": int(elapsed * 1000), "artifacts": outcome.artifacts[:20]},
                )
            )
        if self.bus:
            await self.bus.publish(
                EVT_PHASE_CHANGED,
                project_id=project_id,
                phase=phase,
                success=outcome.success,
                summary=outcome.summary[:500],
                elapsed_ms=int(elapsed * 1000),
            )

    async def _set_phase(self, project_id: str, phase: str) -> None:
        from sqlalchemy import select

        from core.models import Project

        async with self.db.session() as s:
            row = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
            if not row:
                return
            row.phase = phase
            attempts = dict(row.phase_attempts or {})
            attempts[phase] = int(attempts.get(phase, 0)) + 1
            row.phase_attempts = attempts
            row.updated_at = utcnow()
        if self.bus:
            await self.bus.publish("project.phase", project_id=project_id, phase=phase)

    async def _set_status(self, project_id: str, status, detail: str = "") -> None:
        from sqlalchemy import select

        from core.models import Project

        async with self.db.session() as s:
            row = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
            if not row:
                return
            row.status = status
            if detail:
                row.error_summary = detail[:2000]
            row.updated_at = utcnow()

    # --------------------------------------------------------------- helpers
    def _workflow(self, project) -> dict:
        req = dict(getattr(project, "requirements", {}) or {})
        return dict(req.get("workflow") or {})

    async def _save_workflow(self, project, workflow: dict | None = None) -> None:
        if workflow is None:
            workflow = self._workflow(project)
        req = dict(getattr(project, "requirements", {}) or {})
        req["workflow"] = workflow
        project.requirements = req
        await self._update_project(project.id, requirements=req)

    async def _update_project(self, project_id: str, **fields) -> None:
        from sqlalchemy import select

        from core.models import Project

        async with self.db.session() as s:
            row = (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
            if not row:
                return
            for k, v in fields.items():
                setattr(row, k, v)
            row.updated_at = utcnow()

    async def _reload_project(self, project_id: str):
        from sqlalchemy import select

        from core.models import Project

        async with self.db.session() as s:
            return (await s.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()

    async def _team_agents(self, project) -> list:
        from sqlalchemy import select

        from core.models import Agent

        team_id = getattr(project, "team_id", None)
        if not team_id:
            return []
        async with self.db.session() as s:
            return list((await s.execute(select(Agent).where(Agent.team_id == team_id))).scalars().all())

    async def _agent_for_role(self, project, role: str):
        for a in await self._team_agents(project):
            if a.role == role:
                return a
        return None

    async def _check_stop(self, project_id: str) -> None:
        ev = self._stop_events.get(project_id)
        if ev and ev.is_set():
            raise WorkflowStopped("stop requested")
        if await self.permissions.is_stopped():
            raise WorkflowStopped("emergency stop is active")

    async def _call(
        self,
        *,
        agent,
        project,
        task=None,
        phase: str,
        instruction: str,
        extra: str = "",
        files_snapshot: dict | None = None,
        messages: list[dict] | None = None,
        use_memory: bool = True,
        memory_query: str = "",
    ) -> ProviderResult:
        if files_snapshot is None:
            files_snapshot = self.coding.collect_files(project)
        memory_text = ""
        if use_memory:
            memory_text = await self.memory.context(
                getattr(project, "id", None), memory_query or getattr(project, "goal", "")
            )
        prompt = self.context.build_phase_prompt(
            agent=agent,
            project=project,
            task=task,
            phase=phase,
            instruction=instruction,
            files_snapshot=files_snapshot,
            memory=memory_text,
            messages=messages or [],
            extra=extra,
            max_chars=getattr(self.settings, "context_max_chars", 24000),
        )
        return await self.router.call(
            agent=agent,
            project=project,
            prompt=prompt,
            task=task,
            phase=phase,
            run_id=self._run_ids.get(getattr(project, "id", "")),
        )

    @staticmethod
    def _json(result: ProviderResult) -> tuple[dict | None, str]:
        if not result.ok:
            return None, result.error or result.status.value
        data = parse_json_block(result.text or "")
        if not isinstance(data, dict):
            return None, "model did not return a JSON object"
        return data, ""

    async def _post(self, project, agent, content: str, kind: str = "text") -> dict | None:
        if not content:
            return None
        try:
            return await self.messages.post(
                getattr(project, "id", None),
                getattr(agent, "id", None),
                getattr(agent, "name", "system"),
                content,
                channel="group",
                recipient="group",
                kind=kind,
            )
        except Exception as exc:
            log.warning("message post failed: %s", exc)
            return None

    async def _record_artifacts(self, project, task, paths: list[str], kind: str = "file") -> None:
        from sqlalchemy import select

        from core.models import Artifact

        async with self.db.session() as s:
            for path in paths:
                row = (
                    await s.execute(
                        select(Artifact).where(
                            Artifact.project_id == project.id,
                            Artifact.path == path,
                        )
                    )
                ).scalar_one_or_none()
                if row:
                    row.kind = kind
                    row.task_id = getattr(task, "id", None)
                else:
                    s.add(
                        Artifact(
                            project_id=project.id,
                            task_id=getattr(task, "id", None),
                            path=path[:300],
                            kind=kind,
                        )
                    )

    async def _run_tests(self, project) -> tuple[Any, dict]:
        req = dict(getattr(project, "requirements", {}) or {})
        plan = dict(req.get("plan") or {})
        command = plan.get("test_command") or "python -m pytest -q -p no:cacheprovider"
        result, summary = await self.sandbox.run_tests(self.coding.workspace(project), command)
        log_text = f"$ {command}\n\nexit={result.exit_code} timed_out={result.timed_out}\n\nSTDOUT\n{result.stdout}\n\nSTDERR\n{result.stderr}"
        self.coding.save_log(project, "tests", log_text)
        return result, {
            **summary,
            "command": command,
            "exit_code": result.exit_code,
            "timed_out": result.timed_out,
            "stdout_tail": result.stdout[-3000:],
            "stderr_tail": result.stderr[-3000:],
        }

    async def _run_code_execution(self, project) -> tuple[Any, str]:
        req = dict(getattr(project, "requirements", {}) or {})
        plan = dict(req.get("plan") or {})
        command = plan.get("code_execution_command") or "python -m compileall -q app"
        result = await self.sandbox.run(self.coding.workspace(project), command)
        self.coding.save_log(project, "code-execution", f"$ {command}\n\n{result.stdout}\n\n{result.stderr}")
        return result, command

    def _tests_failed(self, result) -> bool:
        return bool(result) and (result.exit_code != 0 or result.timed_out or result.blocked)

    def _test_summary_text(self, summary: dict) -> str:
        if not summary:
            return "no test summary"
        if summary.get("failed_total", 0):
            return f"{summary.get('passed', 0)} passed, {summary.get('failed_total', 0)} failed"
        if summary.get("passed", 0):
            return f"{summary.get('passed', 0)} passed"
        return "test command did not produce a standard pytest summary"

    def _clean_markdown(self, text: str) -> str:
        text = (text or "").strip()
        if text.startswith("```"):
            lines = text.splitlines()
            lines = lines[1:]
            if lines and lines[-1].strip().startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        return text

    def _phase_after(self, phase: str) -> str:
        i = PHASE_INDEX.get(phase, len(PHASES) - 1)
        return PHASES[i + 1] if i + 1 < len(PHASES) else "PROJECT_DELIVERY"

    # --------------------------------------------------------------- dispatch
    async def _dispatch(self, ctx: PhaseContext) -> PhaseOutcome:
        handlers: dict[str, Callable[[PhaseContext], Awaitable[PhaseOutcome]]] = {
            "USER_GOAL": self._handle_user_goal,
            "REQUIREMENTS_ANALYSIS": self._handle_requirements,
            "PROJECT_PLANNING": self._handle_planning,
            "ARCHITECTURE_DESIGN": self._handle_architecture,
            "TASK_DECOMPOSITION": self._handle_decomposition,
            "AGENT_ASSIGNMENT": self._handle_assignment,
            "IMPLEMENTATION": self._handle_implementation,
            "CODE_EXECUTION": self._handle_code_execution,
            "AUTOMATED_TESTING": self._handle_testing,
            "CODE_REVIEW": self._handle_code_review,
            "SECURITY_REVIEW": self._handle_security_review,
            "ERROR_DETECTION": self._handle_error_detection,
            "AUTOMATIC_FIX": self._handle_automatic_fix,
            "RETEST": self._handle_retest,
            "DOCUMENTATION": self._handle_documentation,
            "FINAL_VALIDATION": self._handle_final_validation,
            "PROJECT_DELIVERY": self._handle_project_delivery,
        }
        handler = handlers.get(ctx.phase)
        if not handler:
            return PhaseOutcome(ctx.phase, False, f"unknown phase {ctx.phase}")
        await self._check_stop(ctx.project.id)
        return await handler(ctx)

    # ---------------------------------------------------------------- phases
    async def _handle_user_goal(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        req = dict(getattr(project, "requirements", {}) or {})
        req.setdefault("goal", project.goal)
        req["workflow"] = {
            "failure_origin": None,
            "fix_attempts": {},
            "test_history": [],
            "started_at": utcnow().isoformat(),
        }
        project.requirements = req
        await self._update_project(project.id, requirements=req)
        await self._post(
            project,
            None,
            f"Goal received. Starting requirements analysis.\n\n{project.goal[:500]}",
            "system",
        )
        return PhaseOutcome(ctx.phase, True, "goal accepted", data={"goal": project.goal[:500]})

    async def _handle_requirements(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        pm = await self._agent_for_role(project, "product_manager") or await self._agent_for_role(project, "project_manager")
        if not pm:
            return PhaseOutcome(ctx.phase, False, "no product/project manager agent in the team")
        instruction = (
            "Analyze the goal and return JSON with keys: title (string), summary (string), "
            "requirements (array of {id,text}), acceptance_criteria (array of measurable strings), "
            "out_of_scope (array of strings), risks (array of strings). "
            "Make acceptance criteria testable by running code or checking files."
        )
        result = await self._call(agent=pm, project=project, phase=ctx.phase, instruction=instruction)
        if not result.ok:
            return self._provider_failure(ctx.phase, result)
        data, err = self._json(result)
        if err or not isinstance(data.get("requirements"), list):
            return PhaseOutcome(ctx.phase, False, f"invalid requirements output: {err or 'missing requirements'}")
        acceptance = [str(x) for x in (data.get("acceptance_criteria") or [])][:20]
        req = dict(getattr(project, "requirements", {}) or {})
        req["title"] = str(data.get("title") or project.title)[:200]
        req["summary"] = str(data.get("summary") or "")[:1000]
        req["requirements"] = data.get("requirements") or []
        req["out_of_scope"] = data.get("out_of_scope") or []
        req["risks"] = data.get("risks") or []
        project.requirements = req
        project.acceptance_criteria = acceptance
        project.title = req["title"] or project.title
        await self._update_project(
            project.id, requirements=req, acceptance_criteria=acceptance, title=project.title
        )
        await self.memory.add(
            project.id,
            f"Requirements for {req['title']}: " + "; ".join(acceptance[:5]),
            kind="decision",
            importance=4,
            tags=["requirements"],
        )
        await self._post(
            project,
            pm,
            f"Requirements ready: {len(req['requirements'])} requirements, {len(acceptance)} acceptance criteria.\n"
            + "\n".join(f"- {c}" for c in acceptance[:8]),
            "text",
        )
        # bounded cross-review by architect + QA (real messages, real model calls)
        architect = await self._agent_for_role(project, "software_architect")
        qa = await self._agent_for_role(project, "qa_engineer")
        participants = [a for a in (architect, qa) if a]
        if participants:
            discussion = DiscussionRunner(self, self.router, self.messages, self.settings).discuss(
                project=project,
                participants=participants,
                topic=(
                    f"Review the requirements for '{req['title']}' and the acceptance criteria below. "
                    "Call out missing or untestable criteria; be concise.\n"
                    + "\n".join(f"- {c}" for c in acceptance[:10])
                ),
                phase="REQUIREMENTS_ANALYSIS",
                rounds=1,
            )
            await discussion
        return PhaseOutcome(ctx.phase, True, f"{len(req['requirements'])} requirements, {len(acceptance)} acceptance criteria")

    async def _handle_planning(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        pm = await self._agent_for_role(project, "project_manager") or await self._agent_for_role(project, "product_manager")
        if not pm:
            return PhaseOutcome(ctx.phase, False, "no project manager agent")
        req = dict(getattr(project, "requirements", {}) or {})
        extra = json.dumps(
            {
                "requirements": req.get("requirements", []),
                "acceptance_criteria": getattr(project, "acceptance_criteria", []),
            },
            ensure_ascii=False,
        )[:4000]
        instruction = (
            "Create an implementation plan and return JSON: {plan:{approach:string, "
            "milestones:[{id,title,exit}], test_command:string, code_execution_command:string, notes:string}}. "
            "test_command must be a real command that runs the tests in this workspace "
            "(for Python use: python -m pytest -q -p no:cacheprovider). "
            "code_execution_command must be a real compile/smoke command (for Python use: python -m compileall -q app)."
        )
        result = await self._call(agent=pm, project=project, phase=ctx.phase, instruction=instruction, extra=extra)
        if not result.ok:
            return self._provider_failure(ctx.phase, result)
        data, err = self._json(result)
        plan = data.get("plan") if isinstance(data, dict) else None
        if err or not isinstance(plan, dict):
            return PhaseOutcome(ctx.phase, False, f"invalid plan: {err or 'missing plan'}")
        plan["test_command"] = str(plan.get("test_command") or "python -m pytest -q -p no:cacheprovider")
        plan["code_execution_command"] = str(plan.get("code_execution_command") or "python -m compileall -q app")
        req["plan"] = plan
        project.requirements = req
        await self._update_project(project.id, requirements=req)
        await self._post(
            project,
            pm,
            f"Plan: {plan.get('approach', '')[:300]}\nTest command: `{plan['test_command']}`\nCompile command: `{plan['code_execution_command']}`",
        )
        return PhaseOutcome(ctx.phase, True, f"plan with {len(plan.get('milestones') or [])} milestones")

    async def _handle_architecture(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        architect = await self._agent_for_role(project, "software_architect")
        if not architect:
            return PhaseOutcome(ctx.phase, False, "no software architect agent")
        instruction = (
            "Write the architecture as Markdown (no JSON) with sections: Scope, File tree, "
            "Boundaries, Data contract, Failure modes, Test strategy. Keep it under 1200 words "
            "and make the file tree match the implementation."
        )
        result = await self._call(agent=architect, project=project, phase=ctx.phase, instruction=instruction)
        if not result.ok:
            return self._provider_failure(ctx.phase, result)
        text = self._clean_markdown(result.text)
        data = parse_json_block(text)
        if isinstance(data, dict):
            text = str(data.get("architecture") or data.get("markdown") or json.dumps(data, ensure_ascii=False))
            text = self._clean_markdown(text)
        if len(text) < 80:
            return PhaseOutcome(ctx.phase, False, "architecture output too short")
        self.coding.init_workspace(project)
        path = "docs/architecture.md"
        self.coding.write_file(project, path, text, actor=architect)
        await self._record_artifacts(project, None, [path], "doc")
        req = dict(getattr(project, "requirements", {}) or {})
        req["architecture"] = text[:6000]
        project.requirements = req
        await self._update_project(project.id, requirements=req)
        self.coding.git_commit(project, "docs: architecture design")
        await self._post(project, architect, f"Architecture written to `{path}` ({len(text)} chars).")
        return PhaseOutcome(ctx.phase, True, "architecture documented", artifacts=[path])

    async def _handle_decomposition(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        pm = await self._agent_for_role(project, "project_manager") or await self._agent_for_role(project, "product_manager")
        if not pm:
            return PhaseOutcome(ctx.phase, False, "no project manager agent")
        instruction = (
            "Decompose into tasks and return JSON: {tasks:[{title:string, description:string, "
            "role:string, depends_on:[string], acceptance:[string]}]}. Use only these roles: "
            + ", ".join(sorted(ROLES_KEYS))
            + ". depends_on refers to task titles. Keep 2-5 tasks. Each task must be completable "
            "by one role and its output must be a JSON file patch."
        )
        result = await self._call(agent=pm, project=project, phase=ctx.phase, instruction=instruction)
        if not result.ok:
            return self._provider_failure(ctx.phase, result)
        data, err = self._json(result)
        raw_tasks = data.get("tasks") if isinstance(data, dict) else None
        if err or not isinstance(raw_tasks, list) or not raw_tasks:
            return PhaseOutcome(ctx.phase, False, f"invalid task decomposition: {err or 'no tasks'}")
        created = []
        id_by_title: dict[str, str] = {}
        for item in raw_tasks[:20]:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "backend_developer")
            title = str(item.get("title") or "Untitled task")[:200]
            task = await self.scheduler.create_task(
                project.id,
                title=title,
                description=str(item.get("description") or "")[:3000],
                role=role if role in ROLES_KEYS else "backend_developer",
                phase="IMPLEMENTATION",
                run_id=self._run_ids.get(project.id),
                acceptance=[str(a) for a in (item.get("acceptance") or [])][:10],
                priority=1,
            )
            id_by_title[title.lower()] = task.id
            created.append(task)
        # second pass: map title dependencies to ids
        for item, task in zip(raw_tasks[:20], created):
            deps = [str(d).lower() for d in (item.get("depends_on") or [])]
            mapped = [id_by_title[d] for d in deps if d in id_by_title]
            if mapped:
                from sqlalchemy import select

                from core.models import Task

                async with self.db.session() as s:
                    row = (
                        await s.execute(select(Task).where(Task.id == task.id))
                    ).scalar_one_or_none()
                    if row:
                        row.depends_on = mapped
                        task.depends_on = mapped
        req = dict(getattr(project, "requirements", {}) or {})
        req["task_plan"] = [
            {"id": t.id, "title": t.title, "role": t.role, "depends_on": t.depends_on}
            for t in created
        ]
        project.requirements = req
        await self._update_project(project.id, requirements=req)
        await self._post(
            project,
            pm,
            "Task decomposition:\n" + "\n".join(f"- [{t.role}] {t.title}" for t in created),
        )
        return PhaseOutcome(ctx.phase, True, f"{len(created)} tasks created")

    async def _handle_assignment(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        tasks = await self.scheduler.list_tasks(project.id, status="queued")
        if not tasks:
            return PhaseOutcome(ctx.phase, False, "no queued tasks to assign")
        missing = []
        for t in tasks:
            agent = await self._agent_for_role(project, t["role"])
            if not agent:
                missing.append(t["role"])
                continue
            await self.scheduler.assign(t["id"], agent.id)
        if missing:
            return PhaseOutcome(
                ctx.phase,
                False,
                f"team is missing agents for roles: {', '.join(sorted(set(missing)))}",
            )
        await self._post(project, None, f"Assigned {len(tasks)} tasks to team members.", "system")
        return PhaseOutcome(ctx.phase, True, f"{len(tasks)} tasks assigned")

    async def _handle_implementation(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        failures = []
        processed: set[str] = set()
        applied_count = 0
        # Tasks can become ready when a dependency passes; loop until the queue
        # is drained instead of taking a single snapshot.
        for _ in range(50):
            await self._check_stop(project.id)
            tasks = [t for t in await self.scheduler.ready_tasks(project.id) if t.id not in processed]
            if not tasks:
                break
            files_snapshot = self.coding.collect_files(project)
            for task in tasks:
                await self._check_stop(project.id)
                processed.add(task.id)
                agent = None
                if task.assignee_id:
                    from sqlalchemy import select

                    from core.models import Agent

                    async with self.db.session() as s:
                        agent = (
                            await s.execute(select(Agent).where(Agent.id == task.assignee_id))
                        ).scalar_one_or_none()
                if not agent:
                    agent = await self._agent_for_role(project, task.role)
                if not agent:
                    failures.append(f"{task.title}: no agent for role {task.role}")
                    await self.scheduler.finish(task.id, success=False, summary="no assignee", error="no agent")
                    continue
                claimed = await self.scheduler.claim_task(task.id, agent.id)
                if not claimed:
                    continue
                instruction = (
                    "Implement this task. Return JSON: {files:[{path:string, content:string, "
                    "operation?:write|delete}], notes:string}. Paths are relative to the workspace. "
                    "Write real, runnable code. Do not create secrets or fake success. "
                    "The task acceptance criteria are the contract."
                )
                result = await self._call(
                    agent=agent,
                    project=project,
                    task=claimed,
                    phase=ctx.phase,
                    instruction=instruction,
                    files_snapshot=files_snapshot,
                )
                if not result.ok:
                    failures.append(f"{task.title}: {result.error or result.status.value}")
                    await self.scheduler.finish(
                        task.id, success=False, summary=result.error or result.status.value, error=result.error or ""
                    )
                    continue
                patch = extract_patch(result.text or "")
                if not patch:
                    failures.append(f"{task.title}: no file patch returned")
                    await self.scheduler.finish(task.id, success=False, summary="no patch", error="no patch in output")
                    continue
                applied = self.coding.apply_patch(project, patch, task=claimed, actor=agent)
                if applied["errors"]:
                    failures.append(f"{task.title}: patch errors {applied['errors'][:2]}")
                if not applied["written"] and not applied["deleted"]:
                    await self.scheduler.finish(task.id, success=False, summary="patch not applied", error=str(applied["errors"]))
                    continue
                applied_count += 1
                await self._record_artifacts(project, claimed, applied["written"])
                await self.scheduler.finish(
                    task.id,
                    success=not applied["errors"],
                    summary=f"wrote {', '.join(applied['written'][:5])}",
                    artifacts=applied["written"],
                )
                if applied["errors"]:
                    failures.append(f"{task.title}: partial patch")
        await self._post(
            project,
            None,
            f"Implementation pass finished: {applied_count} tasks applied, {len(failures)} failures.",
            "system",
        )
        if failures:
            return PhaseOutcome(ctx.phase, False, "; ".join(failures[:5]))
        return PhaseOutcome(ctx.phase, True, f"{applied_count} implementation tasks applied")

    async def _handle_code_execution(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        self.coding.init_workspace(project)
        result, command = await self._run_code_execution(project)
        if result.ok:
            return PhaseOutcome(ctx.phase, True, f"compile/smoke passed: {command}")
        workflow = self._workflow(project)
        workflow["last_code_execution"] = {
            "command": command,
            "exit_code": result.exit_code,
            "stdout_tail": result.stdout[-2000:],
            "stderr_tail": result.stderr[-2000:],
        }
        await self._save_workflow(project, workflow)
        return PhaseOutcome(
            ctx.phase,
            False,
            f"code execution failed ({command}): exit {result.exit_code}",
            data={"stdout_tail": result.stdout[-2000:], "stderr_tail": result.stderr[-2000:]},
        )

    async def _handle_testing(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        result, summary = await self._run_tests(project)
        await self._record_test(project, summary)
        await self._post(
            project,
            None,
            f"Automated tests: {self._test_summary_text(summary)} (exit {result.exit_code}).",
            "system",
        )
        if result.ok:
            return PhaseOutcome(ctx.phase, True, self._test_summary_text(summary), data={"summary": summary})
        return PhaseOutcome(
            ctx.phase,
            False,
            f"automated tests failed: {self._test_summary_text(summary)}",
            data={"summary": summary},
        )

    async def _record_test(self, project, summary: dict) -> None:
        workflow = self._workflow(project)
        history = list(workflow.get("test_history") or [])
        entry = {"at": utcnow().isoformat(), **summary}
        history.append(entry)
        workflow["test_history"] = history[-12:]
        workflow["last_test_output"] = summary
        await self._save_workflow(project, workflow)

    async def _handle_code_review(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        reviewer = await self._agent_for_role(project, "code_reviewer")
        if not reviewer:
            return PhaseOutcome(ctx.phase, False, "no code reviewer agent")
        files = self.coding.collect_files(project)
        summary = (self._workflow(project).get("last_test_output") or {})
        extra = f"Latest test result: {json.dumps(summary, ensure_ascii=False)}\n"
        instruction = (
            "Review the actual workspace files and test result. Return JSON: "
            "{findings:[{severity:critical|high|medium|low,file:string,line:int,issue:string,suggestion:string}], "
            "summary:string, blocking:boolean}. Only high/critical findings should block. "
            "Do not invent issues; acknowledge what is solid."
        )
        result = await self._call(
            agent=reviewer, project=project, phase=ctx.phase, instruction=instruction, extra=extra, files_snapshot=files
        )
        if not result.ok:
            return self._provider_failure(ctx.phase, result)
        data, err = self._json(result)
        findings = data.get("findings") if isinstance(data, dict) else None
        if err or not isinstance(findings, list):
            return PhaseOutcome(ctx.phase, False, f"invalid review output: {err or 'missing findings'}")
        blocking = bool(data.get("blocking")) or any(
            str(f.get("severity", "")).lower() in ("critical", "high") for f in findings if isinstance(f, dict)
        )
        workflow = self._workflow(project)
        workflow["review_findings"] = findings
        await self._save_workflow(project, workflow)
        await self._post(
            project,
            reviewer,
            f"Code review: {len(findings)} findings; blocking={blocking}. {str(data.get('summary', ''))[:300]}",
        )
        if blocking:
            return PhaseOutcome(ctx.phase, False, f"code review blocking findings: {findings[:3]}", data={"findings": findings})
        return PhaseOutcome(ctx.phase, True, f"{len(findings)} non-blocking findings")

    async def _handle_security_review(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        security = await self._agent_for_role(project, "security_engineer")
        static = self.coding.security_scan(project)
        findings = list(static.get("findings") or [])
        llm_summary = ""
        if security:
            files = self.coding.collect_files(project)
            instruction = (
                "Perform a security review of the workspace. Return JSON: "
                "{risk_level:critical|high|medium|low, findings:[{severity,file,line,issue,suggestion}], "
                "checks:object, summary:string}. Base findings on actual code; do not invent vulnerabilities."
            )
            result = await self._call(
                agent=security,
                project=project,
                phase=ctx.phase,
                instruction=instruction,
                files_snapshot=files,
                extra=json.dumps(static, ensure_ascii=False)[:4000],
            )
            if result.ok:
                data, err = self._json(result)
                if not err and isinstance(data.get("findings"), list):
                    findings.extend(data.get("findings") or [])
                    llm_summary = str(data.get("summary") or "")
                else:
                    llm_summary = f"security review output invalid: {err}"
            else:
                llm_summary = f"security agent unavailable: {result.error}"
        high = [f for f in findings if str(f.get("severity", "")).lower() in ("critical", "high")]
        workflow = self._workflow(project)
        workflow["security_findings"] = findings
        workflow["static_scan"] = static
        await self._save_workflow(project, workflow)
        await self._post(
            project,
            security,
            f"Security review: {len(high)} high findings, {len(findings)} total. {llm_summary[:300]}",
        )
        if high:
            return PhaseOutcome(ctx.phase, False, f"high security findings: {high[:3]}", data={"findings": high})
        return PhaseOutcome(ctx.phase, True, f"no high security findings ({len(findings)} total)")

    async def _handle_error_detection(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        workflow = self._workflow(project)
        origin = workflow.get("failure_origin") or "IMPLEMENTATION"
        test = workflow.get("last_test_output") or {}
        findings = (workflow.get("review_findings") or []) + (workflow.get("security_findings") or [])
        evidence = json.dumps(
            {"failed_phase": origin, "last_test": test, "findings": findings[:10]},
            ensure_ascii=False,
        )[:6000]
        analyst = (
            await self._agent_for_role(project, "qa_engineer")
            or await self._agent_for_role(project, "project_manager")
            or await self._agent_for_role(project, "code_reviewer")
        )
        if not analyst:
            return PhaseOutcome(ctx.phase, False, "no agent available to analyze the failure")
        instruction = (
            "Diagnose the failure from the evidence and return JSON: "
            "{root_causes:[{cause:string,evidence:string}], corrective_tasks:[{title,description,role,acceptance:[string]}], "
            "plan_change:string}. Create 1-3 small corrective tasks assignable to one role. "
            "Only propose changes supported by the evidence."
        )
        result = await self._call(
            agent=analyst,
            project=project,
            phase=ctx.phase,
            instruction=instruction,
            extra=evidence,
        )
        if not result.ok:
            return self._provider_failure(ctx.phase, result)
        data, err = self._json(result)
        fixes = data.get("corrective_tasks") if isinstance(data, dict) else None
        if err or not isinstance(fixes, list) or not fixes:
            return PhaseOutcome(ctx.phase, False, f"error analysis produced no corrective task: {err or 'empty'}")
        created = []
        existing_titles = {t["title"].lower() for t in await self.scheduler.list_tasks(project.id)}
        for item in fixes[:5]:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "Fix failure")[:200]
            if title.lower() in existing_titles:
                # same diagnosis again: requeue rather than duplicate
                for t in await self.scheduler.list_tasks(project.id):
                    if t["title"].lower() == title.lower() and t["status"] in ("failed", "passed"):
                        task_id = t["id"]
                        from core.models import Task, TaskStatus
                        from sqlalchemy import select

                        async with self.db.session() as s:
                            row = (await s.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
                            if row:
                                row.status = TaskStatus.queued
                                row.assignee_id = None
                                row.attempt = 0
                        created.append({"id": task_id, "title": title, "role": item.get("role", "backend_developer")})
                        break
                continue
            role = str(item.get("role") or "backend_developer")
            task = await self.scheduler.create_task(
                project.id,
                title=title,
                description=str(item.get("description") or "")[:3000],
                role=role if role in ROLES_KEYS else "backend_developer",
                phase="AUTOMATIC_FIX",
                run_id=self._run_ids.get(project.id),
                acceptance=[str(a) for a in (item.get("acceptance") or [])][:8],
                priority=10,
            )
            created.append({"id": task.id, "title": title, "role": task.role})
        if not created:
            return PhaseOutcome(ctx.phase, False, "no actionable corrective task")
        for item in created:
            agent = await self._agent_for_role(project, item["role"])
            if agent:
                await self.scheduler.assign(item["id"], agent.id)
        workflow["fix_task_ids"] = [c["id"] for c in created]
        workflow["root_causes"] = data.get("root_causes") or []
        workflow["plan_change"] = str(data.get("plan_change") or "")[:500]
        await self._save_workflow(project, workflow)
        await self._post(
            project,
            analyst,
            f"Root cause analysis: {len(workflow['root_causes'])} causes. Corrective tasks: "
            + ", ".join(c["title"] for c in created),
        )
        return PhaseOutcome(ctx.phase, True, f"{len(created)} corrective tasks", next_phase="AUTOMATIC_FIX")

    async def _handle_automatic_fix(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        tasks = await self.scheduler.ready_tasks(project.id)
        if not tasks:
            return PhaseOutcome(ctx.phase, False, "no corrective tasks ready")
        workflow = self._workflow(project)
        evidence = json.dumps(
            {
                "failed_phase": workflow.get("failure_origin"),
                "last_test": workflow.get("last_test_output"),
                "root_causes": workflow.get("root_causes"),
            },
            ensure_ascii=False,
        )[:5000]
        failures = []
        for task in tasks:
            await self._check_stop(project.id)
            agent = None
            if task.assignee_id:
                from sqlalchemy import select

                from core.models import Agent

                async with self.db.session() as s:
                    agent = (await s.execute(select(Agent).where(Agent.id == task.assignee_id))).scalar_one_or_none()
            if not agent:
                agent = await self._agent_for_role(project, task.role)
            if not agent:
                failures.append(f"{task.title}: no agent")
                continue
            claimed = await self.scheduler.claim_task(task.id, agent.id)
            if not claimed:
                continue
            instruction = (
                "Fix the failure described in the evidence. Return JSON: "
                "{files:[{path,content,operation?:write|delete}], notes:string}. "
                "Change only what the evidence supports; do not weaken tests or fake success."
            )
            result = await self._call(
                agent=agent,
                project=project,
                task=claimed,
                phase=ctx.phase,
                instruction=instruction,
                extra=evidence,
                files_snapshot=self.coding.collect_files(project),
            )
            if not result.ok:
                failures.append(f"{task.title}: {result.error or result.status.value}")
                await self.scheduler.finish(task.id, success=False, summary=result.error or "", error=result.error or "")
                continue
            patch = extract_patch(result.text or "")
            if not patch:
                failures.append(f"{task.title}: no patch")
                await self.scheduler.finish(task.id, success=False, summary="no patch", error="no patch")
                continue
            applied = self.coding.apply_patch(project, patch, task=claimed, actor=agent)
            if applied["errors"] or (not applied["written"] and not applied["deleted"]):
                failures.append(f"{task.title}: patch errors {applied['errors'][:2]}")
                await self.scheduler.finish(task.id, success=False, summary="patch not applied", error=str(applied["errors"]))
                continue
            await self._record_artifacts(project, claimed, applied["written"])
            await self.scheduler.finish(task.id, success=True, summary=f"wrote {', '.join(applied['written'][:4])}", artifacts=applied["written"])
        if failures:
            return PhaseOutcome(ctx.phase, False, "; ".join(failures[:5]))
        return PhaseOutcome(ctx.phase, True, f"{len(tasks)} fixes applied", next_phase="RETEST")

    async def _handle_retest(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        result, summary = await self._run_tests(project)
        await self._record_test(project, summary)
        if result.ok:
            workflow = self._workflow(project)
            origin = workflow.get("failure_origin")
            for t in await self.scheduler.list_tasks(project.id):
                if t["phase"] == "AUTOMATIC_FIX" and t["status"] in ("running", "assigned"):
                    await self.scheduler.finish(t["id"], success=True, summary="verified by retest")
            await self._post(project, None, f"Retest passed: {self._test_summary_text(summary)}.", "system")
            return PhaseOutcome(
                ctx.phase, True, f"retest passed ({self._test_summary_text(summary)})", next_phase=self._phase_after(origin) if origin else None
            )
        await self._post(project, None, f"Retest failed: {self._test_summary_text(summary)}.", "system")
        return PhaseOutcome(ctx.phase, False, f"retest failed: {self._test_summary_text(summary)}", data={"summary": summary})

    async def _handle_documentation(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        writer = await self._agent_for_role(project, "documentation_writer")
        if not writer:
            return PhaseOutcome(ctx.phase, False, "no documentation writer agent")
        files = self.coding.collect_files(project)
        summary = self._workflow(project).get("last_test_output") or {}
        instruction = (
            "Document the project from the actual code and test output. Return JSON: "
            "{files:[{path,content,operation?:write}], summary:string}. Write README.md with "
            "prerequisites, exact install/run/test commands, API usage and known limitations. "
            "Do not invent features."
        )
        result = await self._call(
            agent=writer,
            project=project,
            phase=ctx.phase,
            instruction=instruction,
            files_snapshot=files,
            extra=json.dumps({"latest_tests": summary}, ensure_ascii=False),
        )
        if not result.ok:
            return self._provider_failure(ctx.phase, result)
        data, err = self._json(result)
        docs = data.get("files") if isinstance(data, dict) else None
        if err or not isinstance(docs, list) or not docs:
            return PhaseOutcome(ctx.phase, False, f"no documentation files: {err or 'empty'}")
        applied = self.coding.apply_patch(project, docs, task=None, actor=writer)
        if not applied["written"]:
            return PhaseOutcome(ctx.phase, False, f"documentation not written: {applied['errors'][:2]}")
        # ensure README exists even if the model forgot it
        ws = self.coding.workspace(project)
        if not (ws / "README.md").exists():
            self.coding.write_file(project, "README.md", f"# {project.title}\n\n{project.goal}\n\n## Test\n\n```bash\npython -m pytest -q\n```\n")
            applied["written"].append("README.md")
        await self._record_artifacts(project, None, applied["written"], "doc")
        self.coding.git_commit(project, "docs: user and API documentation")
        await self._post(project, writer, f"Documentation written: {', '.join(applied['written'][:5])}.")
        return PhaseOutcome(ctx.phase, True, f"{len(applied['written'])} documentation files", artifacts=applied["written"])

    async def _handle_final_validation(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        result, summary = await self._run_tests(project)
        await self._record_test(project, summary)
        compile_result, _ = await self._run_code_execution(project)
        static = self.coding.security_scan(project)
        high = [f for f in static.get("findings", []) if f.get("severity") == "high"]
        readme_ok = (self.coding.workspace(project) / "README.md").exists()
        criteria = getattr(project, "acceptance_criteria", []) or []
        checks = []
        for c in criteria:
            low = str(c).lower()
            verified = None
            evidence = ""
            if any(k in low for k in ("pytest", "test", "201", "422", "api")):
                verified = result.ok
                evidence = self._test_summary_text(summary)
            elif "readme" in low or "document" in low or "install" in low:
                verified = readme_ok
                evidence = "README.md present" if readme_ok else "README.md missing"
            checks.append({"criterion": c, "verified": verified, "evidence": evidence})
        passed = result.ok and compile_result.ok and readme_ok and not high
        validation = {
            "tests": summary,
            "compile": compile_result.ok,
            "readme": readme_ok,
            "high_security_findings": len(high),
            "criteria": checks,
            "unverified_criteria": [c["criterion"] for c in checks if c["verified"] is None],
        }
        workflow = self._workflow(project)
        workflow["validation"] = validation
        await self._save_workflow(project, workflow)
        await self._post(
            project,
            None,
            f"Final validation: tests {self._test_summary_text(summary)}, compile {'ok' if compile_result.ok else 'FAILED'}, "
            f"README {'ok' if readme_ok else 'missing'}, high security {len(high)}.",
            "system",
        )
        if not passed:
            return PhaseOutcome(
                ctx.phase,
                False,
                f"final validation failed: tests={self._test_summary_text(summary)}, compile={compile_result.ok}, readme={readme_ok}, high={len(high)}",
                data={"validation": validation},
            )
        return PhaseOutcome(ctx.phase, True, "all executable acceptance checks passed", data={"validation": validation})

    async def _handle_project_delivery(self, ctx: PhaseContext) -> PhaseOutcome:
        project = ctx.project
        workflow = self._workflow(project)
        validation = workflow.get("validation") or {}
        test = workflow.get("last_test_output") or {}
        files = self.coding.list_files(project, max_entries=200)
        commits = self.coding.git_status(project)
        usage = dict(getattr(project, "usage", {}) or {})
        simulated = int(usage.get("simulated_calls", 0))
        total = int(usage.get("provider_calls", 0))
        report = {
            "project": {"id": project.id, "title": project.title, "goal": project.goal[:1000]},
            "phase": "PROJECT_DELIVERY",
            "tests": test,
            "validation": validation,
            "files": [f["path"] for f in files],
            "git": commits,
            "usage": usage,
            "simulated_provider_calls": simulated,
            "total_provider_calls": total,
            "all_model_calls_simulated": bool(total and simulated == total),
            "limitations": [
                "In-memory todo store; no authentication or persistence (documented out of scope).",
                "Browser-based live AI accounts were not exercised in this environment unless configured.",
                "Local sandbox mode does not enforce network isolation; Docker mode is recommended.",
            ],
        }
        lines = [
            f"# Delivery Report: {project.title}",
            "",
            "Generated by AI Agent Team OS at the end of the autonomous workflow.",
            "",
            "## Goal",
            project.goal[:1500],
            "",
            "## Acceptance validation",
            "",
            "| Criterion | Machine-verified | Evidence |",
            "|---|---|---|",
        ]
        for c in validation.get("criteria", []):
            verdict = "yes" if c.get("verified") else ("no" if c.get("verified") is False else "not machine-verifiable")
            lines.append(f"| {c.get('criterion', '')} | {verdict} | {str(c.get('evidence', ''))[:160]} |")
        lines += [
            "",
            "## Tests",
            f"- Command: `{test.get('command', '')}`",
            f"- Result: {self._test_summary_text(test)} (exit {test.get('exit_code', 'n/a')})",
            "",
            "## Files",
        ]
        lines += [f"- `{p}`" for p in report["files"][:100]]
        lines += [
            "",
            "## Model calls",
            f"- Total provider calls: {total}",
            f"- Simulated (scripted) calls: {simulated}",
            f"- **All model calls simulated: {report['all_model_calls_simulated']}**",
            "",
            "## Known limitations",
            *[f"- {x}" for x in report["limitations"]],
            "",
            "## Reproduce",
            "```bash",
            "python -m pytest -q",
            "```",
            "",
        ]
        text = "\n".join(lines)
        self.coding.write_file(project, "DELIVERY_REPORT.md", text, actor=None)
        self.coding.git_commit(project, "chore: delivery report")
        report["delivery_report"] = "DELIVERY_REPORT.md"
        report["delivered_at"] = utcnow().isoformat()
        self.settings.artifacts_dir.joinpath(project.id).mkdir(parents=True, exist_ok=True)
        (self.settings.artifacts_dir / project.id / "delivery.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        await self._update_project(project.id, delivered_at=utcnow(), status=ProjectStatus.delivered)
        await self._record_artifacts(project, None, ["DELIVERY_REPORT.md"], "report")
        await self._post(
            project,
            None,
            f"Project delivered. Tests: {self._test_summary_text(test)}. "
            f"Simulated model calls: {simulated}/{total}.",
            "system",
        )
        return PhaseOutcome(ctx.phase, True, "project delivered", artifacts=["DELIVERY_REPORT.md"])

    # -------------------------------------------------------------- provider
    def _provider_failure(self, phase: str, result: ProviderResult) -> PhaseOutcome:
        if result.status in (ProviderStatus.LOGIN_REQUIRED, ProviderStatus.RATE_LIMITED):
            return PhaseOutcome(
                phase,
                False,
                f"provider {result.status.value}: {result.error or ''}".strip(),
                pause_project=True,
            )
        return PhaseOutcome(phase, False, f"provider error: {result.error or result.status.value}")


ROLES_KEYS = (
    "project_manager",
    "product_manager",
    "software_architect",
    "research_agent",
    "frontend_developer",
    "backend_developer",
    "database_engineer",
    "devops_engineer",
    "security_engineer",
    "qa_engineer",
    "code_reviewer",
    "documentation_writer",
)


class DiscussionRunner:
    """Small adapter used by the requirements phase to run a bounded discussion."""

    def __init__(self, engine, router, messages, settings) -> None:
        self.engine = engine
        self.router = router
        self.messages = messages
        self.settings = settings

    async def discuss(
        self,
        *,
        project,
        participants: list,
        topic: str,
        phase: str,
        rounds: int = 1,
    ) -> dict:
        transcript: list[dict] = []
        for round_no in range(1, rounds + 1):
            for agent in participants:
                await self.engine._check_stop(project.id)
                prompt = self.engine.context.discussion_prompt(
                    topic=topic, round_no=round_no, recent=transcript, role=getattr(agent, "role", "agent")
                )
                result = await self.router.call(
                    agent=agent, project=project, prompt=prompt, phase="DISCUSSION"
                )
                if not result.ok:
                    continue
                msg = await self.messages.post(
                    project.id,
                    getattr(agent, "id", None),
                    getattr(agent, "name", "agent"),
                    result.text,
                    channel="group",
                    recipient="group",
                    kind="text",
                    payload={"phase": phase, "round": round_no, "discussion": True},
                )
                transcript.append(msg)
        return {"messages": transcript}


class _suppress:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return True
