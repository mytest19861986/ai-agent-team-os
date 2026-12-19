# Optional observability

Reserved for Langfuse/Prometheus/OpenTelemetry exporters. The built-in
`ProviderCall` table and SSE event bus are the current telemetry source. An
exporter must be optional and must redact prompts/secrets.
