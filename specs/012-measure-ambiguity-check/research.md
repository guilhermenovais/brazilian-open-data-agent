# Research: Ambiguity Check Before Answering

**Feature**: `012-measure-ambiguity-check` · **Date**: 2026-12-11

The spec has no open NEEDS CLARIFICATION. The decisions below are about how to build it.
Each one names the evidence or the code it rests on. "Frozen" means
`evidence/frozen_rule_v2.py` + `frozen_rule_v3.py`, the prototype validated on held-out
set 3.

---

## R1. Where the check sits: one shared path after dataset selection

**Decision**:
- `answer_question` and `answer_turn` both delegate to one private `_answer(message, *,
  history, log_context, ...)`. It runs `select_dataset`, then the check (if on), then
  either the templated reply or the existing `_answer_with_selection`.
- `answer_question` calls it with `history=()` and `log_context=None`.
- `answer_turn` calls it with `fit_history(...)`'s output and its `ConversationLogContext`.

**Rationale**:
- FR-011 asks for one behavior. Two call sites that each run "select, check, agent" could
  drift, so there is one.
- The check needs the selection (vocabulary key, dataset rows, briefing section), so it
  runs after selection (FR-001).
- Keeping `_answer_with_selection` unchanged keeps every existing contract test that calls
  it with a `FunctionModel` valid. The check is a separate step those tests don't see.

**Alternatives considered**:
- Check inside `_answer_with_selection`: every existing `FunctionModel` test would also
  receive the check calls, and `test_standalone_unchanged`'s "exactly one request"
  assertion would break for no behavioral reason.
- Check in the callers (runner, web UI): it would be duplicated in two consumers, and a
  third consumer could skip it.

## R2. The narrow calls: pydantic-ai `Agent` with a named `ToolOutput`, no tools

**Decision**:
- `agent_factory.build_check_agent(settings, output_type, *, tool_name, tool_description)`
  returns `Agent(model=build_model(settings), output_type=ToolOutput(output_type,
  name=tool_name, description=tool_description))`, with no tools and
  `instrument=settings.instrument`.
- `build_model(settings)` is the model construction extracted from `build_agent`, so both
  share it.
- Each call is `agent.run_sync(message, instructions=<rendered system text>,
  message_history=<same text-only history messages the agent gets>)`.
