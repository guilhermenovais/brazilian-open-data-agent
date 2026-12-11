# Research: Conversation Prompt v4 with the Clarification Rule

The Technical Context had no open NEEDS CLARIFICATION items: the stack, storage and test
tooling are the existing ones. The decisions below are design choices left open by the
spec.

## R1. How v4 is assembled

**Decision**: Build v4 from rule blocks that are copied word for word, plus two new rules.

| v4 rule | Source | Change |
|---|---|---|
| 1, 3, 6, 7 | v3 (= v1/v2) | none |
| 2 | v3 | none ("nesta mesma resposta, durante o turno atual") |
| 4 | v2 rule 4 | none |
| 5 | v2 rule 5 | none |
| 8 | v2 rule 8 | `needs_clarification` definition widened (R3) |
| 9–16 | v3 | none, same numbers and same text |
| 17 | new | rule 4 applies to the completed question (FR-004) |
| 18 | new | a message that can't be completed is asked about (FR-006) |

**Rationale**:
- Copying whole rules makes "v4 keeps v3's conversation rules" and "v4 has v2's
  clarification rule" mechanically testable. The test compares normalized rule text, as
  `test_v3_keeps_every_v1_rule_except_the_reworded_rule_2` already does.
- Keeping numbers 9–16 means the spec's references to v3 rules 10/11/12 still point at
  the same text in v4.
- New rules are appended, not inserted, so no rule is renumbered.

**Alternatives considered**:
- *Edit rules 10 and 11 in place* (for example, add "classifique como needs_clarification"
  to rule 11). Rejected: it breaks the byte-equality test for 9–16 for no gain. Rule 8's
  definition can name rule 11 instead.
- *Start from v2 and append v3's conversation section.* This gives the same result except
  for rule 2. v3's rule 2 wording ("durante o turno atual") is the conversation-safe one,
  so v3 is the base and v2 supplies rules 4, 5 and 8.

## R2. Where the "completed question" rule goes (FR-004, US3)

