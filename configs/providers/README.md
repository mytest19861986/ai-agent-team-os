# Provider configuration

See `configs/providers.example.yaml` for browser/API/Ollama/manual examples and
selector overrides. Real keys are entered in the UI (encrypted at rest) or via
`.env` for a specific provider's `env_var`; never commit them.

The runtime source of truth for browser defaults is `providers/profiles.py`.
