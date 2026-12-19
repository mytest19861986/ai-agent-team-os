# Database and schema

- Default: SQLite with WAL, `busy_timeout`, foreign keys; file
  `AITOS_DATA_DIR/aitos.db`.
- PostgreSQL: set `AITOS_DB_URL=postgresql+asyncpg://...` and install the
  `postgres` extra (`pip install -e ".[postgres]"`). Not tested in this
  environment.
- Tables are created by SQLAlchemy `Base.metadata.create_all` at startup
  (`core/db.py`). This is acceptable for the MVP and additive changes.
- For production changes, write a migration in `migrations/` and test it on a
  copy of the data directory. Do not destructive-migrate without a backup.
- Backup the whole `AITOS_DATA_DIR` while the service is stopped. The master key
  in `keys/` is required to read encrypted sessions/API keys.
- Never commit `var/`, `*.db`, `*.key`, `.env` or browser profiles.
