# Implementation Plan: Conversation Prompt v4 with the Clarification Rule

**Branch**: `011-conversation-clarification-prompt` | **Date**: 2026-12-11 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/011-conversation-clarification-prompt/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

The conversational path (web UI chat and `run-conversations`) is pinned to prompt v3. v3
guesses the measure for an ambiguous question, and its outcome list has no
`needs_clarification`. In all four conversation runs of 2026-10-23, `clarification-03`
turn 1 got the authorized amount, which is off by 57% from the paid amount. Four
connected changes fix this and make the fix measurable:

1. **Prompt v4** (`src/qa_agent/prompts/system_v4.md`, new file; v1–v3 untouched).
   - Rules 1–3, 6, 7 and the conversation rules 9–16 are copied from v3 word for word.
   - Rules 4 (clarify instead of guessing), 5 (no substitutes; none/partial) and 8
     (outcome only in the field, four values) come from v2. Rule 8's `needs_clarification`
     is widened to "any reply that asks for missing or ambiguous information" (FR-006).
   - Two new conversation rules: rule 17 applies rule 4 to the completed question, so an
     inherited measure is not ambiguous. Rule 18 says a message that can't be completed
     from the conversation gets a clarifying question.

   See research R1–R3 and [contracts/prompt-v4.md](./contracts/prompt-v4.md).
2. **A selectable, recorded conversational version.**
   - `AgentSettings` gains `conversation_prompt_version` (default `v4`, validated, env
     `QA_AGENT_CONVERSATION_PROMPT_VERSION`). It replaces the hard-coded
     `capabilities.CONVERSATION_PROMPT_VERSION`.
   - `answer_turn` renders and logs that version.
   - `QaAgentQuestionAnswerer` takes and exposes `conversation_prompt_version`, checked
     before anything else is built.
   - `run-conversations` gains `--prompt-version`. The CLI passes the answerer's resolved
     version to `run_conversations`, so the run records what the model actually got.
   - The standalone `prompt_version` (default v2, env `QA_AGENT_PROMPT_VERSION`) does not
     change.

   See research R4–R5 and
   [contracts/conversation-prompt-version.md](./contracts/conversation-prompt-version.md).
3. **One outcome grading rule for both paths.**
   - Rules 2–3 of `DeterministicMatcher.grade` move into a public `grade_outcome`
     function, which the conversation runner's `_score` now calls.
   - A `none`/`needs_clarification` turn whose reply has an amount is `not_matched`.
   - Standalone grading behaves exactly as before.

   See research R6 and [contracts/conversation-grading.md](./contracts/conversation-grading.md).
4. **Test set edits** (FR-012).
   - `clarification-03` turn 1 is scored and expects `needs_clarification`.
   - Three `none` expectations become `needs_clarification`.
   - A new `clarification-follow-up-01` conversation tests that switching to an ambiguous
     wording is asked about.

   See research R7 and [data-model.md](./data-model.md).

Acceptance is one v3 run and one v4 run with `qwen3-8b-nothink` (seed 0), judged by the
helper in [quickstart.md](./quickstart.md) (research R8).

## Technical Context

**Language/Version**: Python ≥ 3.11

**Primary Dependencies**: pydantic v2, pydantic-ai, pydantic-settings (existing; nothing new)

**Storage**: JSON run files (`data/conversation_runs/`), JSONL usage logs (`data/logs/`), and
the versioned prompt files under `src/qa_agent/prompts/`. No schema changes.

**Testing**: pytest (contract and unit, no model in the loop), pyright. Live acceptance runs
use `run-conversations` against local vLLM (`qwen3-8b-nothink`, seed 0).

**Target Platform**: Linux / WSL2 dev machine, CI on GitHub Actions

**Project Type**: Single Python project (library + two CLIs + FastAPI web UI)

**Performance Goals**: N/A. A clarifying reply may take fewer tool steps than a guessed answer.
There is no new runtime cost.

**Constraints**:
- The standalone path's model input, testset and grading stay byte-identical (FR-013, SC-007).
- Every stored run and log still loads (SC-008).
- No dataset-specific wording in the prompt (Principle V).

**Scale/Scope**:
- 1 new prompt file.
- About 6 source files touched: `prompt_loader`, `settings`, `capabilities`, `answerer`,
  `matcher`, `conversation_runner`, and `testset_runner/cli`, plus docstrings in
  `web_ui/cli`.
