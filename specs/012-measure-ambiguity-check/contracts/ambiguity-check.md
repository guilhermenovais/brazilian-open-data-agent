# Contract: The Ambiguity Check

**Modules**:
- `qa_agent.ambiguity`: pure, no `pydantic_ai` import.
- `qa_agent.ambiguity_check`: the wiring.

Models are in [data-model.md](../data-model.md). Resource files are in
[check-resources.md](./check-resources.md).

## `run_check` (in `qa_agent.ambiguity_check`)

```python
def run_check(
    message: str,
    *,
    history: Sequence[ConversationTurn],      # already trimmed, same as the agent's
    selection: DatasetSelectionResult,
    vocabulary_source: CheckVocabularySource,
    settings: AgentSettings,
    model_override: Model | None = None,      # test seam, as in _answer_with_selection
) -> AmbiguityCheckResult
```

Guarantees:

1. **It never raises.** Every exception becomes `decision="check_failed"` with
   `failure=describe_failure(exc, secrets=[settings.api_key], classify=classify)`. Any
   readings obtained before the failure are kept.
2. **It makes no data query**: it uses no data tool, `AgentDeps` or step budget. The only
   dataset access is `selection.dataset.read(vocabulary.names_source)` for the entity
   rule, and nothing read there reaches a reply (FR-007).
3. **Call order**:
   - The measure call always runs (when the check runs).
   - The reference call runs only if the rule hasn't already decided `ask_subject` or
     `ask_measure`, and the vocabulary has at least one entity field.
   - The names source is read only when at least one reference is literal and has
     content words.
4. **The model input of each call** is:
   - `instructions` = the rendered system text;
   - the same text-only history messages the agent would get (`_history_messages(history)`);
   - the user prompt `message`;
   - exactly one output tool with the rendered name, description and field descriptions;
   - no function tools.

## `decide` (in `qa_agent.ambiguity`)

```python
def decide(
    message: str,
    measure: MeasureReading,
    references: list[ReferenceResolution] | None,
    vocabulary: CheckVocabulary,
) -> CheckDecision
```

The rules, applied in order (FR-003):

| # | Condition | Decision |
|---|---|---|
| 1 | `not measure.contexto_suficiente` | `ask_subject` |
| 2 | `counted = counted_measure_words(message, measure.termos_de_medida)` is non-empty and every item is in `vocabulary.ambiguous_normalized` | `ask_measure` |
| 3a | any reference has `kind == "indefinite"` | `ask_entity` |
| 3b | any reference is `several`, and none is `identified` (the fragment guard) | `ask_entity` |
| 4 | otherwise | `answer` |

`references is None` means rules 3a/3b can't fire. `not_literal` and `bare` references
never fire them, and never count as identified for the guard.

`counted_measure_words(message, words)` returns `[normalize(w) for w in words if
normalize(w) and normalize(w) in normalize(message)]` (FR-004).

## `resolve_reference` (in `qa_agent.ambiguity`)

```python
def resolve_reference(
    reference: str,
    message: str,
    *,
    rows: Callable[[], pd.DataFrame],   # lazy: read only when needed
    vocabulary: CheckVocabulary,
    words: CheckWords,
    rules: MatchRules,
) -> ReferenceResolution
```

The steps, in order (FR-016, frozen v2 `resolve`):

1. If `normalize(reference)` is empty or not a substring of `normalize(message)`, the
   result is `not_literal`.
2. `w = rules.words(reference)`. The content words are those of `w` that are not in
   `rules.stopwords ∪ nouns ∪ demonstratives ∪ indefinites`.
3. If there are no content words: `indefinite` if `w` is non-empty and `w[0]` is
   indefinite, else `bare`. For `indefinite`, `fields` are the checked fields whose nouns
   appear in `w`.
4. The query is the whitespace tokens of `reference` whose `normalize` is not in
   `nouns ∪ demonstratives ∪ indefinites`, joined by spaces.
