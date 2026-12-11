"""The ambiguity check's model sends the frozen tool schema unchanged (012 parity pre-check).

Qwen's chat template renders tool definitions into the prompt, so pydantic-ai's OpenAI
schema rewrite (property titles dropped, strict mode) changed the check's readings. The
check model keeps the schema exactly as pydantic emits it.
"""

import json
from pathlib import Path

from pydantic_ai.models.openai import OpenAIChatModel

from qa_agent.agent_factory import build_check_model, build_model
from qa_agent.settings import AgentSettings

FROZEN = json.loads(
    (Path(__file__).parents[2] / "fixtures" / "qa_agent" / "frozen_check_v3.json").read_text()
)
SETTINGS = AgentSettings(model_name="qwen3-8b-nothink", base_url="http://localhost:1/v1", api_key="x")


def test_check_model_keeps_the_frozen_schemas() -> None:
    model = build_check_model(SETTINGS)
    assert isinstance(model, OpenAIChatModel)
    transformer = model.profile["json_schema_transformer"]
    for key in ("measure_schema", "reference_schema"):
        assert transformer(FROZEN[key], strict=False).walk() == FROZEN[key]


def test_the_agents_model_still_rewrites_schemas() -> None:
    model = build_model(SETTINGS)
    assert isinstance(model, OpenAIChatModel)
    rewritten = model.profile["json_schema_transformer"](FROZEN["measure_schema"], strict=False).walk()
    assert rewritten != FROZEN["measure_schema"]


def test_without_a_base_url_the_check_uses_the_plain_model() -> None:
    assert build_check_model(AgentSettings(model_name="test")) == "test"


def test_agent_and_check_requests_carry_a_fixed_seed() -> None:
    """Without a per-request seed, vLLM samples from one server-wide RNG and the same
    request gives different answers depending on what ran before it."""
    from pydantic import BaseModel

    from qa_agent.agent_factory import REQUEST_SEED, build_agent, build_check_agent

    class Reading(BaseModel):
        x: int

    agent = build_agent(SETTINGS)
    check = build_check_agent(SETTINGS, Reading.model_json_schema(), tool_name="t", tool_description="d")
    assert agent.model_settings == {"seed": REQUEST_SEED}
    assert check.model_settings == {"seed": REQUEST_SEED}
