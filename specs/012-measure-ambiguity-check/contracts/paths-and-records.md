# Contract: One Path, Settings, CLI and Records

## One answering path (FR-011, FR-013)

```python
def answer_question(question, *, selector, selection_logger, run_logger, settings,
                    vocabulary_source) -> QuestionAnsweringResult
def answer_turn(message, *, context, selector, selection_logger, run_logger, settings,
                vocabulary_source) -> QuestionAnsweringResult
```

- Both delegate to `_answer(message, *, history, log_context, ...)`
  ([ambiguity-check.md](./ambiguity-check.md#integration-in-qa_agentcapabilities_answer)).
  - `answer_question` passes `history=()` and `log_context=None`.
  - `answer_turn` passes `fit_history(context.history, settings.history_char_limit)` and
    its `ConversationLogContext`.
- Both render `settings.prompt_version`. There is no per-path version.
- `vocabulary_source` is a new required keyword. `QaAgentQuestionAnswerer` builds
  `FileCheckVocabularySource(briefings_root)`. `eval_harness` is updated the same way.

**Equality guarantee (SC-010)**: for any question `q`, the same settings, and
`context = ConversationContext(conversation_id=..., turn_index=1, history=[])`, the
following are identical between `answer_question(q)` and `answer_turn(q, context)`:
- the sequence of model requests (the check calls and the agent run): messages,
  instructions and tool definitions;
- the returned result;
- the log line minus `conversation`.

`tests/contract/qa_agent/test_path_equality.py` checks this for all 50 standalone
questions. It patches `qa_agent.agent_factory.build_model` to return a recording
`FunctionModel` that answers the measure call with a fixed reading, the reference call
with `[]`, and the agent with `{"answer": "ok", "outcome": "full"}`. A second
parametrization makes the measure reading ambiguous, to cover the templated-reply branch.

`tests/contract/qa_agent/test_standalone_unchanged.py` keeps its assertions, which are
about `_answer_with_selection`. Its docstring is updated: the standalone path is now
"first turn of a new chat". The v1 pin shows that the helper still sends only the question
when given no history.

## Settings

| Setting | Default | Env | Notes |
|---|---|---|---|
| `AgentSettings.prompt_version` | `v4` | `QA_AGENT_PROMPT_VERSION`, else `QA_AGENT_CONVERSATION_PROMPT_VERSION` | validated by `check_version` |
| `AgentSettings.ambiguity_check` | `AmbiguityCheckConfig()` (on, `v1`, `pt_v1`) | none on the settings object; the CLIs read `QA_AGENT_AMBIGUITY_CHECK` | frozen, recorded |
| `TextMatchingConfig.join_hyphens` | `True` | none | recorded |

`QaAgentQuestionAnswerer(model_name, base_url=None, *, api_key=None, prompt_version=None,
ambiguity_check=None, briefings_root=..., ...)`:
- `prompt_version=None` lets settings resolve it. An explicit unknown version raises
  `UnknownPromptVersionError` before anything is built, as today.
- `ambiguity_check=None` uses the default config.
- Properties: `prompt_version`, `ambiguity_check`, `history_char_limit` and
  `text_matching`.
- `conversation_prompt_version` (kwarg and property) is removed.

## CLI

| Command | `--prompt-version` falls back to | `--no-ambiguity-check` falls back to |
|---|---|---|
| `testset_runner run` | `QA_AGENT_PROMPT_VERSION`, then v4 | `QA_AGENT_AMBIGUITY_CHECK` ∈ {`0`,`false`,`off`} (case-insensitive) → off; else on |
| `testset_runner run-conversations` | `QA_AGENT_CONVERSATION_PROMPT_VERSION`, then `QA_AGENT_PROMPT_VERSION`, then v4 | same |
| `web_ui` | `QA_AGENT_PROMPT_VERSION`, then v4; **now applies to the chat** | same |

An unrecognized `QA_AGENT_AMBIGUITY_CHECK` value (not `0/false/off/1/true/on`) is an error:
`Error: QA_AGENT_AMBIGUITY_CHECK must be one of 0, 1, false, true, off, on.`, exit 1,
nothing run. The flag always wins over the env var.

Summary lines added:
- **`run`**:
  - `Ambiguity check: on (prompts v1, words pt_v1)` or `off`;
  - when on, `Check decisions: answer=N, ask_measure=N, ask_subject=N, ask_entity=N,
    check_failed=N`.
  - The `Prompt version:` line now shows `v4` by default.
- **`run-conversations`**: the same two lines.
- **`compare`**: per run, `ambiguity check: on|off|not recorded`.
- **`web_ui`** startup: `Ambiguity check: on|off`.

`_describe_text_matching` adds `join_hyphens=<bool>`.

## Records

| Record | New/changed | Old records |
|---|---|---|
| usage-log line (`AgentRunLogEntry`) | `ambiguity`, `prompt_version` | load with both `None` |
| `QuestionAnsweringResult` | `ambiguity` | not stored |
| `TestRun` | `ambiguity_check`; `results[].ambiguity`; `text_matching.join_hyphens` | load with `None` / `None` / `false`; `target.prompt_version` keeps its stored value (e.g. `v2`) |
| `ConversationRun` | `ambiguity_check`; `turns[].ambiguity`; `text_matching.join_hyphens` | load with `None` / `None` / `false` |

`run_testset(..., ambiguity_check: AmbiguityCheckConfig | None = None)` and
`run_conversations(..., ambiguity_check=None)` record what the caller passes. The CLI
passes `answerer.ambiguity_check`. The `prompt_version` default of `run_conversations`
becomes `prompt_loader.DEFAULT_PROMPT_VERSION`.

**SC-008 test**: `tests/contract/testset_runner/test_old_records_load.py` loads:
- every file in `data/testset_runs/` and `data/conversation_runs/`;
- every line of `data/logs/qa_agent_runs.jsonl`, if present;
- the existing pre-006 and 008 fixtures.

It asserts that `ambiguity_check is None`, that `join_hyphens is False` wherever
`text_matching` is set, and that the stored `prompt_version` is preserved.
