"""Evaluation runner over the provider router (real accounts, honest labels)."""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass
from types import SimpleNamespace
from typing import Any

from packages.shared.utils import new_id, parse_json_block, utcnow


@dataclass(frozen=True)
class EvalCase:
    name: str
    prompt: str
    expect_contains: tuple[str, ...] = ()
    expect_json_keys: tuple[str, ...] = ()
    expect_regex: str = ""
    description: str = ""


@dataclass(frozen=True)
class Suite:
    key: str
    label: str
    description: str
    cases: tuple[EvalCase, ...]


SUITES: dict[str, Suite] = {
    "smoke": Suite(
        key="smoke",
        label="Smoke (live or local models)",
        description="Two tiny instruction-following checks; useful as the first live test of a real key.",
        cases=(
            EvalCase(
                name="exact_reply",
                prompt="Reply with exactly this text and nothing else: AITOS_OK",
                expect_contains=("AITOS_OK",),
                description="checks that a minimal instruction is followed",
            ),
            EvalCase(
                name="pong",
                prompt="Return the single word PONG.",
                expect_contains=("PONG",),
                description="checks a second trivial completion (case-insensitive)",
            ),
        ),
    ),
    "echo": Suite(
        key="echo",
        label="Echo (simulated provider)",
        description="Checks the scripted/echo provider returns structured JSON; labeled simulated.",
        cases=(
            EvalCase(
                name="echo_json",
                prompt="[PHASE:VOTE] ping",
                expect_contains=("echo",),
                expect_json_keys=("scenario", "phase"),
                description="echo provider returns scenario/phase/head",
            ),
            EvalCase(
                name="echo_phase_tag",
                prompt="[PHASE:VOTE] then [PHASE:CODE_REVIEW] ping",
                expect_contains=("VOTE", "CODE_REVIEW"),
                description="phase tags are echoed back in the head",
            ),
        ),
    ),
    "contract": Suite(
        key="contract",
        label="Phase output contract (real models)",
        description="The same JSON contracts the workflow engine parses; run against a real model before trusting automation.",
        cases=(
            EvalCase(
                name="requirements_json",
                prompt=(
                    "[PHASE:REQUIREMENTS_ANALYSIS] Analyze this goal: build a small todo API. "
                    "Return JSON with keys: title (string), summary (string), "
                    "requirements (array of {id,text}), acceptance_criteria (array of strings)."
                ),
                expect_contains=("requirements",),
                expect_json_keys=("requirements", "acceptance_criteria"),
                description="same contract as core.workflows.engine._handle_requirements",
            ),
            EvalCase(
                name="tasks_json",
                prompt=(
                    "[PHASE:TASK_DECOMPOSITION] Return JSON with key tasks: an array of "
                    "{title, description, role, depends_on, acceptance}."
                ),
                expect_contains=("tasks",),
                expect_json_keys=("tasks",),
                description="same contract as _handle_decomposition",
            ),
            EvalCase(
                name="vote_json",
                prompt=(
                    "[PHASE:VOTE] Does the plan look complete? Return JSON with keys: "
                    "verdict ('yes' or 'no') and reason (string)."
                ),
                expect_contains=("verdict",),
                expect_json_keys=("verdict",),
                description="same contract as the review vote",
            ),
        ),
    ),
}


def suites_view() -> list[dict]:
    return [
        {
            "key": s.key,
            "label": s.label,
            "description": s.description,
            "cases": [asdict(c) for c in s.cases],
        }
        for s in SUITES.values()
    ]


def _case_result(case: EvalCase, result: Any, elapsed_ms: int) -> dict:
    text = (getattr(result, "text", "") or "").strip()
    status = getattr(getattr(result, "status", None), "value", "") or str(getattr(result, "status", ""))
    error = getattr(result, "error", None) or ""
    reason = ""
    passed = bool(getattr(result, "ok", False)) and bool(text)
    if not passed:
        reason = f"provider {status or 'error'}: {error[:160]}" if error else f"empty {status or 'result'}"
    if passed:
        low = text.casefold()
        missing = [t for t in case.expect_contains if t.casefold() not in low]
        if missing:
            passed = False
            reason = f"missing expected text: {missing}"
    if passed and (case.expect_json_keys or case.expect_regex):
        data = parse_json_block(text)
        if case.expect_json_keys and not isinstance(data, dict):
            passed = False
            reason = "response is not a JSON object"
        elif isinstance(data, dict):
            keys = [k for k in case.expect_json_keys if k not in data]
            if keys:
                passed = False
                reason = f"missing JSON keys: {keys}"
    if passed and case.expect_regex:
        try:
            if not re.search(case.expect_regex, text, re.IGNORECASE):
                passed = False
                reason = f"regex not matched: {case.expect_regex}"
        except re.error as exc:
            passed = False
            reason = f"invalid regex in case: {exc}"
    return {
        "name": case.name,
        "passed": passed,
        "reason": reason or "ok",
        "status": status,
        "simulated": bool(getattr(result, "simulated", False)),
        "duration_ms": int(getattr(result, "duration_ms", 0) or elapsed_ms),
        "response_chars": len(text),
        "text_head": text[:240],
    }


