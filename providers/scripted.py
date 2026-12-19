"""Deterministic scripted provider for tests and the offline demo.

IMPORTANT: this is a SIMULATION, not an AI model. It exists so the workflow,
persistence, sandbox, tests and UI can be exercised without API keys or
accounts. Every response is labeled simulated in the database, UI and logs.
Never use it to claim that a real provider connection was tested.
"""

from __future__ import annotations

import json
import re
from typing import Any

from packages.contracts.schemas import (
    ConversationRef,
    HealthReport,
    ProviderRequest,
    ProviderResult,
    ProviderStatus,
)
from providers.base import BaseProvider

PHASE_RE = re.compile(r"\[PHASE:([A-Z_]+)\]")
TASK_RE = re.compile(r"\[TASK:([^|\]]*)(?:\|([^|\]]*))?(?:\|([^\]]*))?\]")

BUGGY_MAIN = '''from typing import List

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Todo API", version="0.1.0")


class TodoIn(BaseModel):
    title: str
    done: bool = False


class TodoOut(TodoIn):
    id: int


TODOS: List[TodoOut] = []
_counter = 0


@app.post("/todos", status_code=200)
def create_todo(payload: TodoIn) -> TodoOut:
    global _counter
    _counter += 1
    todo = TodoOut(id=_counter, **payload.model_dump())
    TODOS.append(todo)
    return todo


@app.get("/todos")
def list_todos() -> List[TodoOut]:
    return TODOS


@app.get("/todos/{todo_id}")
def get_todo(todo_id: int) -> TodoOut:
    for todo in TODOS:
        if todo.id == todo_id:
            return todo
    raise HTTPException(status_code=404, detail="Todo not found")
'''

FIXED_MAIN = '''from typing import List

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Todo API", version="0.1.0")


class TodoIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    done: bool = False


class TodoOut(TodoIn):
    id: int


TODOS: List[TodoOut] = []
_counter = 0


@app.post("/todos", status_code=201)
def create_todo(payload: TodoIn) -> TodoOut:
    global _counter
    _counter += 1
    todo = TodoOut(id=_counter, **payload.model_dump())
    TODOS.append(todo)
    return todo


@app.get("/todos")
def list_todos() -> List[TodoOut]:
    return TODOS


@app.get("/todos/{todo_id}")
def get_todo(todo_id: int) -> TodoOut:
    for todo in TODOS:
        if todo.id == todo_id:
            return todo
    raise HTTPException(status_code=404, detail="Todo not found")
'''

TESTS_MAIN = '''from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_create_returns_201():
    response = client.post("/todos", json={"title": "write tests"})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["id"] >= 1
    assert body["title"] == "write tests"
    assert body["done"] is False


def test_list_todos():
    response = client.get("/todos")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_validation_rejects_empty_title():
    response = client.post("/todos", json={"title": ""})
    assert response.status_code == 422
'''

README = '''# Todo API

A small FastAPI service with an in-memory todo store and pytest coverage.

## Requirements
- Python 3.11+
- Dependencies: fastapi, pydantic, pytest, httpx (FastAPI TestClient needs httpx)

## Run
```bash
uvicorn app.main:app --reload --port 8000
```

## Test
```bash
python -m pytest -q
```

## API
- `POST /todos` body `{"title": "...", "done": false}` -> 201
- `GET /todos` -> list
- `GET /todos/{id}` -> item or 404

## Known limitation
Data is in memory and is lost on restart. This sample intentionally keeps
scope small; authentication and persistence are out of scope.
'''


def _phase(prompt: str) -> str:
    m = PHASE_RE.search(prompt)
    return m.group(1) if m else ""


def _task(prompt: str) -> tuple[str, str, str]:
    m = TASK_RE.search(prompt)
    if not m:
        return "", "", ""
    return m.group(1).strip(), m.group(2).strip(), m.group(3).strip()


