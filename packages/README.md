# Packages

- `contracts/` — dependency-light DTOs shared by core, providers and services.
- `sdk/` — `aitos` CLI (`serve`, `demo`, `test`, `doctor`).
- `shared/` — event bus and utilities; no business imports.
- `ui/` — reserved shared UI boundary; the MVP ships a static SPA in `apps/web`.

Rule: `contracts` and `shared` must not import `core`, `providers` or `services`.