class EvaluationService:
    def __init__(self, db, router, settings=None, bus=None) -> None:
        self.db = db
        self.router = router
        self.settings = settings
        self.bus = bus

    @staticmethod
    def suites() -> list[dict]:
        return suites_view()

    async def run(self, *, account_id: str, suite: str, max_cases: int | None = None) -> dict:
        from sqlalchemy import select

        from core.models import EvaluationRun, ProviderAccount

        chosen = SUITES.get(suite)
        if not chosen:
            raise ValueError(f"unknown suite '{suite}'; choose one of {sorted(SUITES)}")
        cases = list(chosen.cases)
        if max_cases:
            cases = cases[: max(1, int(max_cases))]
        async with self.db.session() as s:
            account = (
                await s.execute(select(ProviderAccount).where(ProviderAccount.id == account_id))
            ).scalar_one_or_none()
            if not account:
                raise ValueError("provider account not found")
            service = account.service
        run_id = f"eval:{account_id}:{utcnow().strftime('%Y%m%d%H%M%S%f')}"
        agent = SimpleNamespace(
            id=f"eval-agent:{account_id}",
            name="evaluator",
            role="qa_engineer",
            account_id=account_id,
            model="",
        )
        project = SimpleNamespace(
            id=run_id,
            created_at=utcnow(),
            usage={},
            budget={},
            status="running",
            team_id=None,
        )
        started = time.monotonic()
        results: list[dict] = []
        for case in cases:
            t0 = time.monotonic()
            try:
                result = await self.router.call(
                    agent=agent,
                    project=project,
                    prompt=case.prompt,
                    phase="EVALUATION",
                )
            except Exception as exc:  # budget/permission failures are part of the measurement
                result = SimpleNamespace(
                    status=SimpleNamespace(value="error"),
                    text="",
                    error=f"{type(exc).__name__}: {str(exc)[:160]}",
                    simulated=False,
                    duration_ms=0,
                    ok=False,
                )
            results.append(_case_result(case, result, int((time.monotonic() - t0) * 1000)))
        duration_ms = int((time.monotonic() - started) * 1000)
        passed = sum(1 for r in results if r["passed"])
        simulated = any(r["simulated"] for r in results)
        row = EvaluationRun(
            id=new_id("eval"),
            account_id=account_id,
            service=service,
            suite=suite,
            trace_key=project.id,
            total=len(results),
            passed=passed,
            failed=len(results) - passed,
            simulated=simulated,
            duration_ms=duration_ms,
            results=results,
        )
        async with self.db.session() as s:
            s.add(row)
            run_dict = _serialize(row)
        if self.bus:
            await self.bus.publish(
                "evaluation.finished",
                run_id=row.id,
                account_id=account_id,
                suite=suite,
                passed=passed,
                total=len(results),
                simulated=simulated,
            )
        return run_dict

    async def list_runs(self, limit: int = 50) -> list[dict]:
        from sqlalchemy import select

        from core.models import EvaluationRun

        async with self.db.session() as s:
            rows = (
                await s.execute(
                    select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(max(1, min(200, limit)))
                )
            ).scalars().all()
            return [_serialize(r) for r in rows]

    async def get_run(self, run_id: str) -> dict | None:
        from sqlalchemy import select

        from core.models import EvaluationRun

        async with self.db.session() as s:
            row = (await s.execute(select(EvaluationRun).where(EvaluationRun.id == run_id))).scalar_one_or_none()
            return _serialize(row) if row else None


def _serialize(row: Any) -> dict:
    return {
        "id": row.id,
        "trace_key": row.trace_key,  # provider calls of this run are stored under this key
        "account_id": row.account_id,
        "service": row.service,
        "suite": row.suite,
        "total": row.total,
        "passed": row.passed,
        "failed": row.failed,
        "simulated": bool(row.simulated),
        "duration_ms": row.duration_ms,
        "results": list(row.results or []),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
