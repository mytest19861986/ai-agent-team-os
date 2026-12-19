# Computer Use (P2 — still a boundary, not implemented)

No CUA/desktop automation is implemented in 0.2.0. Computer use requires a
separate isolated desktop, explicit human approval and a hard sandbox. Do not
wire it into the same host as the API or browser profiles. The boundary is kept
so a future adapter can be added without changing the workflow core.

The integrated browser (`services/browser`) is the only UI automation surface in
this release; it is a Playwright browser, not a desktop CUA.
