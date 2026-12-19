# Sample project: Todo API

Use this goal in the UI or API:

> Build a small FastAPI todo REST API with create and list endpoints, input
> validation and pytest coverage. Deliver a README and passing tests.

## What the scripted demo produces

- `app/main.py` — FastAPI app with `POST /todos`, `GET /todos`, `GET /todos/{id}`.
- `tests/test_main.py` — TestClient tests for 201 creation, listing and 422
  validation.
- `README.md`, `docs/API.md` — install/run/test and API usage.
- `DELIVERY_REPORT.md` — actual test counts, files, git status, simulated-call
  disclosure.

## Real error and fix

The scripted backend response initially returns HTTP 200 instead of 201 and
allows an empty title. The real pytest run fails two tests. The workflow detects
the failure, creates a corrective task, applies the fix, and retests 3/3 green.

## Run

```bash
aitos demo
# or
python scripts/smoke_demo.py
```

This sample is intentionally small; it demonstrates the loop, not model quality.
