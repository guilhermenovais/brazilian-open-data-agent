"""AgentSettings: the first typed settings object in this codebase (Eng. Principle 7)."""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from data_access.text_matching import TextMatchingConfig
from qa_agent.prompt_loader import DEFAULT_PROMPT_VERSION, check_version

REPO_ROOT = Path(__file__).parent.parent.parent


class BriefingSettings(BaseSettings):
    """Which briefings the agent reads, and how they become prompt text (011 FR-007, R4).

    `source="markdown"` reads `<root>/<key>.md` verbatim (`renderer` is then unused);
    `source="structured"` loads `<root>/<key>.yaml` and renders it with `renderer`. The
    default stays the hand-written Markdown until the FR-016 evaluation decides
    (specs/011-structured-briefings/results.md).
    """

    model_config = SettingsConfigDict(env_prefix="QA_BRIEFING_")

    source: Literal["markdown", "structured"] = "markdown"
    root: Path = REPO_ROOT / "data" / "briefings_markdown"
    renderer: Literal["yaml", "markdown"] = "yaml"


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QA_AGENT_")

    model_name: str
    instrument: bool = True
    base_url: str | None = None
    api_key: str | None = None
    # Characters of earlier visible turns sent with a conversational turn (FR-011). Only
    # `answer_turn` reads it; the standalone `answer_question` path ignores it. 16,000 holds
    # 20+ typical turns (~800 chars each, generously) in ~4-5k tokens (research.md R3, SC-006).
    history_char_limit: int = Field(default=16_000, ge=0)
    # Text filter matching, value suggestions and value lists (009 research.md R6). No env
    # var or CLI flag: the defaults are the evaluated values; runs record what was used.
    text_matching: TextMatchingConfig = Field(default_factory=TextMatchingConfig)
    briefing: BriefingSettings = Field(default_factory=BriefingSettings)
    prompt_version: str = Field(
        default=DEFAULT_PROMPT_VERSION,
        description="Prompt version (file prompts/system_<version>.md); default v2",
    )

    @field_validator("prompt_version")
    @classmethod
    def _known_prompt_version(cls, value: str) -> str:
        check_version(value)
        return value


def briefing_settings_from(
    *, source: str | None = None, root: str | None = None, renderer: str | None = None
) -> BriefingSettings:
    """`BriefingSettings` from CLI flags: a given flag wins, anything left `None` falls back
    to its `QA_BRIEFING_*` env var, then the default. Raises `pydantic.ValidationError` for
    an unknown value."""
    given = {"source": source, "root": root, "renderer": renderer}
    return BriefingSettings(**{k: v for k, v in given.items() if v is not None})  # type: ignore[arg-type]
