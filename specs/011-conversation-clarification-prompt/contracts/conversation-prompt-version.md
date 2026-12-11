# Contract: Conversational Prompt Version — Selection and Record

**Covers**: FR-008–FR-010, FR-013 · US4 AC3–AC5 · research R4–R5

## `qa_agent.prompt_loader`

```python
DEFAULT_PROMPT_VERSION: str = "v2"               # unchanged: standalone default
DEFAULT_CONVERSATION_PROMPT_VERSION: str = "v4"  # new: conversational default
```

`available_versions()` returns `["v1", "v2", "v3", "v4"]` once `system_v4.md` exists, and
`UnknownPromptVersionError` messages list the same: `unknown prompt version 'v9'
(available: v1, v2, v3, v4)`. Existing tests that pin the list are updated to include v4.

## `qa_agent.settings.AgentSettings`

```python
conversation_prompt_version: str = Field(
    default=DEFAULT_CONVERSATION_PROMPT_VERSION,
    description="Prompt version for conversational turns (answer_turn); default v4",
)
# validated by the same field_validator as prompt_version (check_version)
```

- Env: `QA_AGENT_CONVERSATION_PROMPT_VERSION` (derived from the existing `QA_AGENT_` prefix).
- An unknown value makes construction raise `pydantic.ValidationError`.
- `QA_AGENT_PROMPT_VERSION` has no effect on it, and the reverse is also true.

## `qa_agent.capabilities`

- `CONVERSATION_PROMPT_VERSION` is **removed**. Its one importer (`conversation_runner`)
  switches to `prompt_loader.DEFAULT_CONVERSATION_PROMPT_VERSION`.
- `answer_turn` uses `settings.conversation_prompt_version` for **both**:
  - `ConversationLogContext.prompt_version`;
  - `_answer_with_selection(..., prompt_version=settings.conversation_prompt_version)`.
- `answer_question` and the `prompt_version=None` default of `_answer_with_selection` are
  unchanged, so the standalone model input is byte-identical (FR-013, SC-007).

## `qa_agent.answerer.QaAgentQuestionAnswerer`

```python
def __init__(self, model_name, base_url=None, *, api_key=None,
             prompt_version: str | None = None,
             conversation_prompt_version: str | None = None,   # new
             ...) -> None
    # Each explicit, non-None version is check_version()-ed before any settings, selector
    # or logger is built → UnknownPromptVersionError. None lets AgentSettings resolve
    # it (env, then default). Only the non-None arguments are passed to AgentSettings.

@property
def conversation_prompt_version(self) -> str   # settings.conversation_prompt_version
```

The `QuestionAnswerer` and `ConversationalAnswerer` Protocols are **unchanged**.

## `testset_runner.run_conversations`

```python
def run_conversations(..., prompt_version: str = DEFAULT_CONVERSATION_PROMPT_VERSION, ...)
```

The signature is otherwise unchanged. `prompt_version` is stored as given on
`ConversationRun.prompt_version`. Callers must pass the answerer's resolved value (the CLI
does).

## CLI: `python -m testset_runner.cli run-conversations`

| Flag | Env fallback | Default |
|---|---|---|
| `--prompt-version` (new) | `QA_AGENT_CONVERSATION_PROMPT_VERSION` | `v4` |

- An explicit flag wins over the env var.
- If the version is unknown, the command prints `Error: unknown prompt version 'v9'
  (available: v1, v2, v3, v4).` to stderr and exits 1. Nothing is replayed and no run file
  is written: the answerer is built before the test set is loaded.
- The final summary line keeps its format, `History limit: N characters; prompt: v4`, and
  shows the resolved version.

`run` (standalone) and its `--prompt-version` (env `QA_AGENT_PROMPT_VERSION`, default v2)
are unchanged.

## Web UI (`python -m web_ui.cli`)

No new flag (spec Assumptions).
- Chat messages use `AgentSettings.conversation_prompt_version`: `v4` unless
  `QA_AGENT_CONVERSATION_PROMPT_VERSION` is set.
- `--prompt-version` still validates and sets the standalone version only. Its docstring
  says so in place of "always uses the conversational v3 prompt".
- Each chat turn's run-log entry records the version used.

## Backward compatibility (SC-008)

- No pydantic model changes.
- Stored `ConversationRun` files (`prompt_version: "v3"`) and `qa_agent_runs.jsonl` lines
  (`conversation.prompt_version: "v3"`) load and report `v3` as before.