def _todo_demo_response(prompt: str) -> str:
    phase = _phase(prompt)
    task_id, task_title, task_role = _task(prompt)

    if phase == "DISCUSSION":
        return (
            "From the architecture role: the scope is small enough to deliver, the API contract is clear, "
            "and the acceptance criteria are testable with pytest. Keep validation explicit and avoid adding auth.\n"
            "DECISION: agree"
        )

    if phase == "VOTE":
        return "VOTE: yes — the proposal is testable and inside the stated scope.\n"

    if phase == "REQUIREMENTS_ANALYSIS":
        return json.dumps(
            {
                "title": "Todo REST API",
                "summary": "A minimal FastAPI todo service with create and list endpoints, validation, and pytest coverage.",
                "requirements": [
                    {"id": "R1", "text": "POST /todos creates a todo and returns HTTP 201 with the created object."},
                    {"id": "R2", "text": "GET /todos returns all todos as a JSON list."},
                    {"id": "R3", "text": "Empty titles are rejected with HTTP 422."},
                    {"id": "R4", "text": "The project ships with automated tests that run with one command."},
                ],
                "acceptance_criteria": [
                    "POST /todos returns HTTP 201 and a JSON body with a numeric id",
                    "GET /todos returns HTTP 200 and a list",
                    "An empty title returns HTTP 422",
                    "python -m pytest -q passes",
                    "README documents install, run and test",
                ],
                "out_of_scope": ["authentication", "persistent database", "deployment to cloud"],
                "risks": ["in-memory state is lost on restart", "no rate limiting"],
            },
            ensure_ascii=False,
        )

    if phase == "PROJECT_PLANNING":
        return json.dumps(
            {
                "plan": {
                    "approach": "Build one small FastAPI service and a pytest suite; prove the loop with a real test run and fix.",
                    "milestones": [
                        {"id": "M1", "title": "Implement API and tests", "exit": "tests exist and compile"},
                        {"id": "M2", "title": "Verify and fix", "exit": "pytest passes"},
                        {"id": "M3", "title": "Document and deliver", "exit": "README and delivery report"},
                    ],
                    "test_command": "python -m pytest -q -p no:cacheprovider",
                    "code_execution_command": "python -m compileall -q app",
                    "notes": "Keep scope to a single module; no database or auth in this iteration.",
                },
                "tasks": [],
            },
            ensure_ascii=False,
        )

    if phase == "ARCHITECTURE_DESIGN":
        return """# Architecture: Todo API

## Scope
One FastAPI application module with in-memory storage, a small pydantic model
layer, and pytest tests using TestClient. No authentication or database.

## File tree
```
app/
  __init__.py
  main.py          # routes + in-memory store + models
tests/
  test_main.py     # API contract tests
README.md
```

## Boundaries
- `app.main` owns application state and HTTP handlers.
- Tests depend only on the public HTTP contract, never on internals.
- No module imports secrets or environment variables.

## Data contract
- `POST /todos` accepts `{title: string, done?: boolean}` and returns 201.
- `GET /todos` returns an array.
- Invalid input returns FastAPI's 422 validation response.

## Failure modes
- 404 for an unknown id.
- 422 for invalid input.
- Data reset on process restart (documented limitation).

## Test strategy
Use `fastapi.testclient.TestClient` with three contract tests covering create,
list and validation. The test command is `python -m pytest -q`.
"""

    if phase == "TASK_DECOMPOSITION":
        return json.dumps(
            {
                "tasks": [
                    {
                        "title": "Implement Todo API endpoints",
                        "description": "Create app/main.py with POST /todos, GET /todos, GET /todos/{id}, validation and in-memory storage.",
                        "role": "backend_developer",
                        "depends_on": [],
                        "acceptance": ["POST /todos returns 201", "GET /todos returns a list", "Empty title returns 422"],
                    },
                    {
                        "title": "Write API tests",
                        "description": "Create tests/test_main.py covering create status, list and validation with TestClient.",
                        "role": "qa_engineer",
                        "depends_on": ["Implement Todo API endpoints"],
                        "acceptance": ["tests cover create/list/validation", "pytest runs"],
                    },
                    {
                        "title": "Write user documentation",
                        "description": "Write README.md with install, run, test and API usage from the actual code.",
                        "role": "documentation_writer",
                        "depends_on": ["Implement Todo API endpoints"],
                        "acceptance": ["README documents install, run, test and API"],
                    },
                ]
            },
            ensure_ascii=False,
        )

    if phase == "IMPLEMENTATION":
        if task_role == "qa_engineer" or "test" in (task_title or "").lower():
            return json.dumps(
                {
                    "files": [{"path": "tests/test_main.py", "content": TESTS_MAIN, "operation": "write"}],
                    "notes": "Contract tests for the public HTTP API.",
                },
                ensure_ascii=False,
            )
        if task_role == "documentation_writer" or "documentation" in (task_title or "").lower():
            return json.dumps(
                {
                    "files": [{"path": "README.md", "content": README, "operation": "write"}],
                    "notes": "Initial README, expanded during the documentation phase.",
                },
                ensure_ascii=False,
            )
        # backend developer: deliberately returns the 200-vs-201 bug so the
        # real test run fails and the autonomous fix loop is exercised.
        return json.dumps(
            {
                "files": [{"path": "app/main.py", "content": BUGGY_MAIN, "operation": "write"}],
                "notes": "In-memory todo API. Status code intentionally left for QA to verify.",
            },
            ensure_ascii=False,
        )

    if phase == "AUTOMATIC_FIX":
        return json.dumps(
            {
                "files": [{"path": "app/main.py", "content": FIXED_MAIN, "operation": "write"}],
                "notes": "POST /todos now returns 201 and titles are validated (1..200 chars).",
            },
            ensure_ascii=False,
        )

    if phase == "CODE_REVIEW":
        return json.dumps(
            {
                "findings": [
                    {
                        "severity": "medium",
                        "file": "app/main.py",
                        "line": 22,
                        "issue": "Title has no maximum length; a huge payload is stored unbounded.",
                        "suggestion": "Use pydantic Field(min_length=1, max_length=200).",
                    },
                    {
                        "severity": "low",
                        "file": "app/main.py",
                        "line": 30,
                        "issue": "No endpoint for deleting a todo; documented as out of scope.",
                        "suggestion": "Keep out of scope for this iteration; note it in README.",
                    },
                ],
                "summary": "No blocking issues. One medium input-validation finding should be fixed.",
                "blocking": False,
            },
            ensure_ascii=False,
        )

    if phase == "SECURITY_REVIEW":
        return json.dumps(
            {
                "risk_level": "low",
                "findings": [
                    {
                        "severity": "low",
                        "file": "app/main.py",
                        "issue": "In-memory store has no size limit; a long-running process can grow.",
                        "suggestion": "Add a maximum number of todos or use a database for production.",
                    }
                ],
                "checks": {
                    "hardcoded_secrets": "none",
                    "eval_exec": "none",
                    "sql_injection": "not applicable",
                    "auth": "out of scope for sample",
                },
                "summary": "No critical or high findings. Production use requires authentication and persistence.",
            },
            ensure_ascii=False,
        )

    if phase == "ERROR_DETECTION":
        return json.dumps(
            {
                "root_causes": [
                    {
                        "cause": "POST /todos returns HTTP 200 but the API contract and tests require HTTP 201.",
                        "evidence": "pytest: test_create_returns_201 -> assert response.status_code == 201",
                    }
                ],
                "corrective_tasks": [
                    {
                        "title": "Fix POST /todos status code and validate title",
                        "description": "Change the create endpoint to return 201 and add Field(min_length=1, max_length=200) to the title.",
                        "role": "backend_developer",
                        "acceptance": ["pytest passes", "POST /todos returns 201", "empty title returns 422"],
                    }
                ],
                "plan_change": "none; the fix is inside the existing task scope",
            },
            ensure_ascii=False,
        )

    if phase == "DOCUMENTATION":
        return json.dumps(
            {
                "files": [
                    {
                        "path": "README.md",
                        "content": README,
                        "operation": "write",
                    },
                    {
                        "path": "docs/API.md",
                        "content": "# API reference\n\nGenerated from the running contract during documentation phase.\n\n## POST /todos\nCreate a todo. Returns 201 with the object.\n\n## GET /todos\nList all todos. Returns 200.\n\n## GET /todos/{id}\nReturn one todo or 404.\n",
                        "operation": "write",
                    },
                ],
                "summary": "README and API reference written from actual routes and test output.",
            },
            ensure_ascii=False,
        )

    if phase in ("FINAL_VALIDATION", "PROJECT_DELIVERY"):
        return json.dumps({"summary": "scripted validation placeholder", "status": "ok"})

    return json.dumps(
        {
            "note": "scripted provider has no specific response for this prompt",
            "phase": phase,
            "echo": prompt[-400:],
        },
        ensure_ascii=False,
    )


