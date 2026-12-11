# Contract: Outcome Grading Shared by Both Runners

**Covers**: FR-011, FR-013 · US4 AC1–AC2 · research R6

## `testset_runner.matcher.grade_outcome` (new, public)

```python
def grade_outcome(
    expected_outcome: Outcome,
    agent_outcome: Outcome | None,
    answer: str,
) -> Literal["matched", "not_matched"]:
    """
    1. agent_outcome != expected_outcome                                 → "not_matched"
    2. expected_outcome in {"none", "needs_clarification"}
       and contains_amount(answer)                                       → "not_matched"
    3. otherwise                                                         → "matched"
    """
```

`contains_amount` and `_NO_AMOUNT_OUTCOMES` are unchanged (008 research §6).

## `DeterministicMatcher.grade` (refactored, same behavior)

```text
1. expected_outcome is None                   → strategy.evaluate(expected, answer)
2–3. grade_outcome(...) == "not_matched"       → "not_matched"
     expected_outcome in _NO_AMOUNT_OUTCOMES   → "matched"
4. otherwise (full / partial)                 → strategy.evaluate(expected, answer)
```

The existing `test_matcher.py` cases and the SC-007 regrade-on-fixtures test must pass
unchanged.

## `conversation_runner._score` (changed)

```text
errored                 → "errored"
not turn.is_scored      → "unscored"
grades = []
turn.expected is set    → grades += matcher.evaluate(turn.expected, answer)        # unchanged
turn.expected_outcome   → grades += grade_outcome(turn.expected_outcome,
                                                  result.outcome, result.answer)   # was: equality
status = worst(grades)  (not_matched < needs_review < matched)
```

## Test cases (contract tests on `run_conversations` with a scripted answerer)

| Scripted turn expects | Answer outcome | Answer text | Status |
|---|---|---|---|
| `needs_clarification` | `needs_clarification` | "Você quer o valor autorizado, empenhado, liquidado ou pago em 2005?" | matched |
| `needs_clarification` | `needs_clarification` | "… antes vimos R$ 206.805.295 …" | not_matched |
| `needs_clarification` | `needs_clarification` | "… do satélite Amazônia-1 em 2005?" | matched |
| `needs_clarification` | `full` | "O valor foi R$ 206.805.295." | not_matched |
| `none` | `none` | "Não há dados para 2025, nem 12,5% …" | not_matched |
| `none` | `none` | "A base cobre de 2000 a 2019." | matched |
| `full` + `expected` | `full` | contains the expected number | matched (unchanged) |
