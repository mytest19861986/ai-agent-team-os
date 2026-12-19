# Documentation index

- `architecture.md` — as-built architecture and boundaries.
- `security.md` — threat model, controls, known gaps.
- `providers.md` — adapter configuration and live-verification status.
- `runbook.md` — install, backup, recovery, emergency stop, troubleshooting.
- `TEST_REPORT.md` — real vs simulated results, acceptance status.
- `phase0-research.md` — reference repositories, licenses and decisions.
- `research.py` — machine-readable research trace.
- `adr/` — architecture decision records:
  1. monorepo boundaries
  2. orchestration without mandatory LangGraph
  3. provider adapter layer
  4. local/Docker sandbox
  5. memory/context trade-offs
  6. security model
  7. license decisions
  8. extended services (evaluation, traces, backup, channels, voice, LangGraph)

The original reference architecture is kept outside the deliverable as
`docs/reference-architecture.md` and was used as input, not as a claim of
compatibility.