5. `years = message_years(message)`: every `\b(19|20)\d\d\b` match. The counted rows are
   those whose `str(row[period_field])` is in `years`, or all rows if `years` is empty.
6. If any counted row has a checked field that `rules.equals(stored, reference)`, the
   result is `exact`.
7. Otherwise, `names` is the distinct stored values over all checked fields of the counted
   rows with `rules.contains(stored, query)`. The result is `matches` with
   `match_count=len(names)` and the fields that contributed. `match_count` may be 0.

Missing values (`None`, NaN, blank) are skipped, as in the query engine.

## Replies (in `qa_agent.ambiguity`)

```python
def build_reply(decision: CheckDecision, references: list[ReferenceResolution] | None,
                vocabulary: CheckVocabulary, words: CheckWords) -> str
```

It is defined only for the three `ask_*` decisions.

| Decision | Text |
|---|---|
| `ask_subject` | `words.replies.ask_subject` verbatim |
| `ask_measure` | `ask_measure` with `{measures}` = `vocabulary.measure_names` joined by `list_joiner` |
| `ask_entity` | `ask_entity` with `{labels}` = the labels of the involved fields, in vocabulary order, joined by `list_joiner` |

The involved fields are:
- the union of `fields` over the references that fired rule 3a or 3b;
- all checked fields, if that union is empty.

Invariants, tested:
- No reply contains a digit, a value of any checked field, `names_source`, or a column
  name.
- `testset_runner.matcher.contains_amount(reply)` is `False` for every reply.

## Integration in `qa_agent.capabilities._answer`

```text
selection = select_dataset(...)                    # failure → existing errored finalize
if settings.ambiguity_check.enabled:
    result = run_check(message, history=kept, selection=..., ...)
    if result.decision in ASK_DECISIONS:
        return _finalize(question=message, dataset_key=..., answer=build_reply(...),
                         outcome="needs_clarification", steps=[], ambiguity=result,
                         briefing_fingerprint=fingerprint(selection.briefing),
                         prompt_version=..., log_context=...)
else:
    result = None
return _answer_with_selection(message, selection, ..., ambiguity=result)
```

`_answer_with_selection` gains one keyword, `ambiguity: AmbiguityCheckResult | None =
None`, which it passes through to `_finalize`. Its default reproduces today's call
exactly, so its existing tests stay valid. The `answer` and `check_failed` decisions both
take the last line, so the agent runs exactly as it would with the check off (FR-008,
FR-009).

## Contract tests (`tests/contract/qa_agent/test_ambiguity_check.py`)

All use `FunctionModel`s and no live model.

- **Measure ask**: "Qual foi o valor do orçamento da Agência Espacial Brasileira em
  2005?" with a scripted measure reading `["valor do orçamento"]` and sufficient context.
  - The outcome is `needs_clarification`, `steps == []`, and the reply lists the four
    measure names.
  - The agent model is never called.
  - The log line has `ambiguity.decision == "ask_measure"`.
- **Indicating word wins**: reading `["orçamento", "pago"]` gives `answer`, and the agent
  runs.
- **Copied word ignored** (FR-004): message "o valor pago", reading `["orçamento"]` gives
  `answer`.
- **Subject ask**: `contexto_suficiente=false` gives `ask_subject`, and the reference call
  is not made.
- **Entity ask, indefinite**: reference `"uma ação"` gives `ask_entity`, and the reply
  says "ação".
- **Entity ask, several**: reference "aquela do satélite" over the real dataset gives
  `matches` with `match_count > 1`, then `ask_entity`.
- **Fragment guard**: references "satélite" (several) and an exact name give `answer`.
- **Period filter**: "pensões para servidores civis em 2001" resolves to `matches`
  with `match_count == 1`.
- **Failure falls through**: the measure model raises, so `check_failed` with a
  `failure`, and the agent runs and answers normally. The same holds when the vocabulary
  file is missing.
- **Check off**: no check call is made, and `ambiguity is None` on the result and the log
  line.
