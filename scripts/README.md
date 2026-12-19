# Scripts

- `smoke_demo.py` — real end-to-end workflow with the **simulated** provider;
  writes real files, runs real pytest, fixes a real bug and delivers a report.
- `ui_check.py` — starts the real API, seeds a scripted project + local mock
  browser account, renders 16 dashboard pages with Chromium, writes screenshots
  to `/tmp/render` and reports JS errors.

Both are development/verification tools, not production entry points. Use
`aitos serve` for runtime and `aitos test` for the suite.
