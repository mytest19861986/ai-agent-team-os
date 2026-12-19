"""Document processing: ingestion, chunking and lexical search."""

from services.documents.service import DocumentService, chunk_text

__all__ = ["DocumentService", "chunk_text"]
