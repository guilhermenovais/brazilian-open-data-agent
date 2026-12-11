"""AgentSettings: the first typed settings object in this codebase (Eng. Principle 7)."""

from typing import Annotated, Any

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from data_access.text_matching import TextMatchingConfig
from qa_agent.ambiguity import AmbiguityCheckConfig, ambiguity_check_from
from qa_agent.prompt_loader import DEFAULT_PROMPT_VERSION, check_version


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QA_AGENT_", populate_by_name=True)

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
    # The ambiguity check before the agent (012). The CLIs resolve QA_AGENT_AMBIGUITY_CHECK
    # (and their --no-ambiguity-check flag) and pass a config; runs record what was used.
    # The same env var reaches this field through the env prefix, so it is read with the
    # same 0/1/false/true/off/on meaning instead of being parsed as JSON.
    ambiguity_check: Annotated[AmbiguityCheckConfig, NoDecode] = Field(
        default_factory=AmbiguityCheckConfig
    )
    # One version for both paths (012 FR-011). The 011 conversational env var is still
    # accepted; QA_AGENT_PROMPT_VERSION wins when both are set.
    prompt_version: str = Field(
        default=DEFAULT_PROMPT_VERSION,
        validation_alias=AliasChoices(
            "prompt_version", "QA_AGENT_PROMPT_VERSION", "QA_AGENT_CONVERSATION_PROMPT_VERSION"
        ),
        description="Prompt version (file prompts/system_<version>.md); default v4",
    )

    @field_validator("ambiguity_check", mode="before")
    @classmethod
    def _switch_from_env(cls, value: Any) -> Any:
        if isinstance(value, str):
            return ambiguity_check_from(False, value)
        return value

    @field_validator("prompt_version")
    @classmethod
    def _known_prompt_version(cls, value: str) -> str:
        check_version(value)
        return value