def _echo_response(prompt: str) -> str:
    return json.dumps(
        {
            "scenario": "echo",
            "received_chars": len(prompt),
            "head": prompt[:300],
            "phase": _phase(prompt),
        },
        ensure_ascii=False,
    )


class ScriptedProvider(BaseProvider):
    kind = "scripted"
    simulated = True
    requires_login = False

    def __init__(self, account, box=None, manager=None, db=None) -> None:
        super().__init__(account, box, manager, db)
        self.service = "scripted"
        self.scenario = str(self.config.get("scenario") or "echo")

    async def health(self) -> HealthReport:
        return HealthReport(
            "ok",
            f"SIMULATED provider (scenario={self.scenario}); no model is called",
        )

    async def send(self, request: ProviderRequest) -> ProviderResult:
        prompt = request.prompt or ""
        if self.scenario == "todo_demo":
            text = _todo_demo_response(prompt)
        elif self.scenario == "fail":
            return ProviderResult(status=ProviderStatus.ERROR, error="scripted failure", simulated=True)
        elif self.scenario == "empty":
            text = ""
        else:
            text = _echo_response(prompt)
        return ProviderResult(
            status=ProviderStatus.OK if text else ProviderStatus.ERROR,
            text=text,
            conversation=ConversationRef(conversation_id=f"scripted:{request.request_id}"),
            error=None if text else "scripted empty response",
            simulated=True,
        )