- 1 test set edited (19 → 20 conversations).
- 2 acceptance runs.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | How this plan meets it | Status |
|---|---|---|
| I. Reproducibility | Acceptance rests on two recorded `ConversationRun`s. Each records its prompt version, target, history limit, text-matching config and test-set hash. The judging helper in quickstart re-reads those files. No hand-graded claim. | ✅ |
| II. Evidence before implementation | The spec's Evidence section cites four run IDs where `clarification-03` turn 1 was answered with R$ 206.805.295 / `full`. | ✅ |
| III. Documentation | research.md records each decision and the alternatives rejected. Module docstrings that say "always v3" (`prompt_loader`, `capabilities`, `answerer`, both CLIs) are updated. Results go in `results.md` after the runs. | ✅ |
| IV. Tests document behavior | New tests state each rule: v4 keeps v3 rules 9–16 and v2 rules 4/5, the default is v4, v3 is selectable, an unknown version is refused, the amount check applies to conversation turns, and standalone is unchanged. | ✅ |
| V. Mechanism vs domain | The prompt stays generic. The measure names it lists come from v2's generic example, and the dataset-specific wording stays in the briefing. The version is configuration, not code. | ✅ |
| VI. Deterministic over model judgment | The amount check is the existing deterministic `contains_amount`. Only the "is this ambiguous?" call is left to the model. | ✅ |
| VII. Code quality / simplicity | No new abstraction. The setting goes on the existing `AgentSettings`, the grading rule is extracted to one shared function instead of copied, and there is no conversation `compare` command (research R8). | ✅ |
| VIII. Security | No credential handling changes. | ✅ |
| IX. CI gate | New and updated tests run in the existing CI job. | ✅ |
| X. Usage as research data | Each turn's log entry records the version actually used. The widened `needs_clarification` keeps "need more detail" apart from "not covered" in the usage record. | ✅ |
| Eng. 7 Typed config | `conversation_prompt_version` is a validated `AgentSettings` field with an env fallback. | ✅ |
| Eng. 8 Prompts are versioned artifacts | v4 is a new file. v1–v3 bytes are unchanged, and the existing v1 SHA pin stays. | ✅ |

**Post-design re-check (after Phase 1)**: still all ✅. The design adds one settings field,
one constructor argument, one CLI flag and one extracted function, all for present
requirements. Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/011-conversation-clarification-prompt/
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R8
├── data-model.md        # Phase 1: changed fields, test-set edits
├── quickstart.md        # Phase 1: CI gate + v3/v4 acceptance runs
├── contracts/
│   ├── prompt-v4.md                    # rule-by-rule provenance of system_v4.md
│   ├── conversation-prompt-version.md  # settings / answerer / answer_turn / CLI
│   └── conversation-grading.md         # grade_outcome and _score
├── checklists/          # from /speckit-specify
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
src/qa_agent/
├── prompts/system_v4.md       # NEW
├── prompt_loader.py           # + DEFAULT_CONVERSATION_PROMPT_VERSION = "v4"; docstring
├── settings.py                # + conversation_prompt_version (validated)
├── capabilities.py            # answer_turn uses settings.conversation_prompt_version;
│                              #   CONVERSATION_PROMPT_VERSION removed
└── answerer.py                # + conversation_prompt_version kwarg and property

src/testset_runner/
├── matcher.py                 # + grade_outcome(); DeterministicMatcher.grade delegates to it
├── conversation_runner.py     # _score uses grade_outcome; default version from prompt_loader
└── cli.py                     # run-conversations --prompt-version

src/web_ui/cli.py              # docstring only (chat uses the conversational default)

data/testsets/conversations/orcamentos-aeb-csv-conversations.json   # FR-012 edits

tests/unit/qa_agent/test_prompt_loader.py          # v4 structure; available versions
tests/unit/qa_agent/test_settings.py               # conversation_prompt_version
tests/unit/testset_runner/test_matcher.py          # grade_outcome
tests/unit/testset_runner/test_cli.py              # --prompt-version on run-conversations
tests/unit/testset_runner/test_conversation_loader.py  # real test set: FR-012 expectations
tests/unit/web_ui/test_cli.py                      # available-versions message
tests/contract/qa_agent/test_answer_turn.py        # default v4, explicit v3, log record
tests/contract/testset_runner/test_run_conversations.py  # amount check, version recorded
tests/contract/qa_agent/test_standalone_unchanged.py     # stays green, untouched
```

**Structure Decision**: This is the existing single-project layout. Every change lands in a
module that already owns the concern, and no package or module is added.

## Complexity Tracking

No violations. Nothing to justify.