- The tool names and descriptions are the frozen ones (`classificar`/"Classificação da
  pergunta", `extrair`/"Referências da mensagem"), and they live in the check prompt file
  (R3).

**Rationale**:
- The frozen call sent a system message, the conversation as user/assistant text pairs,
  the current message, and one function tool with `tool_choice="required"`.
- pydantic-ai with only a tool output also sends `tool_choice="required"` (memory: vLLM
  setup). With the frozen name, description and field descriptions, the request matches
  the frozen one in everything that carries meaning.
- It reuses the provider configuration (Eng. 2), the instrumentation (Eng. 9) and the
  transient classification in `qa_agent.transient`.
- History: the check uses the same trimmed `kept` turns the agent gets, through the same
  `_history_messages`. The frozen call used the untrimmed history, which is equal for
  every test-set conversation (all well under 16,000 characters).

**Unverifiable statically**: pydantic-ai may drop JSON-schema `title` keys or add
`additionalProperties`, so the raw request may differ in small ways from the frozen one.
The quickstart's **parity pre-check** runs the product check and the frozen rule on the
same inputs before the acceptance runs. It reports any decision that differs. A
difference is investigated (the request shape is compared), not tuned away.

**Alternatives considered**:
- Raw `openai` client, as in the prototype: it would be byte-identical, but it bypasses
  the provider abstraction and instrumentation and needs a second configuration path for
  credentials.
- One combined call: rejected by the evidence (4 false measure asks).

## R3. The calls' instructions: a generic versioned file with dataset slots

**Decision**:
- `qa_agent/ambiguity_resources/check_prompts_v1.json` holds, for each call: the tool
  name and description, the system text, and every output field's description, as
  `str.format` templates.
- Dataset-specific fragments come from the dataset's vocabulary file (R4) as named
  slots:
  - measure call: `{measure_section}` (the briefing section, cut by its declared heading),
    `{longest_wording_example}` and `{subject_parts}`;
  - reference call: `{domain_summary}`, `{reference_scope}`, `{reference_examples}` and
    `{reference_exclusions}`.
- The output models are built from the rendered descriptions with
  `pydantic.create_model`. Field names and types are fixed in code: `termos_de_medida`,
  `assunto_na_mensagem`, `contexto_suficiente`, `medida` and `mencoes`.
- `medida` and `assunto_na_mensagem` are kept even though the rule never reads them.
  Removing a field changes what the model extracts (Evidence: adding one broke the
  measure rule). Both are recorded.
- `tests/fixtures/qa_agent/frozen_check_v3.json` stores the frozen strings and schemas.
  A unit test renders v1 with the real sidecar and asserts equality, field by field.

**Rationale**:
- Principle V: "órgão, ação ou programa", "AEB, MCTIC" and "orçamento previsto" are
  dataset facts and can't sit in a generic file.
- Eng. 8: the instructions are a versioned artifact, recorded by name on every run.
- The byte-parity test is what lets the frozen held-out evidence stand for the product
  code.

**Alternatives considered**:
- Whole instructions per dataset in the sidecar: it duplicates the mechanism (the
  extraction framing) into every dataset.
- Instructions in Python constants: not versioned like prompts, and it mixes dataset
  fragments into code.

## R4. The dataset vocabulary: a sidecar file next to the briefing

**Decision**: `data/briefings/<dataset_key>.ambiguity.json`, read by
`FileCheckVocabularySource(briefings_root).get(key)` into a validated `CheckVocabulary`
(data-model.md). The answerer builds the source from the same `briefings_root` it gives
the briefing source.

**Rationale**:
- FR-005 needs it machine-readable and owned by the dataset.
- Not inside the briefing: a block in the briefing would change the agent's system prompt
  and the briefing fingerprint, so a check-off vs check-on pair would differ in two ways.
  The sidecar keeps the agent's input unchanged (SC-004, SC-012 compare like with like).
- Not in the dataset folder: `Dataset` indexes every `.json` there as a data source, so
  the agent would discover the file.
- `FileBriefingSource.list_keys` globs `*.md`, so the sidecar never becomes a dataset
  key.
- A missing sidecar with the check on is a check failure (R8), not a crash and not a
  silent "answer". The usage log shows it.

**Alternatives considered**: YAML (not a dependency); a `DatasetSelectionResult` field
(it widens the selector contract for a qa_agent concern).

## R5. Language words and reply templates: one versioned word file

**Decision**: `qa_agent/ambiguity_resources/words_pt_v1.json` holds:
- `indefinite`: `uma, um, alguma, algum`;
- `demonstrative`: the frozen 14 forms;
- `replies`: the three reply templates (R7).

`AmbiguityCheckConfig.words = "pt_v1"` selects it. A change is a new file. The pt_v1
stopword list (009) is reused as is for the "after removing stopwords" step.

**Rationale**: FR-005 says these are language, not dataset, knowledge, and must be named
and versioned "like the stopword list". One file per language keeps the words and the
sentences that use them together.

**Alternatives considered**:
- Extending the stopword list: it would be a new `pt_v2`, and it would also change the
  agent's text filters.
- Two `.txt` files: the reply templates aren't word lists.

## R6. The rule: pure functions that reproduce frozen v3

**Decision**: `qa_agent/ambiguity.py` holds:
- `counted_measure_words`;
- `message_years`: 4-digit 1900–2099 tokens, the generic period reading, applied to the
  declared period field;
- `resolve_reference(reference, message, *, rows, vocabulary, words, rules)` returns a
  `ReferenceResolution`: `not_literal | bare | indefinite | exact | matches(n, fields)`;
- `decide(...)` applies FR-003, then the fragment guard.

All of them follow the frozen code step by step:
- **Literal presence** (FR-004): `normalize(x) in normalize(message)`, a substring test.
  Product adds one guard: an item that is empty after normalization is dropped. Otherwise
  `""` would count as literally present. The frozen code never met that case.
- **Content words**: the reference's words minus stopwords, all declared nouns (the union
  over checked fields), demonstratives and indefinites.
  - No content and the first word is indefinite → `indefinite`.
  - No content otherwise → `bare`.
- **Query**: the reference's whitespace tokens whose normalized form is not a noun,
  demonstrative or indefinite.
- **Rows**: the declared names source, filtered to the message's years on the period
  field (compared as strings). With no year, all rows count.
