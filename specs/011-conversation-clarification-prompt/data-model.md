# Data Model: Conversation Prompt v4 with the Clarification Rule

No stored model gains, loses or renames a field. Every run file and log line written before
this feature still loads (SC-008). The changes are one settings field, one prompt artifact,
and edits to test-set data.

## Prompt version (artifact)

| Version | File | Path | Status |
|---|---|---|---|
| v1 | `src/qa_agent/prompts/system_v1.md` | — | unchanged (SHA pin test stays) |
| v2 | `system_v2.md` | standalone default | unchanged |
| v3 | `system_v3.md` | conversational, selectable | unchanged |
| **v4** | `system_v4.md` | **conversational default** | **new** |

- Immutable once committed (Eng. Principle 8).
- Rule provenance: [contracts/prompt-v4.md](./contracts/prompt-v4.md).
- Discovered by `prompt_loader.available_versions()`, so no code lists the versions.

## `AgentSettings` (changed)

| Field | Type | Default | Env | Validation | Read by |
|---|---|---|---|---|---|
| `prompt_version` | `str` | `"v2"` | `QA_AGENT_PROMPT_VERSION` | `check_version` | `answer_question` only (unchanged) |
| **`conversation_prompt_version`** | `str` | **`"v4"`** (`DEFAULT_CONVERSATION_PROMPT_VERSION`) | `QA_AGENT_CONVERSATION_PROMPT_VERSION` | `check_version` | `answer_turn` only |

## `ConversationLogContext` (unchanged shape, new values)

`prompt_version: str` now holds `settings.conversation_prompt_version`, `"v4"` by default,
not the constant `"v3"`. Existing log lines keep `"v3"`.

## `ConversationRun` (unchanged shape, new values)

`prompt_version: str` now holds the answerer's resolved conversational version, passed in
by the CLI. `target.prompt_version` stays `None` on conversation runs.

## `TurnResult.status` (unchanged type, stricter rule)

For a scored turn with `expected_outcome` in {`none`, `needs_clarification`}, the outcome
grade is now `grade_outcome(...)`:

```text
agent_outcome != expected_outcome   → not_matched
contains_amount(actual_answer)      → not_matched
otherwise                           → matched
```

`full`/`partial` expectations are graded as before. The turn status is still the worst of
the numeric grade (if `expected`) and the outcome grade (if `expected_outcome`).

## Scripted conversation test set (data edits)

`data/testsets/conversations/orcamentos-aeb-csv-conversations.json` (19 → 20 conversations;
`content_hash` changes):

| Conversation | Turn | Field change |
|---|---|---|
| `clarification-03` | 1 | remove `"scored": false`; add `"expected_outcome": "needs_clarification"` |
| `clarification-insufficient-01` | 2 | `expected_outcome`: `none` → `needs_clarification` |
| `fresh-chat-follow-up-01` | 1 | `expected_outcome`: `none` → `needs_clarification` |
| `fresh-chat-follow-up-02` | 1 | `expected_outcome`: `none` → `needs_clarification` |
| `clarification-follow-up-01` | — | **new** conversation, category `clarification-follow-up` |

New conversation:

```json
{
  "id": "clarification-follow-up-01",
  "category": "clarification-follow-up",
  "description": "A follow-up that switches from a settled measure to an ambiguous wording is asked about (011 US3 scenario 3).",
  "turns": [
    {"message": "Quanto foi pago pela AEB em 2012?", "expected": "135986119",
     "source": "dados_gerais/tb_geral.csv", "scored": false},
    {"message": "e o orçamento de 2013?", "expected_outcome": "needs_clarification"}
  ]
}
```

Scored turns whose expectation this feature changed. The SC-004 helper leaves these out:

```text
(clarification-03, 1), (clarification-insufficient-01, 2),
(fresh-chat-follow-up-01, 1), (fresh-chat-follow-up-02, 1), (clarification-follow-up-01, 2)
```

## Unchanged

- The standalone testsets, `TestRun`, `Question`, `TargetConfiguration`
- The `Outcome` alias, which already has four values
- `_clamp_outcome`, which never downgrades `needs_clarification`
- The briefing
