---

description: "Task list for 012 — Ambiguity Check Before Answering (Measure and Entity)"
---

# Tasks: Ambiguity Check Before Answering (Measure and Entity)

**Input**: Design documents from `/specs/012-measure-ambiguity-check/`

**Prerequisites**: plan.md, spec.md, research.md (R1–R14), data-model.md, contracts/ (ambiguity-check, check-resources, paths-and-records, hyphen-matching), quickstart.md

**Tests**: Included. The plan and Principle IV require them (rule cases from the spec, byte-parity with the frozen prototype, contract tests with `FunctionModel`, SC-008 and SC-010 tests). No test calls a live model.

**Organization**: Tasks are grouped by user story. Priorities: US1, US2, US3, US5 and US6 are P1; US4 is P2. Stories are ordered by dependency: US1 (MVP) → US2 → US3 → US6 → US5 → US4.

**Frozen inputs (never edit)**: `src/qa_agent/prompts/system_v1.md`–`system_v4.md`, `src/testset_runner/matcher.py` grading rules, `data/testsets/orcamentos-aeb-csv.json`, `data/testsets/orcamentos-aeb-csv-10.json`, `specs/012-measure-ambiguity-check/evidence/*`. The rule must reproduce `evidence/frozen_rule_v2.py` + `frozen_rule_v3.py` exactly. Do not re-tune it (spec Assumptions).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: The user story the task belongs to (US1…US6)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Resource files and packaging that every story reads.

