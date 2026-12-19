"""Trace export for observability (JSONL) and a configurable HTTP exporter.

The built-in telemetry source is the ProviderCall table plus audit/message/task
rows. Export strips prompt bodies and secrets; only sizes, statuses and short
summaries leave the process. Langfuse/OTel collectors can consume the JSONL
through the generic HTTP exporter (`trace_export_url`), which is off by default.
"""

from services.telemetry.traces import TraceService

__all__ = ["TraceService"]
