"""Small shared utilities used across the monorepo."""

from __future__ import annotations

import json
import re
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def new_id(prefix: str = "") -> str:
    raw = uuid.uuid4().hex
    return f"{prefix}_{raw}" if prefix else raw


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """SQLAlchemy/SQLite returns naive datetimes; make comparisons safe."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso(ts: datetime | None = None) -> str:
    return (ts or utcnow()).isoformat()


def ensure_dir(path: Path, mode: int = 0o700) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    try:
        path.chmod(mode)
    except OSError:
        pass
    return path


def safe_slug(text: str, maxlen: int = 48) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF]+", "-", text).strip("-").lower()
    return slug[:maxlen] or "item"


def json_dumps(obj: Any) -> str:
    def _default(o: Any) -> Any:
        if isinstance(o, datetime):
            return o.isoformat()
        if isinstance(o, set):
            return sorted(o)
        return str(o)

    return json.dumps(obj, ensure_ascii=False, default=_default, indent=None)


def random_token(nbytes: int = 24) -> str:
    return secrets.token_urlsafe(nbytes)


def truncate(text: str, limit: int, suffix: str = "…") -> str:
    if len(text) <= limit:
        return text
    return text[: limit - len(suffix)].rstrip() + suffix


def parse_json_block(text: str) -> Any | None:
    """Extract the first JSON object/array from a model reply.

    Handles raw JSON, ```json fenced blocks and trailing garbage. Returns
    None if nothing parseable is found.
    """
    if not text:
        return None
    candidates: list[str] = []
    fenced = re.findall(r"```(?:json)?\s*(.+?)```", text, flags=re.S)
    candidates.extend(fenced)
    # try whole text
    candidates.append(text.strip())
    # try first {...} or [...] span
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        if start != -1:
            end = text.rfind(closer)
            if end > start:
                candidates.append(text[start : end + 1])
    for cand in candidates:
        cand = cand.strip()
        if not cand:
            continue
        try:
            return json.loads(cand)
        except Exception:
            continue
    return None
