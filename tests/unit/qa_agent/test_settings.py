"""Unit tests for AgentSettings.prompt_version (008 contracts/prompt-version-and-run-record.md;
012 contracts/paths-and-records.md: one version for both paths, default v4, read from
QA_AGENT_PROMPT_VERSION, else QA_AGENT_CONVERSATION_PROMPT_VERSION)."""

import pydantic
import pytest

from qa_agent.ambiguity import AmbiguityCheckConfig
from qa_agent.settings import AgentSettings


_VERSION_ENV_VARS = ("QA_AGENT_PROMPT_VERSION", "QA_AGENT_CONVERSATION_PROMPT_VERSION")


def _clear_version_env(monkeypatch) -> None:
    for var in _VERSION_ENV_VARS:
        monkeypatch.delenv(var, raising=False)


def test_012_default_prompt_version_is_v4(monkeypatch) -> None:
    _clear_version_env(monkeypatch)
    assert AgentSettings(model_name="m").prompt_version == "v4"


def test_008_us4_prompt_version_from_env(monkeypatch) -> None:
    _clear_version_env(monkeypatch)
    monkeypatch.setenv("QA_AGENT_PROMPT_VERSION", "v2")
    assert AgentSettings(model_name="m").prompt_version == "v2"


def test_012_conversation_prompt_version_env_alone_sets_prompt_version(monkeypatch) -> None:
    _clear_version_env(monkeypatch)
    monkeypatch.setenv("QA_AGENT_CONVERSATION_PROMPT_VERSION", "v3")
    assert AgentSettings(model_name="m").prompt_version == "v3"


def test_012_prompt_version_env_wins_over_conversation_env(monkeypatch) -> None:
    _clear_version_env(monkeypatch)
    monkeypatch.setenv("QA_AGENT_PROMPT_VERSION", "v1")
    monkeypatch.setenv("QA_AGENT_CONVERSATION_PROMPT_VERSION", "v3")
    assert AgentSettings(model_name="m").prompt_version == "v1"


def test_008_us4_3_invalid_prompt_version_rejected(monkeypatch) -> None:
    _clear_version_env(monkeypatch)
    with pytest.raises(pydantic.ValidationError) as exc_info:
        AgentSettings(model_name="m", prompt_version="v9")
    message = str(exc_info.value)
    assert "v9" in message
    assert "v1, v2, v3, v4" in message


@pytest.mark.parametrize("env_var", _VERSION_ENV_VARS)
def test_012_invalid_prompt_version_env_rejected(monkeypatch, env_var: str) -> None:
    _clear_version_env(monkeypatch)
    monkeypatch.setenv(env_var, "v9")
    with pytest.raises(pydantic.ValidationError) as exc_info:
        AgentSettings(model_name="m")
    message = str(exc_info.value)
    assert "v9" in message
    assert "v1, v2, v3, v4" in message


def test_012_prompt_version_constructible_by_name(monkeypatch) -> None:
    _clear_version_env(monkeypatch)
    monkeypatch.setenv("QA_AGENT_CONVERSATION_PROMPT_VERSION", "v3")
    assert AgentSettings(model_name="m", prompt_version="v2").prompt_version == "v2"


def test_012_no_conversation_prompt_version_attribute(monkeypatch) -> None:
    _clear_version_env(monkeypatch)
    assert not hasattr(AgentSettings(model_name="m"), "conversation_prompt_version")


def test_012_ambiguity_check_on_by_default() -> None:
    settings = AgentSettings(model_name="m")
    assert settings.ambiguity_check == AmbiguityCheckConfig()
    assert settings.ambiguity_check.enabled
