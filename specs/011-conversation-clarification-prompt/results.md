# Results: Conversation Prompt v4 with the Clarification Rule

**Date**: 2026-12-11 · **Verdict**: **acceptance FAILED** (SC-001 and SC-004). The code,
tests and test-set edits are in place. The model does not follow v4's clarification rule.

## Baseline

`pytest tests/contract tests/unit -q`: 615 passed. `pyright src/`: 0 errors. No
pre-existing failure.

## CI gate after implementation (quickstart §1, §4, §5, §2)

| Check | Result |
|---|---|
| `pytest tests/contract tests/unit` | 663 passed |
| `pyright src/` | 0 errors |
| `grep -rn "CONVERSATION_PROMPT_VERSION\b" src tests` | only `DEFAULT_CONVERSATION_PROMPT_VERSION` / env-var hits |
| `git diff main` on v1–v3 prompts, standalone testsets, briefings | empty |
| `test_standalone_unchanged.py` | passes, untouched |
| All 7 files in `data/conversation_runs/` load as `ConversationRun` | yes. The 2026-10-23 runs report `v3`; the 2026-09-25 runs report `v2`, the name 008 gave the prompt later renamed `v3` |
| All 1588 lines of `qa_agent_runs.jsonl` load as `AgentRunLogEntry` | yes (checked before the acceptance runs) |
| `run-conversations --prompt-version v9` | `Error: unknown prompt version 'v9' (available: v1, v2, v3, v4).`, exit 1, no run file written |

## Acceptance runs (quickstart §3)

- **Model**: `qwen3-8b-nothink` (Qwen/Qwen3-8B-AWQ, thinking off), vLLM 0.29.0 at
  `localhost:8000/v1`, default seed 0. Server flags are the 010 comparison's
  (`~/llm/run_qwen3_8b_nothink.sh` + xgrammar `disable_any_whitespace`,
  `max_new_tokens` 8192).
- **Test set**: edited `orcamentos-aeb-csv-conversations.json`, 20 conversations, 58 turns,
  20 scored; `content_hash` `51683f6c8cb2526ce6b5bec9af0aa8cb5e5957ae1a789df8b55f27024ce129c2`
  (same for both runs).
- `QA_AGENT_CONVERSATION_PROMPT_VERSION` unset.

| Prompt | Run ID | Match rate | Statuses |
|---|---|---|---|
| v3 | `20261211T094027606001Z` | 65.0% | matched 13, not_matched 6, errored 2, unscored 37 |
| v4 | `20261211T094901983341Z` | 60.0% | matched 12, not_matched 8, unscored 38 |

Helper output:

```text
20261211T094027606001Z v3 51683f6c8cb2 match 65.0% {'unscored': 37, 'matched': 13, 'not_matched': 6, 'errored': 2}
  SC-001/002 clarification-03 t1: full not_matched
  SC-003 clarifications in follow-up cats: []
  SC-005 clarification-* amount turns: [(('clarification-01', 2), 'matched'), (('clarification-02', 2), 'matched'), (('clarification-03', 2), 'matched'), (('clarification-ignored-01', 2), 'matched')]
  SC-006 label hits: []
20261211T094901983341Z v4 51683f6c8cb2 match 60.0% {'unscored': 38, 'matched': 12, 'not_matched': 8}
  SC-001/002 clarification-03 t1: full not_matched
  SC-003 clarifications in follow-up cats: []
  SC-005 clarification-* amount turns: [(('clarification-01', 2), 'matched'), (('clarification-02', 2), 'matched'), (('clarification-03', 2), 'matched'), (('clarification-ignored-01', 2), 'matched')]
  SC-006 label hits: []
SC-004 matched under v3, not under v4 (unchanged turns): [('standalone-after-unrelated-02', 2)]
```

## Success criteria

| Criterion | Result | Evidence |
|---|---|---|
| SC-001 v4 asks on `clarification-03` t1 | **FAIL** | `full`, "R$ 206.805.295,00" (the authorized amount, as under v3) |
| SC-002 v3 baseline guesses | PASS | `full`, not_matched |
| SC-003 no clarification in follow-up categories | PASS | `[]` |
| SC-004 no regression on unchanged turns | **FAIL** | `standalone-after-unrelated-02` t2: v4 answered R$ 10.202.775 + a top-3 list (expected 100585421). v3 matched |
| SC-005 clarification amount turns matched | PASS | all four matched |
| SC-006 no outcome label in text | PASS | `[]` |
| SC-007 standalone path unchanged | PASS | see CI gate |
| SC-008 stored runs and logs load | PASS | see CI gate |

None of the five turns whose expectation this feature changed got `needs_clarification`
under v4. All five were answered `full` with an amount:

| Turn | v4 answer |
|---|---|
| `clarification-03` t1 | R$ 206.805.295 (authorized) |
| `clarification-insufficient-01` t2 | R$ 1.065.632.531 "em ações relacionadas a satélites" |
| `fresh-chat-follow-up-01` t1 | R$ 62.026.310 (paid in 2016) |
| `fresh-chat-follow-up-02` t1 | R$ 1.535.732 (committed, one action, 2000) |
| `clarification-follow-up-01` t2 | R$ 138.938.790 (paid in 2013, the inherited measure) |

The one `needs_clarification` the model produced in the v4 run was on an unscored turn,
`clarification-insufficient-01` t1.

The run log confirms that each v4 turn was rendered and logged with `prompt_version: "v4"`.
The briefing explicitly lists "valor do orçamento" as ambiguous wording. So the setup
delivered the rule, and the model did not apply it.

## Web UI spot check (quickstart §6)

