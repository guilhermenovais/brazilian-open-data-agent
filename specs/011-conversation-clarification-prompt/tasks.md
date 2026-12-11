---

description: "Task list for 011-conversation-clarification-prompt"
---

# Tasks: Conversation Prompt v4 with the Clarification Rule

**Input**: Design documents from `/specs/011-conversation-clarification-prompt/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/ (prompt-v4.md, conversation-prompt-version.md, conversation-grading.md), quickstart.md

**Tests**: Included. The plan's Constitution Check (Principle IV) and quickstart §1 list the tests that document each rule. Write each test first and see it fail before the implementation task that follows it.

**Organization**: Tasks are grouped by user story. US1–US3 are all delivered by the one `system_v4.md` artifact: US1 creates the whole file (all 18 rules, since a prompt version is one immutable artifact), and US2/US3 add the tests and test-set data that pin their rules. US4 adds the runner-side selection, recording and grading.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1–US4)

## Path Conventions

Single project: `src/qa_agent/`, `src/testset_runner/`, `src/web_ui/`, `tests/unit/`, `tests/contract/`, `data/` at the repository root.

---

## Phase 1: Setup

**Purpose**: Confirm a green baseline so later failures are attributable to this feature.

- [X] T001 Activate `.venv`, run `pytest tests/contract tests/unit -q` and `pyright src/` from the repo root, and confirm both are green before any change (record any pre-existing failure in `specs/011-conversation-clarification-prompt/results.md` under a "Baseline" heading rather than fixing it here)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The one constant every later phase imports.

- [X] T002 Add `DEFAULT_CONVERSATION_PROMPT_VERSION: str = "v4"` next to `DEFAULT_PROMPT_VERSION` in `src/qa_agent/prompt_loader.py`, and rewrite the module docstring's last paragraph: `v2` (default) is the standalone `answer_question` prompt; `v3` is the earlier conversational prompt, still selectable; `v4` (`DEFAULT_CONVERSATION_PROMPT_VERSION`) is the conversational `answer_turn` default: v3's rules with v2's clarification, no-substitute and outcome rules (011 research R1). Nothing reads the constant yet.

**Checkpoint**: Foundation ready.

---

## Phase 3: User Story 1 - In a chat, the agent asks instead of guessing the measure (Priority: P1) 🎯 MVP

**Goal**: `system_v4.md` exists and is what `answer_turn` (web UI chat) renders and logs by default, so an ambiguous measure question gets a clarifying question with outcome `needs_clarification`.

**Independent Test**: `pytest tests/unit/qa_agent/test_prompt_loader.py tests/unit/qa_agent/test_settings.py tests/contract/qa_agent/test_answer_turn.py`; then quickstart §6 (web UI, new chat, `clarification-03` turn 1 → Portuguese question listing autorizado/empenhado/liquidado/pago, no amounts, log line `"outcome": "needs_clarification"`, `"prompt_version": "v4"`).

### Tests for User Story 1 ⚠️

- [X] T003 [P] [US1] In `tests/unit/qa_agent/test_prompt_loader.py`, add v4 provenance tests using the existing `_normalized_rules` helper (see contracts/prompt-v4.md "Rule provenance"): `test_v4_keeps_v3_general_rules` (v4 rules 1, 2, 3, 6, 7 equal v3's), `test_v4_has_v2_clarification_and_no_substitute_rules` (v4 rules 4, 5 equal v2's), `test_v4_outcome_rule_widens_only_needs_clarification` (v4 rule 8 equals v2 rule 8 except the `"needs_clarification"` item, which mentions rules 4, 11 and 18 and says the reply has no dataset values), `test_v4_keeps_every_v3_conversation_rule` (v4 rules 9–16 equal v3's, and the `Conversa:` intro sentence equals v3's), a test that v3's "escolha a interpretação mais razoável" sentence is absent from v4 rule 4, a test that v4 contains no dataset, column or file name (e.g. none of `orcamentos`, `tb_geral`, `.csv`, `AEB`), and a test that `render(briefing, "v4")` fills `{briefing}` exactly as for v3. Update the pinned lists at lines ~94 and ~109–110 to `["v1", "v2", "v3", "v4"]` and `"unknown prompt version 'v9' (available: v1, v2, v3, v4)"`. Leave the v1 SHA pin test untouched.
- [X] T004 [P] [US1] In `tests/unit/qa_agent/test_settings.py`, update the `"v1, v2, v3"` assertion (line ~25) to `"v1, v2, v3, v4"`, and add tests: `AgentSettings().conversation_prompt_version == "v4"` with `QA_AGENT_CONVERSATION_PROMPT_VERSION` unset (use `monkeypatch.delenv(..., raising=False)`); env `QA_AGENT_CONVERSATION_PROMPT_VERSION=v3` gives `"v3"`; an unknown value (`"v9"`, by kwarg and by env) raises `pydantic.ValidationError`; `QA_AGENT_PROMPT_VERSION=v1` leaves `conversation_prompt_version == "v4"` and `QA_AGENT_CONVERSATION_PROMPT_VERSION=v3` leaves `prompt_version == "v2"` (the two fields are independent).
- [X] T005 [P] [US1] In `tests/contract/qa_agent/test_answer_turn.py`, replace every assertion that the rendered system prompt or the `ConversationLogContext.prompt_version` is `"v3"` with: by default `answer_turn` renders the v4 prompt (system prompt equals `prompt_loader.render(briefing, "v4")`) and the run-log entry's `conversation.prompt_version == "v4"`; with `AgentSettings(conversation_prompt_version="v3")` it renders v3 and logs `"v3"`; the rendered prompt and the logged version always come from the same settings value. Remove any import of `CONVERSATION_PROMPT_VERSION`.

### Implementation for User Story 1

- [X] T006 [US1] Create `src/qa_agent/prompts/system_v4.md` per contracts/prompt-v4.md and research R1–R3: copy `system_v3.md` as the base; replace rules 4 and 5 with v2's rules 4 and 5 verbatim (from `src/qa_agent/prompts/system_v2.md`); replace rule 8 with v2's rule 8 verbatim except its `"needs_clarification"` item, which becomes the contract's widened text ("em vez de responder, a resposta pede ao usuário uma informação que falta ou que é ambígua — a medida de valor (regra 4), o que ainda falta depois de um pedido de esclarecimento (regra 11) ou o assunto de uma mensagem que não pode ser completada com a conversa (regra 18). Essa resposta não contém nenhum valor obtido da base de dados nem valores de respostas anteriores."); keep rules 1–3, 6, 7, the `Conversa:` intro and rules 9–16 byte-identical to v3; append rule 17 (apply rule 4 to the completed question per rule 10; an inherited measure such as "e em 2013?" after a question about the paid value is not ambiguous; a continuation whose own wording is ambiguous, such as "e o orçamento de 2013?", is ambiguous even if a measure was settled earlier) and rule 18 (a message depending on context the conversation doesn't provide, such as "e em 2016?" as first message: don't guess, ask what it refers to, no values, classify as "needs_clarification") using the contract's Portuguese wording; keep the `{briefing}` placeholder where v3 has it. Do NOT modify `system_v1.md`, `system_v2.md` or `system_v3.md`. Makes T003 pass.
- [X] T007 [US1] In `src/qa_agent/settings.py`, add `conversation_prompt_version: str = Field(default=DEFAULT_CONVERSATION_PROMPT_VERSION, description="Prompt version for conversational turns (answer_turn); default v4")` to `AgentSettings`, importing the constant from `qa_agent.prompt_loader`, and extend the existing `prompt_version` `field_validator` (which calls `check_version`) to cover both fields. Env var follows from the existing `QA_AGENT_` prefix. Makes T004 pass.
- [X] T008 [US1] In `src/qa_agent/capabilities.py`, delete `CONVERSATION_PROMPT_VERSION = "v3"` (line ~66) and in `answer_turn` use `settings.conversation_prompt_version` for both `ConversationLogContext(prompt_version=...)` (line ~122) and `_answer_with_selection(..., prompt_version=...)` (line ~145). Leave `answer_question` and `_answer_with_selection`'s `prompt_version=None` default untouched (FR-013). Update any docstring/comment there that says conversational turns use v3.
- [X] T009 [US1] In `src/testset_runner/conversation_runner.py`, replace `from qa_agent.capabilities import CONVERSATION_PROMPT_VERSION` (line ~21) with `from qa_agent.prompt_loader import DEFAULT_CONVERSATION_PROMPT_VERSION`, and make it the default of `run_conversations(..., prompt_version=...)` (line ~50). No other change in this file yet (grading is US4). Makes T005 pass together with T008.
- [X] T010 [P] [US1] Update `src/web_ui/cli.py` module docstring (line ~13): chat messages use `AgentSettings.conversation_prompt_version` (`v4` unless `QA_AGENT_CONVERSATION_PROMPT_VERSION` is set); `--prompt-version` validates and sets the standalone version only. In `tests/unit/web_ui/test_cli.py` (line ~244), update the expected error to `"Error: unknown prompt version 'v9' (available: v1, v2, v3, v4)."`. No new flag.
- [X] T011 [US1] Run `pytest tests/contract tests/unit -q` and `pyright src/`; fix anything still referencing `CONVERSATION_PROMPT_VERSION` or pinning `v1, v2, v3` (e.g. `tests/unit/testset_runner/test_cli.py` line ~358 → `(available: v1, v2, v3, v4).`). Confirm `tests/contract/qa_agent/test_standalone_unchanged.py` passes with no edits.

**Checkpoint**: The web UI and `run-conversations` now use v4 by default; US1 is demonstrable via quickstart §6.

---

## Phase 4: User Story 2 - The person answers the clarifying question and gets the answer (Priority: P1)

**Goal**: Rule 18 and the widened rule 8 are pinned by tests, and the test set expects `needs_clarification` (not `none`) for re-asks and subject-less fresh-chat follow-ups.

**Independent Test**: `pytest tests/unit/qa_agent/test_prompt_loader.py tests/unit/testset_runner/test_conversation_loader.py`; in a live v4 run, `clarification-03` turn 2 returns 131995537 (`full`), and `clarification-insufficient-01` t2 / `fresh-chat-follow-up-01`/`-02` t1 return `needs_clarification` with no amount.

### Tests for User Story 2 ⚠️

- [X] T012 [P] [US2] In `tests/unit/qa_agent/test_prompt_loader.py`, add `test_v4_asks_when_a_message_cannot_be_completed`: v4 rule 18 exists, mentions a message that depends on context the conversation doesn't offer, says not to guess, and says to classify as `"needs_clarification"`; and v4 rule 8's `needs_clarification` item names rule 11 (re-ask after an incomplete reply).
- [X] T013 [P] [US2] In `tests/unit/testset_runner/test_conversation_loader.py`, add a test that loads the real `data/testsets/conversations/orcamentos-aeb-csv-conversations.json` with `ConversationTestsetLoader` and asserts: `clarification-insufficient-01` turn 2 has `expected_outcome == "needs_clarification"`; `fresh-chat-follow-up-01` turn 1 and `fresh-chat-follow-up-02` turn 1 have `expected_outcome == "needs_clarification"`; `clarification-03` turn 2 still has `expected == "131995537"`.

### Implementation for User Story 2

- [X] T014 [US2] In `data/testsets/conversations/orcamentos-aeb-csv-conversations.json`, change `expected_outcome` from `"none"` to `"needs_clarification"` on `clarification-insufficient-01` turn 2, `fresh-chat-follow-up-01` turn 1 and `fresh-chat-follow-up-02` turn 1. Update those three conversations' `description` texts so they no longer say "outcome none"/"recusada como vaga" but "pedir esclarecimento (needs_clarification)". Preserve the file's existing JSON formatting (indentation, `ensure_ascii=False`). Makes T013 pass for these turns.

**Checkpoint**: US2's expectations are in the test set; rule 18 is pinned.

---

## Phase 5: User Story 3 - Follow-ups that inherit a measure are not re-asked (Priority: P1)

**Goal**: Rule 17 is pinned by a test, and a new conversation scores a follow-up that switches to an ambiguous wording.

**Independent Test**: `pytest tests/unit/qa_agent/test_prompt_loader.py tests/unit/testset_runner/test_conversation_loader.py`; in a live v4 run, no turn in `follow-up-*`, `standalone-after-unrelated` or `long-conversation` reports `needs_clarification` (SC-003), and `clarification-follow-up-01` t2 does.

### Tests for User Story 3 ⚠️

- [X] T015 [P] [US3] In `tests/unit/qa_agent/test_prompt_loader.py`, add `test_v4_applies_clarification_to_the_completed_question`: v4 rule 17 exists, references rule 4 and rule 10, says an inherited measure is not ambiguous, and says a continuation with ambiguous wording of its own is ambiguous.
- [X] T016 [P] [US3] In `tests/unit/testset_runner/test_conversation_loader.py`, extend the real-test-set test (or add one): the file has 20 conversations; `clarification-follow-up-01` exists with category `clarification-follow-up`, turn 1 message `"Quanto foi pago pela AEB em 2012?"`, `expected == "135986119"`, not scored; turn 2 message `"e o orçamento de 2013?"`, `expected_outcome == "needs_clarification"`, scored.

### Implementation for User Story 3

- [X] T017 [US3] Append to `data/testsets/conversations/orcamentos-aeb-csv-conversations.json` the new conversation exactly as given in data-model.md: `{"id": "clarification-follow-up-01", "category": "clarification-follow-up", "description": "A follow-up that switches from a settled measure to an ambiguous wording is asked about (011 US3 scenario 3).", "turns": [{"message": "Quanto foi pago pela AEB em 2012?", "expected": "135986119", "source": "dados_gerais/tb_geral.csv", "scored": false}, {"message": "e o orçamento de 2013?", "expected_outcome": "needs_clarification"}]}`. Do not touch any `follow-up-*`, `standalone-after-unrelated` or `long-conversation` conversation. Makes T016 pass.

**Checkpoint**: All three prompt-behavior stories are pinned in tests and data.

---

## Phase 6: User Story 4 - The conversation runner measures clarifications (Priority: P2)

**Goal**: `run-conversations` takes `--prompt-version` (default v4, env `QA_AGENT_CONVERSATION_PROMPT_VERSION`), refuses unknown versions before replaying, records the resolved version, scores `clarification-03` turn 1, and grades `none`/`needs_clarification` turns with the standalone amount check.

**Independent Test**: `pytest tests/unit/testset_runner/test_matcher.py tests/unit/testset_runner/test_cli.py tests/contract/testset_runner/test_run_conversations.py`; quickstart §2 (`--prompt-version v9` → error, exit 1, no run file).

### Tests for User Story 4 ⚠️

- [X] T018 [P] [US4] In `tests/unit/testset_runner/test_matcher.py`, add `grade_outcome` tests per contracts/conversation-grading.md: outcomes differ → `"not_matched"`; `needs_clarification`/`needs_clarification` with "Você quer o valor autorizado, empenhado, liquidado ou pago em 2005?" → `"matched"`; same with "… antes vimos R$ 206.805.295 …" → `"not_matched"`; same with "… do satélite Amazônia-1 em 2005?" → `"matched"`; `none`/`none` with "Não há dados para 2025, nem 12,5% …" → `"not_matched"`; `none`/`none` with "A base cobre de 2000 a 2019." → `"matched"`; `full`/`full` → `"matched"` (no amount check for full/partial). Keep every existing `DeterministicMatcher.grade` test unchanged.
- [X] T019 [P] [US4] In `tests/contract/testset_runner/test_run_conversations.py`, add contract tests using the existing scripted answerer: the six `needs_clarification`/`none` rows of the contracts/conversation-grading.md table produce the listed `TurnResult.status`; a `full` turn with `expected` containing the number stays `matched`; `run_conversations` called without `prompt_version` records `"v4"` on `ConversationRun.prompt_version`, and with `prompt_version="v3"` records `"v3"`; `target.prompt_version` stays `None`.
- [X] T020 [P] [US4] In `tests/unit/testset_runner/test_cli.py`, add `run-conversations` tests (stub the answerer/runner as the existing `run-conversations` tests do): no flag and no env → answerer built with `conversation_prompt_version=None` and `run_conversations` receives `prompt_version="v4"`; `--prompt-version v3` → `"v3"` passed and summary line ends `prompt: v3`; env `QA_AGENT_CONVERSATION_PROMPT_VERSION=v3` without the flag → `"v3"`; flag wins over env; `QA_AGENT_PROMPT_VERSION=v1` alone does not affect it; `--prompt-version v9` → stderr `Error: unknown prompt version 'v9' (available: v1, v2, v3, v4).`, exit 1, the test set loader and `run_conversations` are never called and no file is written. Confirm the standalone `run --prompt-version` tests are unchanged.
- [X] T021 [P] [US4] In `tests/contract/qa_agent/test_clarification_outcome.py`, next to `test_008_us4_3_answerer_rejects_unknown_version` and `test_008_us4_answerer_exposes_resolved_version` (lines ~80–98) and following their monkeypatch/`logs` setup, add: `QaAgentQuestionAnswerer("m", conversation_prompt_version="v3", **logs).conversation_prompt_version == "v3"`; the default resolves to `"v4"` (with `QA_AGENT_CONVERSATION_PROMPT_VERSION` unset); `QaAgentQuestionAnswerer("m", conversation_prompt_version="v9")` raises `UnknownPromptVersionError` before any settings, selector or logger is built; `prompt_version` still resolves to `"v2"` when only `conversation_prompt_version` is given.
- [X] T022 [P] [US4] In `tests/unit/testset_runner/test_conversation_loader.py`, extend the real-test-set test: `clarification-03` turn 1 is scored (`scored` is not `False`) and has `expected_outcome == "needs_clarification"`.

### Implementation for User Story 4

- [X] T023 [US4] In `src/testset_runner/matcher.py`, add public `grade_outcome(expected_outcome: Outcome, agent_outcome: Outcome | None, answer: str) -> Literal["matched", "not_matched"]` with the contract's three steps (outcomes differ → `not_matched`; `expected_outcome in _NO_AMOUNT_OUTCOMES and contains_amount(answer)` → `not_matched`; else `matched`) and a docstring citing 011 research R6 / 008 FR-014. Refactor `DeterministicMatcher.grade` rules 2–3 to call it (rule 1 and rule 4 unchanged), leaving `contains_amount` and `_NO_AMOUNT_OUTCOMES` unchanged. Makes T018 pass; existing matcher tests must stay green.
- [X] T024 [US4] In `src/testset_runner/conversation_runner.py` `_score`, replace the plain `result.outcome == turn.expected_outcome` check with `grade_outcome(turn.expected_outcome, result.outcome, result.answer)`; keep the `expected` numeric grade and the worst-of ordering (`not_matched < needs_review < matched`) unchanged. Makes T019's grading rows pass.
- [X] T025 [US4] In `src/qa_agent/answerer.py`, add keyword-only `conversation_prompt_version: str | None = None` to `QaAgentQuestionAnswerer.__init__`: call `check_version` on it (when not `None`) alongside the existing `prompt_version` check, before any settings, selector or logger is built; pass it to `AgentSettings` only when not `None`; add a `conversation_prompt_version` property returning `settings.conversation_prompt_version`. Update the docstring at line ~72 that says turns use `CONVERSATION_PROMPT_VERSION`. Do not change the `QuestionAnswerer` or `ConversationalAnswerer` Protocols. Makes T021 pass.
- [X] T026 [US4] In `src/testset_runner/cli.py`, add `--prompt-version` to the `run-conversations` subparser (default `None`, help: conversational prompt version, env `QA_AGENT_CONVERSATION_PROMPT_VERSION`, default v4). In `_run_conversations`: resolve flag → env `QA_AGENT_CONVERSATION_PROMPT_VERSION` → `None`; build the answerer with `conversation_prompt_version=` that value **before** loading the test set; on `UnknownPromptVersionError` print `Error: {exc}.` to stderr and return exit code 1; pass `prompt_version=answerer.conversation_prompt_version` to `run_conversations`. Keep the summary line format `History limit: N characters; prompt: <version>`. Update the module docstring (line ~14) that says conversation turns always use v3. Leave `run`'s `--prompt-version` untouched. Makes T020 pass.
- [X] T027 [US4] In `data/testsets/conversations/orcamentos-aeb-csv-conversations.json`, on `clarification-03` turn 1 remove `"scored": false` and add `"expected_outcome": "needs_clarification"`; leave turn 2 (`"expected": "131995537"`) unchanged; update the conversation's `description` to say turn 1 should ask which measure (autorizado/empenhado/liquidado/pago) and turn 2 expects the paid sum. Makes T022 pass.

**Checkpoint**: All four stories are implemented and the deterministic gate covers them.

---

## Phase 7: Polish & Acceptance

**Purpose**: CI gate, live acceptance runs, results record.

- [X] T028 Run quickstart §1: `pytest tests/contract tests/unit -v` and `pyright src/` all green; `grep -rn "CONVERSATION_PROMPT_VERSION\b" src tests` returns only `DEFAULT_CONVERSATION_PROMPT_VERSION` hits.
- [X] T029 Run quickstart §4: `git diff main -- src/qa_agent/prompts/system_v1.md src/qa_agent/prompts/system_v2.md src/qa_agent/prompts/system_v3.md data/testsets/orcamentos-aeb-csv.json data/testsets/orcamentos-aeb-csv-10.json data/briefings/` is empty and `tests/contract/qa_agent/test_standalone_unchanged.py` passes (FR-013, SC-007).
- [X] T030 Run quickstart §5: every file in `data/conversation_runs/` loads as `ConversationRun` (the four 2026-10-23 runs print `v3`) and every line of `data/logs/qa_agent_runs.jsonl` loads as `AgentRunLogEntry` (SC-008).
- [X] T031 Run quickstart §2 against the CLI: `--prompt-version v9` prints the error, exits 1, and creates no new file in `data/conversation_runs/` (US4 AC5).
- [X] T032 Run quickstart §3 against local vLLM (`qwen3-8b-nothink`, `localhost:8000/v1`, seed 0, `QA_AGENT_CONVERSATION_PROMPT_VERSION` unset): one `run-conversations --prompt-version v3` run, then one default (v4) run on the edited test set; run the judging helper and check SC-001–SC-006 against the quickstart table. Both runs must share `content_hash`. Do not re-run or loosen grading on failure: a failure means a new prompt version and a new pair of runs (spec Assumptions).
- [X] T033 Run quickstart §6 web UI spot check with `python -m web_ui.cli --port 8001` (vLLM holds 8000): `clarification-03` turn 1 → clarifying question, log `needs_clarification` / `v4`; reply "o valor pago" → R$ 131.995.537, `full`.
- [X] T034 Write `specs/011-conversation-clarification-prompt/results.md`: both run IDs, model/seed, `content_hash`, the helper output, the SC-001–SC-008 pass/fail table, the web UI spot-check result, and any notes (e.g. SC-006 hits checked by hand).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)** → **Foundational (Phase 2)** → **US1 (Phase 3)** → US2, US3, US4 → **Polish (Phase 7)**.
- US2 and US3 depend on US1 (they test rules in `system_v4.md`, created in T006).
- US4 depends on US1 (T025 needs the `AgentSettings.conversation_prompt_version` field from T007; T019's default-`v4` assertion needs T009). It does not depend on US2/US3.
- Polish T032 (acceptance runs) needs all of US1–US4, since the judged test set includes every FR-012 edit.

### Within each story

- Tests first and failing, then implementation.
- US1: T006 → T007 → T008 → T009 (T008 and T009 together switch the default; T011 last).
- US4: T023 → T024; T025 → T026.

### Same-file sequencing (no [P] across these)

- `tests/unit/qa_agent/test_prompt_loader.py`: T003 → T012 → T015.
- `tests/unit/testset_runner/test_conversation_loader.py`: T013 → T016 → T022.
- `data/testsets/conversations/orcamentos-aeb-csv-conversations.json`: T014 → T017 → T027.
- `src/testset_runner/conversation_runner.py`: T009 → T024.

### Parallel Opportunities

- US1 tests T003, T004, T005 in parallel (different files); T010 in parallel with T006–T009.
- After US1: US2, US3 and US4 can proceed in parallel, respecting the same-file chains above.
- US4 tests T018–T022 in parallel (different files).
- Polish T029, T030, T031 in parallel after T028.

---

## Parallel Example: User Story 1

```bash
Task: "Add v4 provenance tests in tests/unit/qa_agent/test_prompt_loader.py"        # T003
Task: "Add conversation_prompt_version tests in tests/unit/qa_agent/test_settings.py" # T004
Task: "Switch answer_turn contract tests to v4 default in tests/contract/qa_agent/test_answer_turn.py" # T005
```

## Parallel Example: User Story 4

```bash
Task: "grade_outcome tests in tests/unit/testset_runner/test_matcher.py"                   # T018
Task: "Amount-check and version-record tests in tests/contract/testset_runner/test_run_conversations.py" # T019
Task: "run-conversations --prompt-version tests in tests/unit/testset_runner/test_cli.py"   # T020
Task: "QaAgentQuestionAnswerer conversation_prompt_version tests"                           # T021
```

---

## Implementation Strategy

### MVP (User Story 1 only)

1. Phase 1 → Phase 2 → Phase 3.
2. Validate: CI gate green; quickstart §6 web UI shows a clarifying question for `clarification-03` turn 1, logged as `v4`.
3. The web UI already stops guessing at this point; the runner records `v4` by default.

### Incremental Delivery

1. US1 → web UI behavior fixed (MVP).
2. US2 + US3 → test set and tests pin the re-ask, fresh-chat and inherited-measure rules.
3. US4 → runner can select v3/v4, grades with the amount check, scores `clarification-03` turn 1.
4. Polish → v3 and v4 acceptance runs, `results.md`.

---

## Notes

- `system_v4.md` is immutable once committed (Eng. Principle 8): after acceptance any change is a `system_v5.md`.
- Never edit `system_v1.md`–`system_v3.md`, the standalone testsets or the briefing in this feature.
- Commit after each phase checkpoint.