- **Matching**: `exact` if any counted row's checked field `equals` the whole reference.
  Otherwise the result is the count of distinct stored names, pooled across fields, that
  `contains` the query. Both use `MatchRules` with `join_hyphens` (R12).
- **Decision**:
  1. ask subject if the context flag is false;
  2. ask measure if the counted words are non-empty and all ambiguous;
  3. ask entity if any reference is `indefinite`, or if any reference matches several
     names and none is `exact` or matches exactly one;
  4. otherwise answer.

**Rationale**: the rule's evidence is the frozen code's evidence. The product must not
re-tune it (spec Assumptions: any change needs a fourth fresh set). Pure functions are
directly testable (Eng. 6, Principle IV).

**Alternatives considered**: word-boundary literal matching (a re-tune without evidence);
per-field noun removal (the same).

## R7. Replies: fixed templates, no dataset values, no quotation

**Decision**: the templates in `words_pt_v1.json`:
- **ask_measure**: "Sua pergunta pode se referir a valores diferentes: {measures}. Qual
  deles você quer saber?" `{measures}` is the vocabulary's `measure_names` joined as "a,
  b, c ou d".
- **ask_subject**: "Não ficou claro a que sua pergunta se refere. Pode reformulá-la com
  mais detalhes?"
- **ask_entity**: "Não ficou claro a qual {labels} você se refere. Pode informar o nome?"
  `{labels}` is the plain-language labels of the fields involved, joined with " ou ".
  The fields involved are:
  - the fields with ≥ 1 matching name, for a several-matches reference;
  - the fields whose nouns appear in an indefinite reference;
  - all checked fields, as a fallback.

The reply never quotes the person's reference. FR-006 allows a quote, but a quote could
carry a digit or a name into the reply, and SC-006 requires no action name in
`clarification-insufficient-01` t2.

**Rationale**: none of the replies can contain an amount, an action or program name, a
file or a column (FR-006). The grader's `contains_amount` passes them by construction.
"Qual" and "a qual" work for both genders, so no gender data is needed.

## R8. Failure handling