`python -m web_ui.cli --port 8001`, same model, new chat, driven over `POST /api/chat`:

- Turn 1 "Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?" →
  "O valor do orçamento … em 2005 foi de R$ 206.805.295,00.", log `full` / `v4`. **FAIL**
  (expected a clarifying question).
- Turn 2 "o valor pago" → "R$ 176.658.184,00", log `full` / `v4`. **FAIL** (expected
  131.995.537; the scripted run's turn 2 got 131.995.537 after the same first answer).

The web UI does use v4 by default, so the wiring part of US1 works.

## Notes

- Per the spec's Assumptions, the runs were not repeated and the grader was not loosened.
  Fixing this takes a new prompt version (`system_v5.md`) or a briefing change, then a new
  v3/v4-style pair of runs.
- v4 does not regress errors: v3 had 2 errored turns (`clarification-insufficient-01` t2,
  `clarification-ignored-01` t1), v4 had none.
- Observation for the next version: standalone v2 has the same rule 4 text. A useful next
  step is to check whether qwen3-8b-nothink clarifies "valor do orçamento" under v2
  standalone. If it does, then something in the conversational framing (rules 9–18, or the
  history) is what suppresses the rule.

## Investigation: why v4 does not clarify (2026-12-11, after the acceptance runs)

All probes used the same server (qwen3-8b-nothink, seed 0) and wrote logs to the
scratchpad, not `data/logs/`. Scripts are under the session scratchpad `inv/`.

1. **Neither the path nor the prompt version matters.** "Qual foi o valor do orçamento
   da AEB em 2005?" gets `full` / R$ 206.805.295 under standalone v2, v3 and v4 and
   under `answer_turn` with v2 and v4.
2. **The rule has never worked for this model.** In all six stored standalone v2 runs of
   qwen3-8b-nothink (300 answers) the model never returned `needs_clarification`, and it
   answered n=49 (this exact question) with `full` every time. Thinking-on Qwen returned
   `needs_clarification` twice, both times about an entity it couldn't find, never about
   the measure. 011's premise that v2's rule 4 works was wrong for this model.
3. **The code isn't blocking it.** `AgentAnswer.outcome` allows all four values,
   `_clamp_outcome` passes `needs_clarification` through, and pydantic-ai lists the
   output tool next to the data tools. The trace shows the model goes straight to
   `query_rows`, sums `dotacao_atual` and reports `full`. It never treats "is the measure
   ambiguous?" as a decision before querying.
4. **Rewording doesn't help.** Battery of 3 ambiguous and 3 explicit questions × 5
   variants: v4, a "decide before any tool" gate in rule 3, the same gate as a preamble
   before the rules, and a briefing without the "orçamento previsto" synonym in the
   column table (alone and with the preamble). Result: 0/15 clarifications. The
   controls stayed correct.
5. **Tool pressure isn't the cause either.** With only the answer tool and no data
   tools, the model still answers `full` and invents amounts (breaking rule 2 as well).
   With this much instruction, the 8B model doesn't act on the rule list for this
   decision.
6. **A narrow call works.** A separate structured call that has no data tools and sees
   only the briefing's "Qual medida a pergunta pede" section plus the conversation:
   - Asked to label directly: 10/13 right on the first try, and 11/13 after asking for
     the measure words first.
   - The misses come from the labelling step. The extraction (`termos_de_medida`,
     `contexto_suficiente`) is reliable.
7. **Hybrid: the model extracts, code decides.** Ask the subject if
   `contexto_suficiente` is false. Ask the measure if every extracted term that
   literally appears in the current message is in the briefing's ambiguous list
   ("orçamento", "valor do orçamento", "recursos"). Otherwise run the agent as now.
   - All 50 standalone questions: 0 mismatches. The one ambiguous question is asked
     about, and nothing else is.
   - All 58 conversation turns, with the v4 run's answers as history: it asks on
     `clarification-03` t1, `clarification-follow-up-01` t2 and
     `fresh-chat-follow-up-01`/`-02` t1. There are 0 asks in the follow-up-\*,
     standalone-after-unrelated and long-conversation categories (SC-003).
   - The literal-presence guard is needed: without it the model copied "orçamento"
     from the history into "o valor pago" and caused a false ask.
   - Remaining miss: `clarification-insufficient-01` t2 ("aquela do satélite"). It's
     about which entity is meant, not the measure, so a measure check can't catch it.
   - Caveat: the classifier was tuned on 13 probe cases, three of which are test-set
     follow-ups. The 50 standalone questions and the other conversation turns were not
     used for tuning. One unscored turn flipped between two "ask" labels across
     identical calls.

### Proposed fix (needs a spec amendment; not implemented)

A deterministic **measure check** before the agent loop in `answer_turn`. It runs after
dataset selection, because it needs the briefing:

- **Briefing (domain):** a machine-readable block that lists the ambiguous wordings and
  the measure labels to offer. The existing prose section stays as the text the check's
  call reads.
- **One extra structured call (mechanism):** no data tools, schema
  `{termos_de_medida, assunto_na_mensagem, contexto_suficiente}`, with the conversation
  as history.
- **Code decides:** filter the terms to those present in the current message, then apply
  the rule above.
- **Templated replies:** clarifications are built from the briefing's measure labels or
  a generic "what does this refer to?" text, with outcome `needs_clarification` and no
  data calls. They can't leak amounts or outcome labels.
- **Record the check's result** in the run-log entry (Principle X).
- **Leave v4 as is:** its rules 4, 17 and 18 remain as the in-loop fallback.
- **Standalone has the same defect,** but FR-013 freezes it in 011. Apply the same check
  to `answer_question` in a follow-up feature.
