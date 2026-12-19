"""Backup and restore for the AITOS data directory.

- `create` refuses while any project is running, takes a consistent SQLite
  snapshot with the sqlite3 backup API (never a raw copy of a WAL file), adds
  `keys/` (needed to decrypt sessions and API keys) and `sessions/*.state.enc`,
  then zips everything into `artifacts/backups/`.
- `restore` only ever extracts into a NEW empty directory outside the live
  data dir. Switching the live instance over is an operator step
  (`AITOS_DATA_DIR=<target>` + restart), so a restore can never clobber the
  running database.
- Browser profiles (`profiles/`) are excluded: they are large and contain site
  data. Workspaces are included only on request.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from packages.shared.utils import utcnow

VERSION = "0.2.0"
MANIFEST = "manifest.json"


class BackupService:
    def __init__(self, db, settings=None) -> None:
        self.db = db
        self.settings = settings

    @property
    def backups_dir(self) -> Path:
        d = self.settings.artifacts_dir / "backups"
        d.mkdir(parents=True, exist_ok=True)
        return d

    async def create(self, include_workspaces: bool = False) -> dict:
        from sqlalchemy import func, select

        from core.models import Project, ProjectStatus

        async with self.db.session() as s:
            running = (
                await s.execute(select(func.count(Project.id)).where(Project.status == ProjectStatus.running))
            ).scalar_one()
        if running:
            raise RuntimeError(f"backup refused: {running} project(s) are running; pause them first")

        Path(self.settings.data_dir).resolve()
        stamp = utcnow().strftime("%Y%m%d-%H%M%S")
        name = f"aitos-backup-{stamp}.zip"
        dest = self.backups_dir / name
        entries: dict[str, str] = {}  # arcname -> absolute path
        db_sha256 = ""
        database_note = "sqlite"

        with tempfile.TemporaryDirectory(prefix="aitos-backup-") as tmp:
            tmp_dir = Path(tmp)
            db_path = getattr(self.settings, "db_path", None)
            if db_path and Path(db_path).exists():
                snapshot = tmp_dir / "aitos.db"
                src = sqlite3.connect(str(db_path))
                dst = sqlite3.connect(str(snapshot))
                try:
                    src.backup(dst)
                finally:
                    dst.close()
                    src.close()
                db_sha256 = _sha256(snapshot)
                entries["database/aitos.db"] = str(snapshot)
            else:
                database_note = "external (AITOS_DB_URL; back it up with the database engine)"

            for folder, arc, pattern in (
                ("keys_dir", "keys", "*"),
                ("sessions_dir", "sessions", "*.state.enc"),
            ):
                base = Path(getattr(self.settings, folder))
                if base.exists():
                    for path in sorted(base.glob(pattern)):
                        if path.is_file():
                            entries[f"{arc}/{path.name}"] = str(path)
            if include_workspaces:
                ws = Path(self.settings.workspaces_dir)
                if ws.exists():
                    for path in sorted(ws.rglob("*")):
                        if path.is_file():
                            entries[f"workspaces/{path.relative_to(ws)}"] = str(path)

            manifest = {
                "format": "aitos-backup",
                "version": VERSION,
                "created_at": utcnow().isoformat(),
                "database": database_note,
                "db_sha256": db_sha256,
                "include_workspaces": bool(include_workspaces),
                "files": sorted(entries),
                "excludes": ["profiles/ (browser profiles)", "artifacts/ (incl. older backups)", "logs"],
                "restore": "extract into a new empty dir, then start with AITOS_DATA_DIR=<dir>",
            }
            manifest_path = tmp_dir / MANIFEST
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            entries[MANIFEST] = str(manifest_path)

            with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
                for arcname, path in sorted(entries.items()):
                    zf.write(path, arcname)
        dest.chmod(0o600)
        return {
            "name": name,
            "path": str(dest),
            "bytes": dest.stat().st_size,
            "files": len(entries),
            "database": database_note,
            "db_sha256": db_sha256,
            "include_workspaces": bool(include_workspaces),
            "created_at": utcnow().isoformat(),
        }

    def list(self) -> list[dict]:
        out = []
        for path in sorted(self.backups_dir.glob("aitos-backup-*.zip"), reverse=True):
            stat = path.stat()
            out.append(
                {
                    "name": path.name,
                    "bytes": stat.st_size,
                    "created_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
                }
            )
        return out

    async def restore(self, name: str, target_dir: str) -> dict:
        safe_name = Path(name).name
        if safe_name != name or not safe_name.endswith(".zip"):
            raise ValueError("invalid backup name")
        backup = self.backups_dir / safe_name
        if not backup.exists():
            raise FileNotFoundError(f"backup not found: {safe_name}")
        if not Path(target_dir).is_absolute():
            raise ValueError("target_dir must be an absolute path")
        target = Path(target_dir).expanduser().resolve()
        data_dir = Path(self.settings.data_dir).resolve()
        if target == data_dir or data_dir in target.parents or target in data_dir.parents:
            raise ValueError("restore target must be a separate directory outside the live data dir")
        if target.exists() and any(target.iterdir()):
            raise ValueError("restore target must be empty")
        target.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(backup) as zf:
            members = zf.namelist()
            for member in members:
                resolved = (target / member).resolve()
                if target not in resolved.parents and resolved != target:
                    raise ValueError(f"unsafe path in backup: {member}")
            zf.extractall(target)
        manifest = json.loads((target / MANIFEST).read_text(encoding="utf-8"))
        db_file = target / "database" / "aitos.db"
        db_ok = None
        if manifest.get("db_sha256") and db_file.exists():
            db_ok = _sha256(db_file) == manifest["db_sha256"]
            if not db_ok:
                raise RuntimeError("restored database failed the manifest checksum")
        return {
            "backup": safe_name,
            "target_dir": str(target),
            "files": len(members),
            "database": manifest.get("database"),
            "db_checksum_ok": db_ok,
            "note": "start with AITOS_DATA_DIR pointing at target_dir; keep this directory private",
        }


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()
