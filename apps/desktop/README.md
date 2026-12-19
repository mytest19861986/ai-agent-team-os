# Desktop shell (planned)

A desktop shell (Tauri or Electron) is planned for packaging the API, dashboard
and integrated browser in a local app. It is not implemented in 0.1.0. The
current deliverable runs as a local web app served by FastAPI.

Requirements for the shell:
- local data directory, no cloud dependency,
- integrated browser profile storage,
- no secret logging,
- same security policy as the server.
