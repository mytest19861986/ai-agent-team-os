# UI package

`packages/ui/` is the package boundary for shared UI primitives. The MVP ships a
dependency-free static SPA in `apps/web/static/` (vanilla JS + CSS) to keep the
install simple and avoid a Node build step. If a component library is added, put
shared components here and keep the app shell in `apps/web`.

## Running

The API serves `/static` and `/` from `apps/web/static`. There is no build step.

## Visual check

`python scripts/ui_check.py` starts the real API, seeds a simulated project,
renders 16 pages with Chromium, writes screenshots to `/tmp/render/` and reports
console/page errors. The final run had zero JS errors.
