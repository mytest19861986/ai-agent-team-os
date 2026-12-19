"""Docling is optional: used when installed, falls back to pypdf otherwise."""

from __future__ import annotations

import sys
import types

import pytest

from services.documents.service import DocumentService


def test_docling_detection_in_this_environment():
    # The sandbox has no docling; the detection must not import anything heavy.
    assert DocumentService.docling_available() is False


def test_docling_used_when_available(tmp_path, monkeypatch):
    fake_pkg = types.ModuleType("docling")
    fake_mod = types.ModuleType("docling.document_converter")

    class Converter:
        def convert(self, path):
            return types.SimpleNamespace(export_to_markdown=lambda: "# docling markdown")

    fake_mod.DocumentConverter = Converter
    fake_pkg.document_converter = fake_mod
    monkeypatch.setitem(sys.modules, "docling", fake_pkg)
    monkeypatch.setitem(sys.modules, "docling.document_converter", fake_mod)
    svc = DocumentService.__new__(DocumentService)
    assert svc._pdf_text(tmp_path / "x.pdf") == "# docling markdown"


def test_docling_error_falls_back(tmp_path, monkeypatch):
    fake_pkg = types.ModuleType("docling")
    fake_mod = types.ModuleType("docling.document_converter")

    class Converter:
        def convert(self, path):
            raise RuntimeError("docling boom")

    fake_mod.DocumentConverter = Converter
    fake_pkg.document_converter = fake_mod
    monkeypatch.setitem(sys.modules, "docling", fake_pkg)
    monkeypatch.setitem(sys.modules, "docling.document_converter", fake_mod)
    svc = DocumentService.__new__(DocumentService)
    assert svc._docling_text(tmp_path / "x.pdf") == ""
    # pypdf is then attempted; the file does not exist so it raises
    with pytest.raises(FileNotFoundError):
        svc._pdf_text(tmp_path / "missing.pdf")