**Decision**: if one of the following raises, the check result is `decision="check_failed"`
and the turn goes to `_answer_with_selection` as if the check were off (FR-009):
- loading the vocabulary or word file;
- cutting the briefing section;
- either call (including pydantic-ai's output retries, default 1);
- reading the names source.

The result keeps whatever readings were obtained before the failure, and a
`failure: FailureDetail` built by `describe_failure(exc, secrets=[api_key],
classify=classify)`. The turn's own outcome and `errored` flag come from the agent, so
the runner's retry loop never retries because of the check.

**Rationale**: a check failure must never block or error a turn. Recording the redacted
root cause keeps it studyable (Principle X).

## R9. Recording

**Decision**:
- `AmbiguityCheckResult` (data-model.md) is set on `QuestionAnsweringResult.ambiguity`,
  `AgentRunLogEntry.ambiguity`, `QuestionResult.ambiguity` and `TurnResult.ambiguity`.
  It is `None` when the check is off, when dataset selection failed, and in older
  records.
- `AgentRunLogEntry` also gains top-level `prompt_version: str | None` on both paths.
  `ConversationLogContext.prompt_version` stays, so older lines and readers keep working.
- Run files: `TestRun.ambiguity_check` and `ConversationRun.ambiguity_check` hold the
  `AmbiguityCheckConfig` used (`None` = pre-012 = off).
- The CLI summaries print check on/off and a count per decision.

**Rationale**:
- FR-010 and FR-012.
- FR-011 requires the standalone usage record to equal a first turn's except for the
  conversation ids, so the prompt version can't stay only inside the conversation block.
- Per-question results in run files let SC-011–SC-013 be judged from the run file alone.

## R10. One prompt-version setting

**Decision**:
- `AgentSettings.prompt_version` (default `v4`, `DEFAULT_PROMPT_VERSION` becomes `"v4"`)
  is the only version. `conversation_prompt_version` and
  `DEFAULT_CONVERSATION_PROMPT_VERSION` are removed.
- The field reads either env var through `validation_alias=AliasChoices(
  "QA_AGENT_PROMPT_VERSION", "QA_AGENT_CONVERSATION_PROMPT_VERSION")`. The first one
  wins when both are set.
- In the CLIs:
  - `run --prompt-version` falls back to `QA_AGENT_PROMPT_VERSION`;
  - `run-conversations --prompt-version` falls back to
    `QA_AGENT_CONVERSATION_PROMPT_VERSION`, then `QA_AGENT_PROMPT_VERSION`;
  - `web_ui --prompt-version` now governs the chat.
- `QaAgentQuestionAnswerer` takes one `prompt_version` and exposes `prompt_version`.
  `conversation_prompt_version` (kwarg and property) is removed, and its callers (both
  CLIs, tests) are updated.

**Rationale**:
- FR-011: a path difference is a defect, not a configuration choice.
- FR-013: each path's existing option keeps working, and v1–v4 stay selectable.
- One field can't disagree with itself. Two fields with a "must be equal" validator would
  be two names for one thing.

**Alternatives considered**: keeping both fields and forcing them equal (more code, same
behavior); keeping `conversation_prompt_version` as a deprecated alias property (no
external consumer exists).

## R11. The switch

**Decision**:
- `AmbiguityCheckConfig(enabled: bool = True, prompts: str = "v1", words: str = "pt_v1")`
  is frozen and validated: each name must have a resource file.
- It is `AgentSettings.ambiguity_check`, default-constructed, with no env var on the
  settings object, like `text_matching`.
- The three CLIs take `--no-ambiguity-check`, falling back to
  `QA_AGENT_AMBIGUITY_CHECK=0|false|off` and read in the CLI, as every other flag there.
  They pass `ambiguity_check=AmbiguityCheckConfig(enabled=False)` to the answerer.
- The answerer exposes `ambiguity_check` so the runners record what was used.

**Rationale**: FR-012 asks for one setting for both paths, recorded on every run. The
resource versions travel with the switch, so a run shows exactly which check it ran.

## R12. Hyphen-insensitive matching and older records

**Decision**:
- `TextMatchingConfig.join_hyphens: bool = True`.
- When it is on, `MatchRules.equals` and `contains` return
  `std(stored, value) or std(dehyphen(stored), dehyphen(value))`, where `dehyphen`
  removes `-` between two word characters in the raw text, before normalization.
- `overlap` takes the max of the two forms.
- `MatchRules.from_config` carries the flag.
- `TestRun` and `ConversationRun` get a `field_validator("text_matching", mode="before")`
  that adds `join_hyphens: false` to a stored dict that lacks the key.

**Rationale**:
- FR-017: the rule only adds matches.
- Records written before the feature must say "off". New records always serialize the
  key (pydantic dumps defaults), so the validator only ever touches old files.
- The default stays "the evaluated value" (009 R6 convention), so new code paths that
  construct `TextMatchingConfig()` get the rule.

**Alternatives considered**:
- Default `False` and turning it on in `AgentSettings`: every other construction site
  would silently differ from production.
- `bool | None`: `None` would be ambiguous between "old" and "unset".

## R13. Test-set edits

**Decision**: exactly FR-015 (data-model.md lists the JSON changes).
`test_conversation_loader` gains assertions on the three edited turns. The standalone sets
and their hashes are asserted unchanged.

## R14. Acceptance procedure

**Decision**:
1. **Parity pre-check** (information, recorded in results.md). A script runs the product
   check (`ambiguity_check.run_check`) and frozen v3 `decide` on:
   - the 50 standalone questions;
   - the 58 conversation turns, with run `20261211T094901983341Z`'s history;
   - held-out set 3.

   It prints every decision that differs. Because the reference call varies between
   identical runs (Evidence), a few entity differences are expected. The script shows
   whether each differing reference also varies between two frozen runs. A systematic
   difference stops acceptance until the request shapes are compared.
2. **Conversation pair**: `run-conversations --no-ambiguity-check`, then
   `run-conversations`, on the edited test set.
3. **Standalone pair**: `run --testset data/testsets/orcamentos-aeb-csv.json
   --no-ambiguity-check`, then the same with the check on.
4. The quickstart helper judges SC-001–SC-007, SC-011–SC-013, and SC-008 by loading every
   stored record. SC-010 is a CI test, and SC-009 is the web UI check.

The 011 helper keyed runs by `prompt_version`. Both runs are now v4, so the 012 helper
keys them by `ambiguity_check.enabled` and keeps 011's per-run criteria unchanged.

**Rationale**: the spec's strict-judgment rule. A failure is fixed by a new resource
version or rule plus new runs, never by re-running.
