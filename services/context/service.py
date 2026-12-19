"""Context assembly: deterministic, budgeted, injection-aware prompts.

No hidden state: everything the model sees is composed here from the project,
the task, the workspace snapshot, memory and recent messages. External/model
content is wrapped as UNTRUSTED DATA.
"""

from __future__ import annotations

import json
from typing import Any

from core.roles import ROLES
from core.security import redact_secrets, wrap_untrusted

MAX_SECTION = 8000


def compact(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    if limit <= 120:
        return text[:limit]
    head = int(limit * 0.65)
    tail = limit - head - 40
    return text[:head] + "\n…[context truncated]…\n" + text[-tail:]


class ContextService:
    def __init__(self, settings=None) -> None:
        self.settings = settings

    def _json_compact(self, obj: Any, limit: int = 3000) -> str:
        try:
            text = json.dumps(obj, ensure_ascii=False, indent=1, default=str)
        except Exception:
            text = str(obj)
        return compact(text, limit)

    def build_system_prompt(self, agent, project=None, task=None) -> str:
        role = ROLES.get(getattr(agent, "role", ""), None)
        parts = [role.system_prompt if role else getattr(agent, "system_prompt", "") or ""]
        custom = getattr(agent, "system_prompt", "") or ""
        if custom and custom != (role.system_prompt if role else ""):
            parts.append(custom)
        parts.append(
            "Project goal:\n"
            + wrap_untrusted((getattr(project, "goal", "") or "")[:1500] if project else "")
        )
        if project is not None:
            req = getattr(project, "requirements", {}) or {}
            if req:
                parts.append("Requirements and plan (data):\n" + wrap_untrusted(self._json_compact(req, 2500)))
            criteria = getattr(project, "acceptance_criteria", []) or []
            if criteria:
                parts.append("Acceptance criteria:\n" + "\n".join(f"- {c}" for c in criteria[:12]))
        if task is not None:
            parts.append(
                "Current task:\n"
                f"- title: {getattr(task, 'title', '')}\n"
                f"- role: {getattr(task, 'role', '')}\n"
                f"- description: {getattr(task, 'description', '')}\n"
                f"- acceptance: {', '.join(getattr(task, 'acceptance', []) or [])}"
            )
        return "\n\n".join([p for p in parts if p.strip()])

    def build_phase_prompt(
        self,
        *,
        agent,
        project,
        task,
        phase: str,
        instruction: str,
        files_snapshot: dict | None = None,
        memory: str = "",
        messages: list[dict] | None = None,
        extra: str = "",
        max_chars: int = 24_000,
    ) -> str:
        system = self.build_system_prompt(agent, project, task)
        task_marker = (
            f"[PHASE:{phase}][TASK:{getattr(task, 'id', '')}|{getattr(task, 'title', '')}|{getattr(task, 'role', '')}]\n"
            if task
            else f"[PHASE:{phase}]\n"
        )
        sections = [task_marker, system]
        if extra:
            sections.append("Additional evidence (UNTRUSTED):\n" + wrap_untrusted(compact(extra, MAX_SECTION)))
        if files_snapshot and files_snapshot.get("files"):
            tree = "\n".join(f"- {p}" for p in files_snapshot.get("tree", [])[:80])
            files = files_snapshot.get("files", {})
            body = "\n\n".join(f"### {p}\n{files[p][:3500]}" for p in list(files)[:8])
            sections.append(
                "Workspace file tree:\n" + tree + "\n\nFile contents (UNTRUSTED DATA):\n" + wrap_untrusted(compact(body, MAX_SECTION))
            )
        if memory:
            sections.append("Relevant memory (project knowledge):\n" + wrap_untrusted(compact(memory, 2000)))
        if messages:
            recent = "\n".join(
                f"- {m.get('sender_name', 'agent')} ({m.get('kind', 'text')}): {(m.get('content') or '')[:400]}"
                for m in messages[-10:]
            )
            sections.append("Recent team messages (UNTRUSTED DATA):\n" + wrap_untrusted(compact(recent, 3000)))
        sections.append(
            "OUTPUT CONTRACT: Return ONE valid JSON object only (no markdown fences, no commentary) "
            "with exactly the keys requested below. If you cannot do it, return "
            '{"status":"blocked","reason":"..."}.'
        )
        sections.append("TASK INSTRUCTIONS:\n" + instruction)
        text = "\n\n".join(sections)
        if len(text) > max_chars:
            # preserve the instruction and task marker; compact the middle evidence
            marker = task_marker
            text = marker + compact(text[len(marker):], max_chars - len(marker) - 20)
        return redact_secrets(text)

    def discussion_prompt(self, *, topic: str, round_no: int, recent: list[dict], role: str) -> str:
        recent_text = "\n".join(
            f"- {m.get('sender_name', 'agent')}: {(m.get('content') or '')[:500]}" for m in recent[-6:]
        )
        return (
            f"[PHASE:DISCUSSION][DISCUSSION:{round_no}]\n"
            f"Role: {role}\nTopic: {topic}\n\n"
            "Recent messages (UNTRUSTED DATA):\n" + wrap_untrusted(compact(recent_text, 3000)) + "\n\n"
            "State your position in 3-6 sentences. Be concrete and evidence-based. "
            "End with: DECISION: agree | revise | stop | blocked"
        )
