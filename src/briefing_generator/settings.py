"""GeneratorSettings: the typed configuration of one generation run (011 data-model §8, R9).

Env prefix `BRIEFING_GEN_`; every field can also be set by a `briefing_generator.cli` flag,
which wins. `api_key` is read from the environment or a flag only and never leaves this
object: it is excluded from `repr` and from every dump, so it cannot reach the generation
log, the provenance block or a written file (Principle VIII).
"""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from briefings.profile import ProfilerSettings
from qa_agent.settings import REPO_ROOT


class GeneratorSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BRIEFING_GEN_")

    model_name: str
    base_url: str | None = None
    api_key: str | None = Field(default=None, repr=False, exclude=True)
    prompt_version: str = "generate_v1"
    seed: int | None = None
    """Passed to the model; `None` leaves the server's default (vLLM: 0, deterministic)."""
    temperature: float | None = None
    max_output_retries: int = Field(default=3, ge=0)
    max_profile_chars_per_call: int = Field(default=12_000, ge=1)
    """A file whose profile slice is longer is described in groups of whole fields."""
    output_root: Path = REPO_ROOT / "data" / "briefings_generated"
    datasets_root: Path = REPO_ROOT / "data" / "datasets"
    log_path: Path = REPO_ROOT / "data" / "logs" / "briefing_generations.jsonl"
    instrument: bool = True
    profiler: ProfilerSettings = Field(default_factory=ProfilerSettings)
