"""Promptfoo-style evaluation: run fixed prompt suites against a provider account.

The runner measures whatever account it is given. Results from the scripted
(simulated) provider are labeled `simulated` end-to-end so a demo run is never
presented as a live-model evaluation. External evaluation tools (Promptfoo,
Langfuse datasets) can reuse `GET /evaluation/suites` as their case source.
"""

from services.evaluation.service import SUITES, EvalCase, EvaluationService, suites_view

__all__ = ["SUITES", "EvalCase", "EvaluationService", "suites_view"]
