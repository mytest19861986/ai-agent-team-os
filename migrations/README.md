# Migrations

The MVP uses SQLAlchemy `create_all` and additive schema changes. There is no
Alembic integration yet.

## Policy

1. Prefer additive changes (new nullable columns/tables).
2. For destructive changes, write a SQL migration here and test it against a
   copy of the production data directory.
3. Back up `AITOS_DATA_DIR` before any migration.
4. Keep `core/models.py` in sync with the migration.
5. Document the schema version and the date in the migration file.

## SQLite pragmas

Applied by `core/db.py`: `journal_mode=WAL`, `synchronous=NORMAL`,
`foreign_keys=ON`, `busy_timeout=30000`.

## PostgreSQL

Set `AITOS_DB_URL` and install the `postgres` extra. Use the same migrations with
PostgreSQL-compatible SQL. This environment tested SQLite only.
