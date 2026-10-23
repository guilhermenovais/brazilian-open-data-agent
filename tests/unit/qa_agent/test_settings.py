"""Unit tests for AgentSettings.prompt_version (008 contracts/prompt-version-and-run-record.md)."""

import pydantic
import pytest

from qa_agent.settings import AgentSettings


def test_008_us4_1_default_prompt_version_is_v2(monkeypatch) -> None:
    monkeypatch.delenv("QA_AGENT_PROMPT_VERSION", raising=False)
    assert AgentSettings(model_name="m").prompt_version == "v2"


def test_008_us4_prompt_version_from_env(monkeypatch) -> None:
    monkeypatch.setenv("QA_AGENT_PROMPT_VERSION", "v1")
    assert AgentSettings(model_name="m").prompt_version == "v1"


def test_008_us4_3_invalid_prompt_version_rejected(monkeypatch) -> None:
    monkeypatch.delenv("QA_AGENT_PROMPT_VERSION", raising=False)
    with pytest.raises(pydantic.ValidationError) as exc_info:
        AgentSettings(model_name="m", prompt_version="v9")
    message = str(exc_info.value)
    assert "v9" in message
    assert "v1, v2, v3" in message


# --- 011: briefing source, root and renderer --------------------------------------------


def test_011_briefing_defaults_keep_the_markdown_briefing(monkeypatch) -> None:
    from qa_agent.settings import REPO_ROOT, BriefingSettings

    for var in ("QA_BRIEFING_SOURCE", "QA_BRIEFING_ROOT", "QA_BRIEFING_RENDERER"):
        monkeypatch.delenv(var, raising=False)
    settings = BriefingSettings()
    assert settings.source == "markdown"
    assert settings.root == REPO_ROOT / "data" / "briefings_markdown"
    assert settings.renderer == "yaml"


def test_011_briefing_env_vars_are_read_when_nested(monkeypatch) -> None:
    from pathlib import Path

    monkeypatch.setenv("QA_BRIEFING_SOURCE", "structured")
    monkeypatch.setenv("QA_BRIEFING_ROOT", "data/briefings")
    monkeypatch.setenv("QA_BRIEFING_RENDERER", "markdown")
    briefing = AgentSettings(model_name="x").briefing
    assert (briefing.source, briefing.root, briefing.renderer) == ("structured", Path("data/briefings"), "markdown")


@pytest.mark.parametrize(("var", "value"), [("QA_BRIEFING_SOURCE", "json"), ("QA_BRIEFING_RENDERER", "html")])
def test_011_unknown_briefing_values_are_rejected(monkeypatch, var: str, value: str) -> None:
    from pydantic import ValidationError

    from qa_agent.settings import BriefingSettings

    monkeypatch.setenv(var, value)
    with pytest.raises(ValidationError):
        BriefingSettings()


def test_011_flags_override_env_vars(monkeypatch) -> None:
    from qa_agent.settings import briefing_settings_from

    monkeypatch.setenv("QA_BRIEFING_SOURCE", "markdown")
    monkeypatch.setenv("QA_BRIEFING_RENDERER", "markdown")
    settings = briefing_settings_from(source="structured")
    assert (settings.source, settings.renderer) == ("structured", "markdown")
