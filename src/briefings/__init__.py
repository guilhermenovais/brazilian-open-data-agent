"""Structured dataset briefings: schema, loader, validator, renderers, profiler and merge.

Framework-free on purpose (Engineering Principle 1, 011 research.md R1): this package
imports `pydantic`, `pandas`, `yaml` and `data_access`, and never `pydantic_ai`,
`qa_agent` or `dataset_selector`. It makes no model call. The model step that fills a
briefing's semantic part lives in `briefing_generator`.
"""

from briefings.loader import BriefingSchemaError, UnknownSchemaVersionError, load_briefing
from briefings.schema import Briefing
from briefings.validator import ValidationReport, Violation, validate

__all__ = [
    "Briefing",
    "BriefingSchemaError",
    "UnknownSchemaVersionError",
    "ValidationReport",
    "Violation",
    "load_briefing",
    "validate",
]
