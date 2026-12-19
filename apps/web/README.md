# Web dashboard

`static/` contains a dependency-free Persian RTL SPA:

- `index.html` — shell, sidebar and mount points.
- `styles.css` — dark professional theme, responsive RTL layout.
- `app.js` — state, API client, hash router, SSE, dashboard/projects.
- `pages.js` — remaining 14 pages (workflow, team, accounts, browser, chat,
  activity, tasks, files, terminal, memory, logs, evaluation, security, settings).
- `favicon.svg` — brand mark.

No build step. FastAPI serves `/static` and `/` from this directory. The UI calls
`/api/*` and `GET /api/events` (SSE). It does not fake progress; all numbers come
from the API. Simulated provider calls are labeled everywhere.
