"""The generation log: one JSONL entry per `generate` run, whatever its outcome (FR-029).

Research data (Principle X) that tracing does not hold: fingerprints, dropped items and the
validation result. Mirrors `qa_agent.run_log.JsonlRunLogger`.
"""

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from briefings.merge import DroppedItem
from briefings.validator import Violation
from qa_agent.models import FailureDetail

ValidationResult = Literal[
    "ok", "violations", "model_output_invalid", "model_unreachable", "skipped_reviewed", "error"
]


class CallRecord(BaseModel):
    """One structured-output call: `dataset`, `file:<name>` or `file:<name>#group<k>`."""

    scope: str
    requests: int
    retries: int
    """Output-validation retries, counted from the `RetryPromptPart`s of the call."""
    input_tokens: int
    output_tokens: int


class GenerationLogEntry(BaseModel):
    dataset_key: str
    profile_fingerprint: str | None = None
    """`None` when profiling itself failed."""
    model_name: str
    base_url: str | None = None
    prompt_version: str
    generator_version: str
    seed: int | None = None
    temperature: float | None = None
    model_calls: int = 0
    """Requests to the model, retries included."""
    calls: list[CallRecord] = []
    input_tokens: int = 0
    output_tokens: int = 0
    retries: int = 0
    duration_seconds: float
    dropped: list[DroppedItem] = []
    validation_result: ValidationResult
    violations: list[Violation] = []
    written_path: str | None = None
    """The briefing or the failed draft written, if any."""
    output_fingerprint: str | None = None
    """SHA-256 of the written file's text."""
    error: FailureDetail | None = None
    """Credential-scrubbed."""
    started_at: datetime


class JsonlGenerationLogger:
    def __init__(self, log_path: str | Path) -> None:
        self._path = Path(log_path)

    def append(self, entry: GenerationLogEntry) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as f:
            f.write(entry.model_dump_json() + "\n")