- [X] T001 Add `"ambiguity_resources/*.json"` to the `qa_agent` entry of `[tool.setuptools.package-data]` in `pyproject.toml`, giving `qa_agent = ["prompts/*.md", "ambiguity_resources/*.json"]`; then reinstall with `pip install -e ".[dev]"`
- [X] T002 [P] Create `src/qa_agent/ambiguity_resources/words_pt_v1.json` exactly as in data-model.md "Word file": `indefinite` = `["uma","um","alguma","algum"]` (frozen `INDEF`), `demonstrative` = the 14 frozen `DEMONST` forms in data-model.md's order, `list_joiner` = `{"separator": ", ", "last": " ou "}`, and `replies.ask_subject` / `ask_measure` / `ask_entity` with the exact Portuguese texts of research R7 (`ask_measure` uses only `{measures}`, `ask_entity` uses only `{labels}`, and no template contains a digit). Copy the lists from `specs/012-measure-ambiguity-check/evidence/frozen_rule_v2.py` / `frozen_rule_v3.py` and check them against those files
- [X] T003 [P] Create `src/qa_agent/ambiguity_resources/check_prompts_v1.json` with the shape in data-model.md "Check prompt file". `measure`: `tool_name` `classificar`, `tool_description` "Classificação da pergunta", `system` with the `{measure_section}` slot, `fields.termos_de_medida` (slot `{longest_wording_example}`), `fields.assunto_na_mensagem` (slot `{subject_parts}`), and `fields.contexto_suficiente` / `fields.medida` copied **verbatim** from `evidence/frozen_rule_v2.py`. `reference`: `tool_name` `extrair`, `tool_description` "Referências da mensagem", `system` with `{domain_summary}` and `{reference_scope}`, and `fields.mencoes` with `{reference_scope}`, `{reference_examples}` and `{reference_exclusions}`. Every non-slot character must equal the frozen `SYS1`/`SYS2` and field-description strings once the slots are filled with the sidecar values (T004)
- [X] T004 [P] Create `data/briefings/orcamentos-aeb-csv.ambiguity.json` exactly as the JSON block in data-model.md "Dataset vocabulary": `measure_section_heading` "Qual medida a pergunta pede", `ambiguous_wordings` `["orçamento","valor do orçamento","recursos"]`, the 4 `measure_names`, `names_source` `dados_gerais/tb_geral.csv`, `period_field` `data_ano`, `entity_fields` for `nome_acao` (label `ação`, nouns `ação, ações, atividade, projeto, iniciativa`) and `nome_programa` (label `programa`, nouns `programa, programas`), and the 6 `prompt_slots`. Check that `## Qual medida a pergunta pede` exists in `data/briefings/orcamentos-aeb-csv.md`, and that `names_source` exists under the dataset folder and has columns `data_ano`, `nome_acao` and `nome_programa`
- [X] T005 [P] Create the parity fixture `tests/fixtures/qa_agent/frozen_check_v3.json` by running the frozen prototype's definitions from `specs/012-measure-ambiguity-check/evidence/frozen_rule_v2.py` (importing it with `sys.path` pointing at `evidence/`, with no model call) against the current `data/briefings/orcamentos-aeb-csv.md`. Store: `SYS1`, `SYS2`, the two tool names and descriptions, both output tools' JSON parameter schemas exactly as the frozen code sends them, `AMBIG`, `NOUNS`, `DEMONST`, `INDEF` and `FIELDS`. Commit the generation snippet as a comment-free `"_generated_by"` string key in the same file

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The models, config, loaders and model-construction seam every story uses.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T006 Create `src/qa_agent/ambiguity.py` (no `pydantic_ai` import; Eng. 1) with the resource side only:
  - `AmbiguityCheckConfig(BaseModel, frozen=True)`: `enabled: bool = True`, `prompts: str = "v1"`, `words: str = "pt_v1"`. Validators fail if `ambiguity_resources/check_prompts_<prompts>.json` or `ambiguity_resources/words_<words>.json` doesn't exist (checked via `importlib.resources`).
  - `EntityField`, `CheckVocabulary` (`extra="forbid"`): validation as in data-model.md. `measure_names` has ≥ 2 items when `ambiguous_wordings` is non-empty. `names_source` and `period_field` are required only when `entity_fields` is non-empty. Derived (not stored): `ambiguous_normalized` (normalized wordings) and `nouns_normalized` (normalized union of all fields' nouns).
  - `CheckWords` (indefinite, demonstrative, list_joiner, replies) and `CheckPrompts` (per-call `tool_name`, `tool_description`, `system`, `fields: dict[str, str]`).
  - `load_words(name)` and `load_check_prompts(name)`: `functools.cache`d and read with `importlib.resources`, mirroring `load_stopwords` in `src/data_access/text_matching.py`.
  - `CheckVocabularySource` protocol, `FileCheckVocabularySource(briefings_root).get(key)` reading `<briefings_root>/<key>.ambiguity.json`, and `CheckVocabularyNotFoundError(key)` (mirror `BriefingSource`/`FileBriefingSource`).
  - `normalize` reused from `data_access.text_matching` (no new normalization).
- [X] T007 Add the check result models to `src/qa_agent/models.py`, per data-model.md "New models":
  - `CheckDecision = Literal["ask_subject","ask_measure","ask_entity","answer","check_failed"]` and `ASK_DECISIONS` (frozenset of the three `ask_*`).
  - `MeasureReading`: `termos_de_medida: list[str]`, `assunto_na_mensagem: bool`, `contexto_suficiente: bool`, `medida: Literal["indicada","herdada","ambigua","nao_se_aplica"]`.
  - `ReferenceReading`: `mencoes: list[str]`.
  - `ReferenceResolution`: `reference: str`, `kind: Literal["not_literal","bare","indefinite","exact","matches"]`, `match_count: int | None = None` ("set only for `matches`"), `fields: list[str] = []`, and properties `identified` (`kind == "exact"` or `matches` with `match_count == 1`) and `several` (`matches` with `match_count > 1`).
  - `AmbiguityCheckResult`: `decision: CheckDecision`, `measure_reading: MeasureReading | None` ("`None` only if the measure call failed"), `counted_measure_words: list[str] = []`, `references: list[ReferenceResolution] | None = None` ("`None` when the reference call did not run"), `failure: FailureDetail | None = None` ("set only with `check_failed`").
  - `QuestionAnsweringResult.ambiguity: AmbiguityCheckResult | None = None`.
  - `AgentRunLogEntry.ambiguity: AmbiguityCheckResult | None = None` and `AgentRunLogEntry.prompt_version: str | None = None` (`ConversationLogContext.prompt_version` stays).
- [X] T008 Add `ambiguity_check: AmbiguityCheckConfig = Field(default_factory=AmbiguityCheckConfig)` to `AgentSettings` in `src/qa_agent/settings.py`, with no env var on the settings object (like `text_matching`). Leave the prompt-version fields alone; US5 collapses them
- [X] T009 In `src/qa_agent/agent_factory.py`, extract the provider/model construction out of `build_agent` into `build_model(settings) -> Model`, used by `build_agent` with no behavior change. Add `build_check_agent(settings, output_type, *, tool_name, tool_description)` returning `Agent(model=build_model(settings), output_type=ToolOutput(output_type, name=tool_name, description=tool_description), instrument=settings.instrument)` with no tools (research R2)
- [X] T010 [P] Unit tests for loaders, config and vocabulary validation in `tests/unit/qa_agent/test_ambiguity_resources.py`:
  - `load_words("pt_v1")` and `load_check_prompts("v1")` load;
  - an unknown name raises in `AmbiguityCheckConfig(prompts="v9")` / `(words="xx")`;
  - `FileCheckVocabularySource` reads the real sidecar and raises `CheckVocabularyNotFoundError` for a missing key;
  - the `CheckVocabulary` validation rules from T006, one test each;
  - shipped-file rules from contracts/check-resources.md: no reply template contains a digit; `ask_measure` uses only `{measures}` and `ask_entity` only `{labels}`; the generic files contain no "AEB"/"MCTIC" and no column name of `orcamentos-aeb-csv`.
- [X] T011 [P] Add a test to `tests/unit/qa_agent/test_settings.py` that `AgentSettings(model_name="m").ambiguity_check == AmbiguityCheckConfig()` and is enabled

**Checkpoint**: Resources load and validate, models exist, and `build_model`/`build_check_agent` are available. `pytest tests/unit tests/contract` is still green.

---

## Phase 3: User Story 1 - An ambiguous value question gets a clarifying question, not a guess (Priority: P1) 🎯 MVP

**Goal**: On the conversational path, a message whose only measure words are ambiguous ("valor do orçamento") gets the templated "which measure" reply, with outcome `needs_clarification` and no agent run. A message with no enough context gets the "what does it refer to" reply. Anything else goes to the agent unchanged.

**Independent Test**: With `FunctionModel`s, send `clarification-03` t1 through `answer_turn` as turn 1. The reply lists the four measure names, the outcome is `needs_clarification`, `steps == []`, the agent model is never called and the log line has `ambiguity.decision == "ask_measure"`.

### Tests for User Story 1 ⚠️ (write first, must fail)

- [X] T012 [P] [US1] Rule tests in `tests/unit/qa_agent/test_ambiguity_rule.py`, one per behavior, using the real sidecar and `words_pt_v1`:
  - `counted_measure_words` keeps only words that literally appear in the message (case- and accent-insensitive) and drops items empty after normalization;
  - `decide`: `contexto_suficiente=False` → `ask_subject` (even with ambiguous words); `["valor do orçamento"]` → `ask_measure`; `["orçamento","pago"]` → `answer` (US1 scenario 3); `["pago"]` → `answer`; `[]` (US1 scenario 4, "Quantas ações tiveram execução em 2010?") → `answer`; `references=None` never gives `ask_entity`;
  - `build_reply("ask_measure", ...)` equals "Sua pergunta pode se referir a valores diferentes: valor autorizado (dotação), valor empenhado, valor liquidado ou valor pago. Qual deles você quer saber?"; `build_reply("ask_subject", ...)` equals the template verbatim;
  - `testset_runner.matcher.contains_amount` is `False` for both replies, and neither contains a digit.
- [X] T013 [P] [US1] Rendering byte-parity tests in `tests/unit/qa_agent/test_ambiguity_resources.py` (contracts/check-resources.md "Byte-parity"): with `prompts=v1`, `words=pt_v1`, the real sidecar and the real briefing, `render_check_calls` produces a measure system text equal to fixture `SYS1`, the frozen tool name and description, and an output model whose `model_json_schema()` equals the frozen schema (properties, descriptions, types, `required`, the `medida` enum). Normalized ambiguous wordings equal `AMBIG`. Also test that a missing heading and a leftover `{identifier}` after substitution each raise, and that a literal `{` in a slot value is kept
- [X] T014 [P] [US1] Contract tests in `tests/contract/qa_agent/test_ambiguity_check.py` (all `FunctionModel`, built by patching `qa_agent.agent_factory.build_model` or through the `model_override` seam):
  - **Measure ask**: "Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?" with the measure reading `termos_de_medida=["valor do orçamento"]` and `contexto_suficiente=True` gives outcome `needs_clarification`, `steps == []`, a reply listing the four measure names, no agent request, and a usage-log line with `ambiguity.decision == "ask_measure"` and `ambiguity.counted_measure_words == ["valor do orcamento"]` (normalized).
  - **Indicating word wins**: `["orçamento","pago"]` → decision `answer`, and the agent runs and its answer is returned.
  - **Subject ask**: `contexto_suficiente=False` → `ask_subject`, and the reference call is not made.
  - **Measure call request shape**: the recorded request has the rendered system text as instructions, the message as the user prompt, exactly one output tool named `classificar`, and no function tools.
  - **Failure falls through**: the measure model raises → `check_failed` with `failure` set (secret redacted), the agent runs and the turn's outcome comes from the agent; same when the sidecar file is missing (point `briefings_root` at `tests/fixtures/qa_agent/no_briefings` or a tmp copy of the briefing without the sidecar).
  - **Check off**: `AmbiguityCheckConfig(enabled=False)` → no check request, and `ambiguity is None` on the result and on the log line.

### Implementation for User Story 1

- [X] T015 [US1] In `src/qa_agent/ambiguity.py`, add `counted_measure_words(message, words) -> list[str]` (contract: `[normalize(w) for w in words if normalize(w) and normalize(w) in normalize(message)]`), `decide(message, measure, references, vocabulary) -> CheckDecision` implementing FR-003 rules 1, 2 and 4 now plus 3a/3b as in contracts/ambiguity-check.md (rule 3 inputs come from US6; with `references=None` it can't fire), and `build_reply(decision, references, vocabulary, words) -> str` for the three `ask_*` decisions, joining lists with `list_joiner` ("a, b, c ou d"). For `ask_entity`, the involved fields are the union of `fields` over the references that fired 3a/3b, falling back to all checked fields, in vocabulary order
- [X] T016 [US1] In `src/qa_agent/ambiguity.py`, add `cut_measure_section(briefing_text, heading)` using the frozen regex `## <heading>\n(.*?)(?=\n## )` with DOTALL, first match, raising when absent; and `render_check_calls(prompts, vocabulary, briefing) -> (MeasureCall, ReferenceCall)`. Each call holds `system`, `tool_name`, `tool_description` and `output_model`, built with `pydantic.create_model` from fixed field names/types (`termos_de_medida`, `assunto_na_mensagem`, `contexto_suficiente`, `medida`; `mencoes`) and the rendered descriptions. Slot substitution is plain `str.replace` of each literal `{name}` from `vocabulary.prompt_slots` plus `measure_section`, not `str.format`. Raise if any `{identifier}` remains
- [X] T017 [US1] Create `src/qa_agent/ambiguity_check.py` with `run_check(message, *, history, selection, vocabulary_source, settings, model_override=None) -> AmbiguityCheckResult` per contracts/ambiguity-check.md:
  - load vocabulary, words and prompts, cut the section and render;
  - run the measure call with `build_check_agent(...)` and `agent.run_sync(message, instructions=<system>, message_history=_history_messages(history))`, reusing the agent's history-message helper (move it to a shared location if it is private to `capabilities.py`);
  - compute `counted_measure_words` and apply rules 1–2 of `decide`; for now, return `answer` when neither fires (the reference call arrives in US6);
  - wrap everything so it **never raises**: any exception → `decision="check_failed"` with `failure=describe_failure(exc, secrets=[settings.api_key], classify=classify)`, keeping readings obtained before the failure.
- [X] T018 [US1] In `src/qa_agent/capabilities.py`, add a private `_answer(message, *, history, log_context, selector, selection_logger, run_logger, settings, vocabulary_source, ...)`: `select_dataset` (failure → existing errored finalize, `ambiguity=None`); if `settings.ambiguity_check.enabled`, `run_check`; if the decision is in `ASK_DECISIONS`, return `_finalize(..., answer=build_reply(...), outcome="needs_clarification", steps=[], ambiguity=result, briefing_fingerprint=fingerprint(selection.briefing), prompt_version=..., log_context=...)`; otherwise call `_answer_with_selection(..., ambiguity=result)`. Make `answer_turn` delegate to `_answer` with `fit_history(...)`'s kept turns and its `ConversationLogContext`, and gain a required `vocabulary_source` keyword. `answer_question` is unchanged in this story
- [X] T019 [US1] In `src/qa_agent/capabilities.py`, give `_answer_with_selection` a keyword `ambiguity: AmbiguityCheckResult | None = None` passed through to `_finalize`; give `_finalize` `ambiguity` and `prompt_version` keywords that set `QuestionAnsweringResult.ambiguity`, `AgentRunLogEntry.ambiguity` and `AgentRunLogEntry.prompt_version`. The defaults must reproduce today's calls exactly, so the existing contract tests (`test_standalone_unchanged.py`, `test_multi_step.py`, …) stay green unchanged
- [X] T020 [US1] In `src/qa_agent/answerer.py`, build `FileCheckVocabularySource(briefings_root)` next to the briefing source, pass it to `answer_turn` as `vocabulary_source`, and update any other `answer_turn` call site and test helper (`tests/contract/qa_agent/test_answer_turn.py`, `tests/contract/qa_agent/test_clarification_outcome.py`) to pass a vocabulary source. Where those tests aren't about the check, pass `settings` with `AmbiguityCheckConfig(enabled=False)` so their scripted `FunctionModel` sequences are unchanged
- [X] T021 [US1] FR-015, measure part, in `data/testsets/conversations/orcamentos-aeb-csv-conversations.json`: `clarification-01` t1 ("Me fale sobre o orçamento.") gets `expected_outcome: "needs_clarification"`, and its `scored: false` and its `"none"` expectation are removed; `clarification-ignored-01` t1 gets `expected_outcome: "needs_clarification"` and its `scored: false` removed. Rewrite both conversations' descriptions to state the expected clarification. Change nothing else (`clarification-02` t1 stays unscored)
- [X] T022 [US1] Add assertions to `tests/unit/testset_runner/test_conversation_loader.py` for T021: both turns are scored and expect `needs_clarification`, `clarification-02` t1 is unchanged and unscored, and every other conversation's turns are unchanged. Assert that `data/testsets/orcamentos-aeb-csv.json` and `orcamentos-aeb-csv-10.json` content hashes equal their pre-012 values

**Checkpoint**: In the web UI (`python -m web_ui.cli --port 8001`), `clarification-03` t1 gets the "which measure" reply. All tests are green.

---

## Phase 4: User Story 2 - The answer to the clarifying question is answered (Priority: P1)

**Goal**: The reply to a clarifying question ("o valor pago") is not asked about again and is answered using the conversation.

**Independent Test**: Contract test: a two-turn conversation where turn 1 gets `ask_measure` and turn 2 ("o valor pago", measure reading with a measure word copied from turn 1) goes to the agent with the turn-1 exchange in its history.

### Tests for User Story 2 ⚠️

- [X] T023 [P] [US2] Rule tests in `tests/unit/qa_agent/test_ambiguity_rule.py`: FR-004 copied word ignored: message "o valor pago" with reading `["orçamento","valor pago"]` → counted `["valor pago"]` → `answer`; with reading `["orçamento"]` only → counted `[]` → `answer`; a different, complete question after a clarification (US2 scenario 2) is decided on its own words
- [X] T024 [P] [US2] Contract test in `tests/contract/qa_agent/test_ambiguity_check.py`: run `clarification-03` t1 then t2 ("o valor pago") through `answer_turn` with a recording `FunctionModel`. Turn 1 → `ask_measure`, no agent request. Turn 2 → `answer`: both check calls and the agent request receive turn 1's message and templated reply as history (the same text-only history messages), and the agent's answer is returned with outcome `full`

### Implementation for User Story 2

- [X] T025 [US2] Verify in `src/qa_agent/capabilities.py` that a templated reply is recorded as the turn's answer, so `fit_history` passes it to later turns like any agent answer (the web UI's `src/web_ui/chat_api.py` and `src/testset_runner/conversation_runner.py` build history from the returned `answer`). Fix only if T024 fails

**Checkpoint**: Replaying `clarification-03` with `FunctionModel`s asks on t1 and answers t2.

---

## Phase 5: User Story 3 - Follow-ups are asked about only when their own wording is ambiguous (Priority: P1)

**Goal**: A follow-up that inherits the measure isn't asked about. One whose own wording is ambiguous is asked about. A first message with no subject gets "what does it refer to".

**Independent Test**: Rule and contract tests for US3's three scenarios; then, live, the conversation run's SC-003 check (quickstart §3).

### Tests for User Story 3 ⚠️

- [X] T026 [P] [US3] Rule tests in `tests/unit/qa_agent/test_ambiguity_rule.py`: "e em 2013?" with reading `[]`, `contexto_suficiente=True` → `answer`; "e o orçamento de 2013?" with `["orçamento"]` → `ask_measure` even though the history has "pago" (the history isn't an input to `decide`); "e em 2016?" / "e o empenhado?" as a first message with `contexto_suficiente=False` → `ask_subject`
- [X] T027 [P] [US3] Contract test in `tests/contract/qa_agent/test_ambiguity_check.py`: a 3-turn conversation ("Quanto foi pago pela AEB em 2012?", "e em 2013?", "e o orçamento de 2013?") with scripted readings gives `answer`, `answer`, `ask_measure`; the agent runs for turns 1 and 2 only, and turn 3's reply contains no amount

### Implementation for User Story 3

- [X] T028 [US3] No new production code expected: the behavior comes from FR-003 and FR-004 as implemented in T015/T017. If T026/T027 fail, fix `decide`/`run_check` in `src/qa_agent/ambiguity.py` / `src/qa_agent/ambiguity_check.py` to match contracts/ambiguity-check.md, without changing the frozen rule

**Checkpoint**: Measure check (US1–US3) complete. With `FunctionModel`s, the targeted turns ask and the follow-ups don't.

---

## Phase 6: User Story 6 - A reference to an unidentified action or program gets a clarifying question (Priority: P1)

**Goal**: "uma ação" and "aquela do satélite" get "which action" replies. Identified, exact, single-match, bare ("qual ação", "nesse programa") and no-match references go on to the agent. Includes hyphen-insensitive matching (FR-017), which the resolution depends on.

**Independent Test**: Rule tests over the real dataset for every US6 scenario and edge case; contract tests for the reference call and the fragment guard.

### Tests for User Story 6 ⚠️

- [X] T029 [P] [US6] Hyphen cases in `tests/unit/data_access/test_text_matching.py`: the 5-row table in contracts/hyphen-matching.md, each with `join_hyphens=False` (009 result) and `True` (012 result); `dehyphen("Infra-Estrutura") == "InfraEstrutura"`, `dehyphen("Amazônia-1") == "Amazônia1"`, `dehyphen("a - b") == "a - b"`; `overlap` takes the max of both forms; a property test that a standard match always implies a `join_hyphens=True` match; `MatchRules(stopwords=...)` hand-built defaults to `join_hyphens=False`; `TextMatchingConfig().join_hyphens is True`
- [X] T030 [P] [US6] Resolution tests in `tests/unit/qa_agent/test_ambiguity_rule.py`, over the real `orcamentos-aeb-csv` names source (via `Dataset.read`) with `MatchRules.from_config(TextMatchingConfig())`:
  - "uma ação" in "Quero saber quanto foi gasto em uma ação." → `indefinite`, `fields == ["nome_acao"]`;
  - "aquela do satélite" → `matches`, `match_count > 1`;
  - "qual ação" and "nesse programa" → `bare`;
  - "pensões para servidores civis" in "…em 2001" → `matches`, `match_count == 1` (period filter);
  - "Desenvolvimento de Satélites" (exact name) → `exact`;
  - "a ação de turismo espacial" → `matches`, `match_count == 0`;
  - a reference not in the current message → `not_literal`;
  - "infraestrutura" matches the "Infra-Estrutura" names;
  - the names source is not read (lazy `rows` callable never invoked) for `not_literal`, `bare` and `indefinite`.
- [X] T031 [P] [US6] Decision tests in `tests/unit/qa_agent/test_ambiguity_rule.py`: any `indefinite` → `ask_entity`; `several` with no identified → `ask_entity`; fragment guard: `several` + `exact` → `answer`, `several` + `matches(1)` → `answer`; `bare`/`not_literal` never fire and never count as identified; an indefinite fires even next to an identified reference; measure rule wins over entity (ask_measure when both apply); `build_reply("ask_entity", …)` gives "Não ficou claro a qual ação você se refere. Pode informar o nome?" for "uma ação", lists `ação ou programa` when both fields are involved, contains no digit and no checked-field value, and `contains_amount` is `False`
- [X] T032 [P] [US6] Byte-parity for the reference call in `tests/unit/qa_agent/test_ambiguity_resources.py`: rendered reference system text equals fixture `SYS2`; the tool name/description and `ReferenceReading` schema equal the frozen ones; the normalized noun union equals `NOUNS`, the words equal `DEMONST`/`INDEF`, and the entity field names equal `FIELDS`
- [X] T033 [P] [US6] Contract tests in `tests/contract/qa_agent/test_ambiguity_check.py`: **entity ask, indefinite** (reference reading `["uma ação"]` → `ask_entity`, reply says "ação", no agent request, log line has the resolutions); **entity ask, several** ("aquela do satélite" over the real dataset → `matches` > 1 → `ask_entity`, reply has no action name); **fragment guard** ("satélite" + an exact name → `answer`, agent runs); **no reference call** when `ask_subject`/`ask_measure` already decided or the vocabulary has no `entity_fields`; **reference call fails** → `check_failed`, measure reading kept, agent runs

### Implementation for User Story 6

- [X] T034 [US6] FR-017 in `src/data_access/text_matching.py`: add `TextMatchingConfig.join_hyphens: bool = True`, `MatchRules.join_hyphens: bool = False` (dataclass field) copied by `MatchRules.from_config`, and `dehyphen(text)` removing every `-` with a word character on both sides in the raw text, before `normalize`. With the flag on, `equals`/`contains` return `std(stored, value) or std(dehyphen(stored), dehyphen(value))`, and `overlap` returns the max of both forms; `rank_candidates` uses that `overlap` with order and limits unchanged. With it off, every function is exactly the 009 rule
- [X] T035 [US6] In `src/testset_runner/cli.py`, make `_describe_text_matching` print `join_hyphens=<bool>`; update its existing test in `tests/unit/testset_runner/test_cli.py`
- [X] T036 [US6] In `src/qa_agent/ambiguity.py`, add `message_years(message)` (every `\b(19|20)\d\d\b` match) and `resolve_reference(reference, message, *, rows, vocabulary, words, rules) -> ReferenceResolution`, following contracts/ambiguity-check.md steps 1–7 in order: literal check (empty-after-normalize → `not_literal`); content words = `rules.words(reference)` minus stopwords ∪ nouns ∪ demonstratives ∪ indefinites; `indefinite` if no content and the first word is indefinite (fields whose nouns appear), else `bare`; query = whitespace tokens whose normalized form isn't a noun/demonstrative/indefinite; rows filtered on `str(row[period_field])` in the years (all rows if none); `exact` if any counted row's checked field `rules.equals` the whole reference; else `matches` with the count of distinct stored values over all checked fields that `rules.contains` the query, and the contributing fields. Skip missing values (`None`, NaN, blank)
- [X] T037 [US6] In `src/qa_agent/ambiguity_check.py`, extend `run_check`: when rules 1–2 didn't ask and the vocabulary has entity fields, run the reference call (rendered `ReferenceCall`, same history and message), resolve each `mencoes` item with `resolve_reference` (lazy `rows` = `selection.dataset.read(vocabulary.names_source)`, read at most once and only when a literal reference has content words; `rules = MatchRules.from_config(settings.text_matching)`), store `references`, and apply `decide` rules 3a/3b with the fragment guard. Failures of the reference call or the names read → `check_failed` with the measure reading kept
- [X] T038 [US6] FR-015, entity part, in `data/testsets/conversations/orcamentos-aeb-csv-conversations.json`: `clarification-insufficient-01` t1 ("Quero saber quanto foi gasto em uma ação.") gets `expected_outcome: "needs_clarification"` with `scored: false` removed; t2 ("aquela do satélite") stays `needs_clarification`; rewrite the conversation's description to state the expected clarification on both turns. Add matching assertions to `tests/unit/testset_runner/test_conversation_loader.py`

**Checkpoint**: Measure and entity checks complete on the conversational path. Every rule and contract test is green.

---

## Phase 7: User Story 5 - A standalone question behaves like the first turn of a new chat (Priority: P1)

**Goal**: `answer_question` is the first turn of a new chat: same check, same v4 prompt, same model input, same result and log line except the conversation block. One `prompt_version` setting, default v4.

**Independent Test**: `tests/contract/qa_agent/test_path_equality.py` (SC-010) passes for all 50 standalone questions in both branches (answer and templated reply).

### Tests for User Story 5 ⚠️

- [X] T039 [P] [US5] Create `tests/contract/qa_agent/test_path_equality.py` (SC-010): for each of the 50 questions in `data/testsets/orcamentos-aeb-csv.json`, patch `qa_agent.agent_factory.build_model` to return a recording `FunctionModel` that answers the measure call with a fixed reading, the reference call with `[]`, and the agent with `{"answer": "ok", "outcome": "full"}`; run `answer_question(q)` and `answer_turn(q, ConversationContext(conversation_id=..., turn_index=1, history=[]))` with the same settings; assert identical request sequences (messages, instructions, tool definitions), identical results, and identical log lines minus `conversation`. A second parametrization uses an ambiguous measure reading to cover the templated reply
- [X] T040 [P] [US5] Update `tests/unit/qa_agent/test_settings.py`: replace the 011 `conversation_prompt_version` tests with: default `prompt_version == "v4"`; `QA_AGENT_PROMPT_VERSION=v2` → `v2`; `QA_AGENT_CONVERSATION_PROMPT_VERSION=v3` alone → `v3`; both set → `QA_AGENT_PROMPT_VERSION` wins; unknown version refused; `AgentSettings` has no `conversation_prompt_version` attribute
- [X] T041 [P] [US5] Update `tests/unit/qa_agent/test_prompt_loader.py`: `DEFAULT_PROMPT_VERSION == "v4"`, `DEFAULT_CONVERSATION_PROMPT_VERSION` no longer exists, v1–v4 still load, and the prompt files are byte-identical to their committed content (compare hashes)
- [X] T042 [P] [US5] Update the `run`/`run-conversations` prompt-version tests in `tests/unit/testset_runner/test_cli.py` (around lines 620–715): the answerer kwarg is `prompt_version`; `run` falls back to `QA_AGENT_PROMPT_VERSION` then v4; `run-conversations` falls back to `QA_AGENT_CONVERSATION_PROMPT_VERSION`, then `QA_AGENT_PROMPT_VERSION`, then v4; the flag wins over the env; `answerer.prompt_version` is recorded. Update `tests/unit/web_ui/test_cli.py` so `--prompt-version` now governs the chat

### Implementation for User Story 5

- [X] T043 [US5] In `src/qa_agent/prompt_loader.py`, set `DEFAULT_PROMPT_VERSION = "v4"`, remove `DEFAULT_CONVERSATION_PROMPT_VERSION`, and rewrite the module docstring ("standalone uses v2" → one version for both paths, 012 FR-011/FR-013)
- [X] T044 [US5] In `src/qa_agent/settings.py`, remove `conversation_prompt_version`; make `prompt_version` default to `DEFAULT_PROMPT_VERSION` with `validation_alias=AliasChoices("QA_AGENT_PROMPT_VERSION", "QA_AGENT_CONVERSATION_PROMPT_VERSION")` (first wins), still validated by `check_version`. Keep `model_name` and every other field's env reading working (check that adding a `validation_alias` doesn't disable `populate_by_name` construction like `AgentSettings(prompt_version="v2")`)
- [X] T045 [US5] In `src/qa_agent/capabilities.py`, make `answer_question` delegate to `_answer(question, history=(), log_context=None, ...)` with a required `vocabulary_source` keyword; both paths render `settings.prompt_version` (replace every `settings.conversation_prompt_version`). Rewrite the `answer_question`/`answer_turn` docstrings for "first turn of a new chat" semantics
- [X] T046 [US5] In `src/qa_agent/answerer.py`, replace the two version kwargs with one `prompt_version: str | None = None` (explicit unknown → `UnknownPromptVersionError` before anything is built), remove the `conversation_prompt_version` property, pass `vocabulary_source` to `answer_question` too, and rewrite the docstrings
- [X] T047 [US5] Update the remaining callers: `src/qa_agent/eval_harness.py` (pass a `FileCheckVocabularySource` to `answer_question`); `src/testset_runner/cli.py` (`run-conversations` builds the answerer with `prompt_version=` and records `answerer.prompt_version`; env fallback order per T042; update the module docstring and the `--prompt-version` help text); `src/testset_runner/conversation_runner.py` (default `prompt_version` from `prompt_loader.DEFAULT_PROMPT_VERSION`); `src/web_ui/cli.py` (`--prompt-version` now applies to the chat; rewrite the docstring at lines 13–14)
- [X] T048 [US5] Update `tests/contract/qa_agent/test_standalone_unchanged.py`'s module docstring (standalone is now "first turn of a new chat"; the assertions are about `_answer_with_selection` and stay), and fix any other test that called `answer_question` without `vocabulary_source` (`tests/contract/qa_agent/test_answer_question_dispatch.py`, `test_grounded_answers.py`, `test_coverage_gaps.py`, `test_failure_details.py`, `test_failure_translation.py`, `test_multi_step.py`, `test_retrieval_trace.py`) by passing a source and, when the test isn't about the check, `AmbiguityCheckConfig(enabled=False)`
- [X] T049 [US5] Run `grep -rn "conversation_prompt_version\|DEFAULT_CONVERSATION_PROMPT_VERSION\|uses v2" src tests` and remove every remaining reference (env-var names in docstrings/help text stay, as they are still accepted)

**Checkpoint**: One answering path. SC-010 passes. Standalone runs record `Prompt version: v4`.

---

## Phase 8: User Story 4 - The researcher can see and measure the check (Priority: P2)

**Goal**: Every run file records whether the check was on and each question/turn's check result; the CLIs can switch it off and summarize decisions; every older record still loads.

**Independent Test**: `test_old_records_load` passes over every stored run and log line; the CLI tests show `--no-ambiguity-check` recorded in both run files and the summary lines.

### Tests for User Story 4 ⚠️

- [X] T050 [P] [US4] Create `tests/contract/testset_runner/test_old_records_load.py` (SC-008): load every file in `data/testset_runs/` as `TestRun` and in `data/conversation_runs/` as `ConversationRun`, every line of `data/logs/qa_agent_runs.jsonl` if present as `AgentRunLogEntry`, and the existing pre-006 and 008 fixtures. Assert `ambiguity_check is None`, `join_hyphens is False` wherever `text_matching` is set, every `results[].ambiguity` / `turns[].ambiguity` is `None`, and the stored `target.prompt_version` / `prompt_version` is preserved (e.g. `v2`). Skip a source cleanly if its directory doesn't exist (CI checkouts)
- [X] T051 [P] [US4] CLI tests in `tests/unit/testset_runner/test_cli.py`: `run` and `run-conversations` accept `--no-ambiguity-check` and pass `ambiguity_check=AmbiguityCheckConfig(enabled=False)` to the answerer; `QA_AGENT_AMBIGUITY_CHECK` ∈ {`0`,`false`,`off`} (case-insensitive) → off, {`1`,`true`,`on`} → on, unset → on; an unrecognized value prints `Error: QA_AGENT_AMBIGUITY_CHECK must be one of 0, 1, false, true, off, on.` and exits 1 with nothing run; the flag wins over the env; the run file records `ambiguity_check`; the summary prints `Ambiguity check: on (prompts v1, words pt_v1)` or `off`, and when on `Check decisions: answer=N, ask_measure=N, ask_subject=N, ask_entity=N, check_failed=N`; `compare` prints `ambiguity check: on|off|not recorded` per run
- [X] T052 [P] [US4] Web UI CLI tests in `tests/unit/web_ui/test_cli.py`: `--no-ambiguity-check` and `QA_AGENT_AMBIGUITY_CHECK` behave as in T051, and startup prints `Ambiguity check: on|off`
- [X] T053 [P] [US4] Runner contract tests: in `tests/contract/testset_runner/test_run_testset.py`, `run_testset(..., ambiguity_check=cfg)` records `TestRun.ambiguity_check == cfg` and each `QuestionResult.ambiguity` from the answer result; in `tests/contract/testset_runner/test_run_conversations.py`, the same for `ConversationRun.ambiguity_check` and `TurnResult.ambiguity`; in `tests/contract/testset_runner/test_compare_runs.py`, `RunComparison.ambiguity_check_a/_b` are set and never change transitions

### Implementation for User Story 4

- [X] T054 [P] [US4] In `src/testset_runner/models.py`: `QuestionResult.ambiguity: AmbiguityCheckResult | None = None`; `TestRun.ambiguity_check: AmbiguityCheckConfig | None = None` ("`None` means a pre-012 run, and the check was off"); a `field_validator("text_matching", mode="before")` on `TestRun` that adds `join_hyphens: false` to a stored dict that lacks the key; `RunComparison.ambiguity_check_a/_b: AmbiguityCheckConfig | None = None`
- [X] T055 [P] [US4] In `src/testset_runner/conversation_models.py`: `TurnResult.ambiguity: AmbiguityCheckResult | None = None`; `ConversationRun.ambiguity_check: AmbiguityCheckConfig | None = None`; the same `text_matching` before-validator as `TestRun` (share one helper function)
- [X] T056 [US4] In `src/testset_runner/runner.py`, add `ambiguity_check: AmbiguityCheckConfig | None = None` to `run_testset` and record it on `TestRun`; copy each answer result's `ambiguity` onto its `QuestionResult`
- [X] T057 [US4] In `src/testset_runner/conversation_runner.py`, add `ambiguity_check=None` to `run_conversations` and record it on `ConversationRun`; copy each turn's `ambiguity` onto its `TurnResult`
- [X] T058 [US4] In `src/testset_runner/comparator.py`, fill `RunComparison.ambiguity_check_a/_b` from the two runs (information only)
- [X] T059 [US4] In `src/qa_agent/answerer.py`, accept `ambiguity_check: AmbiguityCheckConfig | None = None` (None → default config) into `AgentSettings`, and expose `ambiguity_check` alongside `prompt_version`, `history_char_limit` and `text_matching`
- [X] T060 [US4] In `src/testset_runner/cli.py`, add `--no-ambiguity-check` to `run` and `run-conversations`, with the `QA_AGENT_AMBIGUITY_CHECK` fallback and error from T051 in one shared helper; pass the config to the answerer; pass `answerer.ambiguity_check` to `run_testset`/`run_conversations`; print the two summary lines; print `ambiguity check: on|off|not recorded` per run in `compare`
- [X] T061 [US4] In `src/web_ui/cli.py`, add `--no-ambiguity-check` with the same env fallback (reuse the helper from T060 or a shared one in `qa_agent`) and print `Ambiguity check: on|off` at startup

**Checkpoint**: All stories complete. Every run and log line records the check, and old records load.

---

## Phase 9: Polish & Cross-Cutting Concerns

- [X] T062 [P] Run the CI gate: `pytest tests/contract tests/unit -v` and `pyright src/`; fix any failure
- [X] T063 [P] Check the frozen files: `git diff main -- src/qa_agent/prompts/ data/testsets/orcamentos-aeb-csv.json data/testsets/orcamentos-aeb-csv-10.json src/testset_runner/matcher.py` is empty (FR-013, FR-015). Note: `system_v4.md` is new from 011 and uncommitted; compare it with its 011 content instead
- [X] T064 Live parity pre-check (quickstart §2) against local vLLM `qwen3-8b-nothink` on `localhost:8000`: run the script and save its output to `specs/012-measure-ambiguity-check/results.md`. A difference in `ask_entity`/`answer` only on a case that also flipped between the two frozen runs is recorded and accepted; any other difference stops acceptance until the raw requests are compared (never tune the rule or resources to remove it)
- [X] T065 Conversation acceptance pair (quickstart §3): `run-conversations --no-ambiguity-check`, then `run-conversations`; run the judging helper; record both run ids and SC-001–SC-007 and SC-013 results in `specs/012-measure-ambiguity-check/results.md`. Read `clarification-insufficient-01` t2's reply by hand (no amount, no action name). `check_failed` turns must be `[]`
- [X] T066 Standalone acceptance pair (quickstart §4): `run --testset data/testsets/orcamentos-aeb-csv.json --no-ambiguity-check`, then with the check on, then `compare`; run the SC-011/SC-013 helper; record the ids and results (SC-011, SC-012, SC-013) in `specs/012-measure-ambiguity-check/results.md`
- [X] T067 Old records spot check (quickstart §5) and web UI check (quickstart §6, SC-009: `python -m web_ui.cli --port 8001`, the `clarification-03` exchange gives the clarifying reply then R$ 131.995.537, and "Quero saber quanto foi gasto em uma ação." gives the entity reply); record the outcomes in `specs/012-measure-ambiguity-check/results.md`
- [X] T068 Documentation (Principle III): update any README/docs section that describes the prompt versions or the standalone path to say one version (v4) and the ambiguity check, including how to switch it off (`--no-ambiguity-check`, `QA_AGENT_AMBIGUITY_CHECK`)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies. T002–T005 in parallel after or alongside T001.
- **Foundational (Phase 2)**: depends on Setup; blocks every story.
- **US1 (Phase 3)**: after Foundational. The MVP.
- **US2 (Phase 4)** and **US3 (Phase 5)**: after US1 (they test the US1 rule and wiring); independent of each other.
- **US6 (Phase 6)**: after US1 (extends `run_check` and `decide`). Independent of US2/US3.
- **US5 (Phase 7)**: after US1 (`_answer` exists); best after US6 so SC-010 covers the reference call.
- **US4 (Phase 8)**: after US1; T059 and T060 touch the same files as T046 and T047, so do US4 after US5.
- **Polish (Phase 9)**: after all stories. T064–T067 need a live vLLM and run sequentially.

### Within each story

- Tests first; they must fail before implementation.
- In `ambiguity.py`, the rule functions (T015/T016, T036) before `ambiguity_check.py` (T017, T037), before `capabilities.py` wiring (T018/T019, T045).
- Same-file tasks are sequential: `ambiguity.py` (T006 → T015 → T016 → T036), `ambiguity_check.py` (T017 → T037), `capabilities.py` (T018 → T019 → T045), `answerer.py` (T020 → T046 → T059), `testset_runner/cli.py` (T035 → T047 → T060), the conversation test set (T021 → T038).

### Parallel Opportunities

- Phase 1: T002, T003, T004, T005.
- Phase 2: T010, T011 alongside T007–T009 once T006 is done.
- US1 tests: T012, T013, T014.
- US2/US3 can run in parallel with US6 (different test cases; US6's production code is in different functions).
- US6 tests: T029–T033. T034 (`text_matching.py`) in parallel with T036 (`ambiguity.py`).
- US5 tests: T039–T042.
- US4 tests: T050–T053; models T054 and T055 in parallel.

---

## Parallel Example: User Story 6

```bash
# Tests, together:
Task: "Hyphen cases in tests/unit/data_access/test_text_matching.py"
Task: "Resolution tests in tests/unit/qa_agent/test_ambiguity_rule.py"
Task: "Byte-parity for the reference call in tests/unit/qa_agent/test_ambiguity_resources.py"
Task: "Contract tests in tests/contract/qa_agent/test_ambiguity_check.py"

# Implementation, two files at once:
Task: "FR-017 in src/data_access/text_matching.py"
Task: "resolve_reference in src/qa_agent/ambiguity.py"
```

---

## Implementation Strategy

### MVP First (User Story 1)

1. Phase 1 + Phase 2.
2. Phase 3 (US1): the measure check on the conversational path.
3. **Stop and validate**: CI gate green; in the web UI, `clarification-03` t1 gets the clarifying question (SC-009's first half). This alone fixes the 011 failure on the path users see.

### Incremental Delivery

1. US1 → the measure ask in chat.
2. US2 + US3 → the reply is answered; follow-ups behave (tests only, little or no code).
3. US6 → entity asks; hyphen matching everywhere.
4. US5 → standalone = first turn, one prompt version (standalone runs now v4 + check).
5. US4 → switch, recording and summaries, needed for the acceptance pairs.
6. Polish → parity pre-check, then the two acceptance pairs, then results.md.

### Acceptance rule

A failing SC is fixed by a new resource version, a briefing change or a rule change, followed by new runs. A rule or reference-call change needs a fourth held-out set first. Never re-run to get a better result, and never loosen the grader.

---

## Phase: after the first acceptance (2026-12-11 to 2026-12-18)

The first acceptance failed (`results.md`). These tasks record what was done after that, in order.

- [X] T069 Restore server determinism (option 1): restart vLLM with `--no-enable-prefix-caching`; send a fixed per-request `seed` from the agent and the check (`agent_factory.REQUEST_SEED`); rerun the parity pre-check (0 of 128 differ)
- [X] T070 Run the four acceptance runs once each on the deterministic server, judge them and do the web UI check. Conversation criteria pass; SC-012 (#21, #28) and the web UI entity step fail, now stably (`results.md`, "Option 1")
- [X] T071 Write and label held-out set 4 (`evidence/measure-heldout-4.json`, hash `8e62551`) before any rule v4 code exists
- [X] T072 Rule v4 in `decide`/`run_check`: measure step skips `nao_se_aplica` and messages with a measure-naming wording (sidecar `measure_wordings`); subject step asks the entity on an indefinite reference. `AmbiguityCheckConfig.rule` (default `v4`; stored configs without it load as `v3`); tests; contract, data model and quickstart updated (parity pins `rule="v3"`)
- [X] T073 Run rule v3 vs v4 once on held-out set 4, the standalone set, the conversations and sets 1–3 (`evidence/run_rule_v4.py`, `evidence/rule-v4-results.txt`): v4 23/25, v3 17/25
- [X] T074 Check-on acceptance runs under rule v4, each once, paired with T070's check-off runs; web UI check on a fresh server. Every criterion passes (`results.md`, "Rule v4")

## Notes

- [P] = different files, no dependency on an incomplete task.
- Commit after each task or logical group.
- No Portuguese word or column name in `ambiguity.py` / `ambiguity_check.py` (Principle V); they come from the three resource files.
