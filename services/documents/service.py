"""Document processing: upload, text extraction, chunking and lexical search.

Docling/RAGFlow are optional heavy integrations; this service works offline for
txt/md/csv/json/html/python and PDF (when pypdf is installed). It never sends a
document to a provider until the user starts a task that uses it.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from packages.shared.utils import safe_slug, utcnow

from core.security import redact_secrets, safe_join

log = logging.getLogger(__name__)

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200
WORD_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)
STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "for", "is", "are", "it", "that", "this"}


def tokenize(text: str) -> set[str]:
    return {w.lower() for w in WORD_RE.findall(text or "") if w.lower() not in STOP and len(w) > 1}


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = (text or "").replace("\r\n", "\n")
    if len(text) <= size:
        return [text] if text.strip() else []
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = max(start + size - overlap, start + 1)
    return chunks


class DocumentService:
    def __init__(self, db, bus=None, settings=None) -> None:
        self.db = db
        self.bus = bus
        self.settings = settings

    async def ingest_text(self, project_id: str | None, source: str, text: str, meta: dict | None = None) -> dict:
        from sqlalchemy import delete

        from core.models import DocumentChunk

        text = redact_secrets(text or "")
        chunks = chunk_text(text)
        async with self.db.session() as s:
            await s.execute(
                delete(DocumentChunk).where(
                    DocumentChunk.project_id == (project_id or ""),
                    DocumentChunk.source == source,
                )
            )
            for i, chunk in enumerate(chunks):
                s.add(
                    DocumentChunk(
                        project_id=project_id,
                        source=source[:300],
                        chunk_index=i,
                        content=chunk[:4000],
                        meta=meta or {},
                    )
                )
        result = {"source": source, "chunks": len(chunks), "chars": len(text)}
        if self.bus:
            await self.bus.publish("document.ingested", project_id=project_id, **result)
        return result

    async def ingest_file(self, project_id: str | None, path: str | Path, source: str | None = None) -> dict:
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            text = self._pdf_text(path)
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
        return await self.ingest_text(project_id, source or path.name, text, {"filename": path.name, "bytes": path.stat().st_size})

    async def ingest_upload(self, project_id: str | None, filename: str, data: bytes) -> dict:
        if len(data) > 15 * 1024 * 1024:
            raise ValueError("document exceeds 15MB limit")
        docs = self.settings.artifacts_dir / (project_id or "global") / "documents"
        docs.mkdir(parents=True, exist_ok=True)
        name = safe_slug(filename, 100)
        target = safe_join(docs, name)
        target.write_bytes(data)
        if name.lower().endswith(".pdf"):
            text = self._pdf_text(target)
        else:
            text = target.read_text(encoding="utf-8", errors="replace")
        return await self.ingest_text(project_id, name, text, {"filename": name, "bytes": len(data)})

    def _pdf_text(self, path: Path) -> str:
        text = self._docling_text(path)
        if text.strip():
            return text
        try:
            from pypdf import PdfReader
        except Exception as exc:
            raise RuntimeError("PDF support requires the optional pypdf package") from exc
        reader = PdfReader(str(path))
        pages = []
        for i, page in enumerate(reader.pages[:40]):
            try:
                pages.append(page.extract_text() or "")
            except Exception:
                continue
        return "\n\n".join(pages)

    @staticmethod
    def docling_available() -> bool:
        """Docling (MIT, optional) is used for PDF extraction when installed."""
        try:
            import docling.document_converter  # noqa: F401
        except Exception:
            return False
        return True

    def _docling_text(self, path: Path) -> str:
        """Optional Docling layout-aware extraction; falls back to pypdf on any error."""
        if not self.docling_available():
            return ""
        try:
            from docling.document_converter import DocumentConverter

            result = DocumentConverter().convert(str(path))
            return result.export_to_markdown() or ""
        except Exception as exc:
            log.warning("docling conversion failed (%s); falling back to pypdf", type(exc).__name__)
            return ""

    async def search(self, project_id: str | None, query: str, limit: int = 6) -> list[dict]:
        from sqlalchemy import select

        from core.models import DocumentChunk

        q_tokens = tokenize(query)
        async with self.db.session() as s:
            q = select(DocumentChunk).where(DocumentChunk.project_id == (project_id or "")) if project_id else select(DocumentChunk)
            rows = (await s.execute(q.order_by(DocumentChunk.created_at.desc()).limit(600))).scalars().all()
        scored = []
        for r in rows:
            toks = tokenize(r.content)
            overlap = len(q_tokens & toks) if q_tokens else 0
            score = overlap / max(1, len(q_tokens) ** 0.5) if q_tokens else 0
            scored.append((score, r))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "source": r.source,
                "chunk_index": r.chunk_index,
                "content": r.content[:2000],
                "score": round(score, 3),
            }
            for score, r in scored[:limit]
            if score > 0
        ]

    async def list_documents(self, project_id: str | None) -> list[dict]:
        from sqlalchemy import select

        from core.models import DocumentChunk

        async with self.db.session() as s:
            q = select(DocumentChunk).where(DocumentChunk.project_id == (project_id or "")) if project_id else select(DocumentChunk)
            rows = (await s.execute(q.order_by(DocumentChunk.created_at.desc()))).scalars().all()
        seen: dict[str, dict] = {}
        for r in rows:
            entry = seen.setdefault(
                r.source,
                {"source": r.source, "chunks": 0, "meta": r.meta or {}, "created_at": r.created_at.isoformat() if r.created_at else None},
            )
            entry["chunks"] += 1
        return list(seen.values())