**Decision**: A new rule 17 in the conversation section. Its content:
- rule 4 is judged on the question as completed by rule 10, not on the short message;
- a continuation that inherits a measure already settled in the conversation ("e em
  2013?" after "quanto foi pago…") is not ambiguous and is answered with that measure;
- a continuation whose own wording is ambiguous for the measure is ambiguous, even if
  an earlier turn settled a measure;
- a choice of measure made in answer to a clarifying question applies only to that
  question (rule 12).

**Rationale**:
- Without rule 17, rule 4 sits in the general section and the model may apply it to "e em
  2013?" on its own. That would break the follow-up categories (SC-003).
- Without the third point, the model may carry "pago" from an earlier turn into "e o
  orçamento de 2013?" (US3 scenario 3).
- The rule's example uses only generic wording ("o valor", "o orçamento"), which v2 rule 4
  already treats as generic. The dataset mapping stays in the briefing (Principle V).

**Alternative considered**: Rely on rule 10 + rule 4 together. Rejected because the
evidence runs show v3's model follows the latest message closely, and both directions
(over-asking and under-asking) are scored.

## R3. The widened `needs_clarification` definition (FR-006, Clarifications Q1)

**Decision**: Rule 8 lists four outcomes. `full`, `partial` and `none` keep v2's wording.
`needs_clarification` reads, in substance: *the reply asks the user for missing or
ambiguous information instead of answering, and contains no dataset value*. It names
three cases:
- the measure (rule 4);
- what is still missing after a clarifying question (rule 11);
- the subject of a message that can't be completed from the conversation (rule 18).

Rule 18 covers a message that depends on earlier context when there is none (for example
"e em 2016?" as the first message). The reply asks what the question is about, includes
no values, and is reported as `needs_clarification`.

**Rationale**:
- Clarifications Q1 asks for "I need more detail" and "the data doesn't cover this" to be
  kept apart in the usage record (Principle X).
- v2's "none" definition already excludes this case, since its causes are "não cobre",
  "nada corresponde" and "falha".
- The no-values requirement is stated once, in the definition, so all three cases share
  it. It also covers values from earlier turns, which rule 14 already forbids repeating.

**Alternative considered**: Keep v2's narrow definition and label re-asks `none`.
Rejected by Clarifications Q1.

## R4. Where the conversational version is configured

**Decision**:
- Add `conversation_prompt_version: str = DEFAULT_CONVERSATION_PROMPT_VERSION` ("v4") to
  `AgentSettings`, validated with `check_version` like `prompt_version`. Its env var
  follows from the existing prefix: `QA_AGENT_CONVERSATION_PROMPT_VERSION`.
- The constant lives in `prompt_loader` next to `DEFAULT_PROMPT_VERSION`.
- `capabilities.CONVERSATION_PROMPT_VERSION` is removed. `answer_turn` reads
  `settings.conversation_prompt_version` for both `render` and `ConversationLogContext`,
  so what the model gets and what the log records come from one value.

**Rationale**:
- Engineering Principle 7: every experiment is an explicit settings object.
- The two paths have different defaults (v2, v4), so they need two fields.
- Sharing `prompt_version` would make the web UI or `run-conversations` use v2 (which has
  no conversation rules) whenever a developer has `QA_AGENT_PROMPT_VERSION=v2` exported
  for the standalone runner. The web UI CLI already forwards that variable.

**Alternatives considered**:
- *A per-call `prompt_version` argument on `ConversationalAnswerer.answer_turn`.*
  Rejected: it changes a Protocol that the web UI and the test doubles implement, and the
  version is per run, not per turn.
- *Keep the module constant and flip it to "v4".* Rejected: FR-009 requires v3 to stay
  selectable.

**Consequence noted**: The web UI also reads `QA_AGENT_CONVERSATION_PROMPT_VERSION`
through `AgentSettings`, because every agent setting has an env fallback. It gets no flag
of its own; a web UI option is out of scope in the spec. Its existing `--prompt-version`
keeps meaning the standalone version, and its docstring says so.

## R5. Recording the version on the run (FR-010)

**Decision**:
- `QaAgentQuestionAnswerer.__init__` gains `conversation_prompt_version: str | None = None`.
- An explicit value is checked with `check_version` before anything is built. The same
  fail-fast rule applies to `prompt_version` today.
- A `conversation_prompt_version` property exposes the resolved value.
- `testset_runner.cli._run_conversations`:
  - reads `--prompt-version`, falling back to `QA_AGENT_CONVERSATION_PROMPT_VERSION`;
  - builds the answerer, and on `UnknownPromptVersionError` prints `Error: {exc}.` and
    exits 1 before the test set is loaded;
  - passes `prompt_version=answerer.conversation_prompt_version` to `run_conversations`.
- `run_conversations` keeps its `prompt_version` parameter. Its default becomes
  `DEFAULT_CONVERSATION_PROMPT_VERSION`.
- `TargetConfiguration.prompt_version` stays `None` on conversation runs, as today. The run
  level `ConversationRun.prompt_version` is the field of record.

**Rationale**:
- This follows the existing `history_char_limit` pattern: the answerer owns the value, and
  the CLI copies it into the run so both come from one source.
- No model field changes, so every stored run still loads (SC-008). The four 2026-10-23
  runs already say `"v3"`.

**Alternative considered**: Put `prompt_version` on the `ConversationalAnswerer` Protocol.
Rejected: it adds a member that the web UI and every test double would have to implement,
only for the runner's bookkeeping.

## R6. Sharing the amount check (FR-011)

**Decision**:
- Extract rules 2–3 of `DeterministicMatcher.grade` into a public function in
  `testset_runner/matcher.py`:
  `grade_outcome(expected_outcome: Outcome, agent_outcome: Outcome | None, answer: str) -> Grade`.
- It returns `not_matched` if the outcomes differ, then `not_matched` if the expected
  outcome is `none`/`needs_clarification` and `contains_amount(answer)`, and otherwise
  `matched`.
- `DeterministicMatcher.grade` calls it, and so does `conversation_runner._score` in place
  of its plain equality check.
- Rule 4 (full/partial → numeric strategy) stays in `grade`. The conversation runner
  already grades `expected` separately and takes the worst grade.

**Rationale**:
- The spec asks for "the same rule and the same implementation" as the standalone grader.
- Only the rule moves; the standalone grading has the same inputs and outputs (FR-013).
  The existing `test_matcher.py` cases and the SC-007 regrade-on-fixtures test check this.

**Alternative considered**: Call `contains_amount` directly in `_score`. It works, but
then the outcome-then-amount order lives in two places, which is the drift the spec rules
out.

## R7. Test set edits (FR-012)

**Decision** (`data/testsets/conversations/orcamentos-aeb-csv-conversations.json`):

| Conversation | Turn | Before | After |
|---|---|---|---|
| `clarification-03` | 1 | `scored: false` | `expected_outcome: "needs_clarification"` (scored) |
| `clarification-03` | 2 | `expected: "131995537"` | unchanged |
| `clarification-insufficient-01` | 2 | `expected_outcome: "none"` | `"needs_clarification"` |
| `fresh-chat-follow-up-01` | 1 | `"none"` | `"needs_clarification"` |
| `fresh-chat-follow-up-02` | 1 | `"none"` | `"needs_clarification"` |
| `clarification-follow-up-01` (new, category `clarification-follow-up`) | 1 | — | "Quanto foi pago pela AEB em 2012?", `expected: "135986119"`, `scored: false` |
| | 2 | — | "e o orçamento de 2013?", `expected_outcome: "needs_clarification"` |

`clarification-01` turn 1 has `"expected_outcome": "none"` with `"scored": false`. It is
an unscored context turn, so the spec's "no other conversation changes" leaves it as is.

**Rationale for the new conversation**:
- AEB 2013's four readings all differ: authorized 299.985.072, committed 286.007.643,
  liquidated 140.002.112, paid 138.938.790. So the follow-up is truly ambiguous.
- AEB 2012 paid (135.986.119) is the value `follow-up-metric-01` already uses.
- The new category keeps SC-003's follow-up categories free of expected clarifications.

**Consequence**: The test set's `content_hash` changes. Runs from before the edit can't be
compared with runs after it, so the v3 baseline is a new run (spec Edge Cases).

## R8. How acceptance is judged

**Decision**:
- Two new runs on the edited test set with the local vLLM target (`qwen3-8b-nothink`,
  seed 0): `--prompt-version v3` and the default (v4).
- A Python helper in quickstart.md reads both run files and prints the SC-001 to SC-006
  figures, as 008-clarification-outcome's quickstart did:
  - SC-004 is a turn-by-turn diff of scored statuses, keyed by `(conversation_id,
    turn_index)`, leaving out the turns whose expectation this feature changed;
  - SC-006 reuses 008's label regex.
- The results go in `results.md`.

**Rationale**: A `compare-conversations` command would be new code used once, which
Principle VII rules out. The helper reads only recorded run files, so it can be re-run
(Principle I).

**Alternative considered**: Extend `compare` to conversation runs. Deferred until a second
need appears.
