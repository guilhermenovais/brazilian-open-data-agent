"""build_agent: constructs a fresh Agent per answer_question/answer_turn call (Eng. Principle 4 —
no module-level global agent instance).

The system prompt is rendered by `capabilities.answer_question` (using that
question's actual selected briefing) and passed at run time as `instructions` to
`agent.run_sync`, since a fresh briefing is only known once dataset selection has
run — build_agent itself only needs the model/tool/output wiring, which is the same
for every question.

`build_check_agent` builds the ambiguity check's narrow calls (012 research R2): the same
model, one named output tool and no function tools. The check's evidence was gathered with
an exact request (012 parity pre-check): the output tool's JSON schema as pydantic emits it
(property `title`s included, no `strict`, no `additionalProperties`) and `seed=0`. Qwen's
chat template renders the tool definition into the prompt, so pydantic-ai's OpenAI schema
rewrite (titles dropped, strict mode) changes the model's readings; the check model keeps
the schema as given instead.
"""

from collections.abc import Sequence
from typing import Any

from pydantic_ai import Agent, StructuredDict, ToolOutput
from pydantic_ai._json_schema import JsonSchema, JsonSchemaTransformer
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from qa_agent import tools
from qa_agent.conversation import ConversationTurn
from qa_agent.deps import AgentDeps
from qa_agent.models import AgentAnswer
from qa_agent.settings import AgentSettings

# Sent with every request (agent and check). The model samples (Qwen's default temperature
# 0.6), and without a per-request seed vLLM draws from one server-wide RNG, so a request's
# result depends on every request served before it. With it, the same request gives the
# same result (012 results.md, "Determinism").
REQUEST_SEED = 0


def build_model(settings: AgentSettings) -> Model | str:
    if settings.base_url is None:
        return settings.model_name
    return OpenAIChatModel(
        settings.model_name,
        provider=OpenAIProvider(base_url=settings.base_url, api_key=settings.api_key),
    )


def build_agent(settings: AgentSettings) -> Agent[AgentDeps, AgentAnswer]:
    agent: Agent[AgentDeps, AgentAnswer] = Agent(
        model=build_model(settings),
        deps_type=AgentDeps,
        output_type=AgentAnswer,
        model_settings={"seed": REQUEST_SEED},
    )
    agent.instrument = settings.instrument
    agent.tool(retries=10)(tools.discover_data_sources)
    agent.tool(retries=10)(tools.inspect_schema)
    agent.tool(retries=10)(tools.query_rows)
    agent.tool(retries=10)(tools.aggregate_rows)
    return agent


class _KeepSchema(JsonSchemaTransformer):
    """Sends a tool's JSON schema exactly as given."""

    def transform(self, schema: JsonSchema) -> JsonSchema:
        return schema


def build_check_model(settings: AgentSettings) -> Model | str:
    """`build_model`, except that an OpenAI-compatible model sends tool schemas unchanged."""
    model = build_model(settings)
    if not isinstance(model, OpenAIChatModel):
        return model
    return OpenAIChatModel(
        settings.model_name,
        provider=OpenAIProvider(base_url=settings.base_url, api_key=settings.api_key),
        profile={**model.profile, "json_schema_transformer": _KeepSchema},
    )


def build_check_agent(
    settings: AgentSettings,
    json_schema: dict[str, Any],
    *,
    tool_name: str,
    tool_description: str,
) -> Agent[None, dict[str, Any]]:
    """An agent whose only output is one non-strict tool with exactly `json_schema`; its
    output is the tool's arguments, for the caller to validate."""
    agent: Agent[None, dict[str, Any]] = Agent(
        model=build_check_model(settings),
        output_type=ToolOutput(
            StructuredDict(json_schema), name=tool_name, description=tool_description, strict=False
        ),
        model_settings={"seed": REQUEST_SEED},
    )
    agent.instrument = settings.instrument
    return agent


def history_messages(history: Sequence[ConversationTurn]) -> list[ModelMessage]:
    """Earlier turns as prior model messages: the user's text, then the reply's text if
    there was one. No other part type is ever built, so no tool call or result from an
    earlier turn reaches the model (008 FR-001). The agent and the ambiguity check's calls
    get the same messages (012 research R2)."""
    messages: list[ModelMessage] = []
    for turn in history:
        messages.append(ModelRequest(parts=[UserPromptPart(turn.question)]))
        if turn.answer is not None:
            messages.append(ModelResponse(parts=[TextPart(turn.answer)]))
    return messages
