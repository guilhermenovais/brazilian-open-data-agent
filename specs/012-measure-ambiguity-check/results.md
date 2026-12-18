# Results: 012 Ambiguity Check Before Answering

**Date**: 2026-12-11; rule v4 runs 2026-12-18 · **Model**: `qwen3-8b-nothink` (local vLLM, `localhost:8000`) ·
**Prompt**: v4 · **Check resources**: prompts `v1`, words `pt_v1`

**Verdict (2026-12-18, rule v4): acceptance PASSES.** Every criterion passes on the
deterministic server: SC-001–SC-007, SC-011, SC-012, SC-013, the web UI (SC-009 and the
entity step) and no `check_failed`. Under rule v3 the same server gave three stable errors
(standalone #21 and #28, the web UI entity step; "Option 1" below). Rule v4 fixes them. It
was validated on a fresh held-out set (set 4, labelled before the run) before these runs,
and each run was made once ("Rule v4" at the end). The first-round results below are kept
as recorded.

## Summary: what was tried, why it failed, why it works now

| Round | What changed | Result | Why |
|---|---|---|---|
| Parity pre-check, run 1 | — | 6 of 128 decisions differ from frozen v3 | pydantic-ai rewrote the check's request (dropped schema titles, added `strict`, stripped the instructions, no seed). Fixed with `StructuredDict` + a no-op schema transformer, `strict=False`, a system part and `seed=0` |
| Parity pre-check, run 2 | request fixed | 2 of 128 differ | server variance, not the product |
| First acceptance (2026-12-11) | — | **fails**: SC-004, SC-005, SC-012, one `check_failed`, web UI entity step | mostly run-to-run variance: Qwen samples (temperature 0.6), the server seed is one global RNG, and prefix caching changes numerics, so the same input gave different answers |
| Option 1 (2026-12-11/18) | vLLM `--no-enable-prefix-caching`; per-request `seed=0` in the agent and the check | parity 0 of 128; conversation criteria all pass; **still fails** SC-012 (#21, #28) and the web UI entity step | the variance failures were gone; what remained were stable readings that rule v3 decides wrongly. v3's earlier "0 standalone errors" had been measured on the nondeterministic server |
| Rule v4 (2026-12-18) | measure step trusts a named measure and `nao_se_aplica`; subject step asks the entity on an indefinite reference; validated on fresh held-out set 4 first | **passes** every criterion | the three errors were rule decisions on stable readings, and v4 decides them as the briefing says |

## CI gate (T062)

`pytest tests/contract tests/unit`: 1054 passed. `pyright src/`: 0 errors.

## Parity pre-check (T064, quickstart §2)

### Run 1: 6 of 128 decisions differ → request shape investigated

Output: [`parity-precheck-run1.txt`](./parity-precheck-run1.txt).

The raw requests were compared (research R2's "unverifiable statically" risk). The product
request differed from the frozen one in four ways:

| Difference | Frozen | Product (pydantic-ai default) |
|---|---|---|
| Property `title`s in the tool schema | present | dropped by pydantic-ai's OpenAI schema transformer |
| `strict` / `additionalProperties: false` | absent | added (strict mode) |
| System text | verbatim | trailing `\n` stripped (`instructions` are stripped) |
| `seed` | `0` | omitted (server default 0) |

Qwen's chat template renders tool definitions into the prompt text, so the schema is part
of what the model reads. Removing **only the property titles** from the frozen call
reproduced the product's reading on #21 (`["orçamento"]` instead of `["orçamento total",
"dotação"]`). The evidence was gathered with the exact schema, so the product now sends it:

- `agent_factory.build_check_model`: the check's OpenAI-compatible model uses a
  pass-through JSON-schema transformer;
- `build_check_agent`: output is `ToolOutput(StructuredDict(<pydantic schema>),
  strict=False)`, `model_settings={"seed": 0}`;
- `run_check`: the system text is sent as a leading `SystemPromptPart`, not as
  `instructions`.

After the fix, the measure request equals the frozen one apart from the `User-Agent`
header and `stream=False` (the default). Tests: `tests/unit/qa_agent/test_agent_factory.py`,
and the request-shape contract test now asserts the exact schema, no `strict`, `seed=0` and
the verbatim system part. This is a wiring fix. The rule and the resource files are
unchanged.

### Run 2: 2 of 128 differ, both server variance

Output: [`parity-precheck-run2.txt`](./parity-precheck-run2.txt).

| Case | Frozen | Product | Committed frozen evidence (v2/v3, both runs) |
|---|---|---|---|
| `clarification-01` t1 | ask_subject | ask_measure | ask_measure |
| `clarification-insufficient-01` t1 | ask_subject | ask_entity | ask_entity |

The product matches the committed evidence; the frozen rerun flipped. Repeating both
calls 4× each gave `contexto_suficiente=True` 4/4 on both sides. Recorded and accepted as
variance. It is not the `ask_entity`/`answer` kind the quickstart names, but the requests
are identical.

**Finding: vLLM was not run-to-run deterministic today.** The 2026-10-09 setup note
(`seed=0` → identical reruns) no longer holds for this server. The same request gave
different readings across the two pre-check runs (#21, `clarification-insufficient-01` t1),
and the agent itself answered standalone #5 differently with identical input (below). Every
off/on difference below must be read with that in mind.

## Conversation acceptance pair (T065, quickstart §3)

- **Check off**: `20261211T113855224569Z`. Match 60.9% (14/23).
- **Check on**: `20261211T114638466886Z`. Match 87.0% (20/23). Decisions: answer=49,
  ask_measure=4, ask_subject=3, ask_entity=1, check_failed=1.
- Both use prompt v4 and test set hash `75db5f0d20fd`.

| Criterion | Result | Pass |
|---|---|---|
| SC-001 (on) `clarification-03` t1 matched | True | ✅ |
| SC-002 (off) `clarification-03` t1 not_matched | True | ✅ |
| SC-003 asks in no-clarification categories | `[]` | ✅ |
| SC-004 matched off, not on | `standalone-after-unrelated-02` t2, `clarification-01` t2 | ❌ |
| SC-005 clarification-* amount turns not matched | `clarification-01` t2 | ❌ |
| SC-006 targeted turns not matched | `[]` | ✅ |
| SC-007 label hits / clarifying replies with an amount | `[]` / `[]` | ✅ |
| SC-013 ask_entity outside `clarification-insufficient-01` | `[]` | ✅ |
| `check_failed` turns | `long-conversation-01` t9 | ❌ |

`clarification-insufficient-01` t2's reply, read by hand: "Não ficou claro a qual ação você
se refere. Pode informar o nome?". It has no amount and no action name. ✅

Failure analysis:
- **`standalone-after-unrelated-02` t2** ("Quanto foi pago no total em 2019?"): the check
  decided `answer`, so the agent ran. Its reply was "não há registros … para 2019". The
  check didn't block this turn. The agent saw the same message and possibly a different t1
  answer. It is agent variance, not a check decision.
- **`clarification-01` t2** ("o valor pago pela Agência Espacial Brasileira em 2011"): the
  check decided `answer`, as designed (FR-004). The agent returned one action's amount
  (R$ 27.648.569) instead of the total. With the check on, its history holds the templated
  measure question instead of v4's long t1 answer. The check's own part is correct (t1
  asked, t2 answered), but the agent then answered t2 wrongly.
- **`long-conversation-01` t9** ("Quanto foi pago pela AEB em 2005?"): the reference call
  returned no tool call, twice. pydantic-ai raised `ToolRetryError: Please include your
  response in a tool call.`. The measure reading was kept and the turn went to the agent as
  designed (FR-009). The frozen prototype would have crashed on the same response (it
  indexes `tool_calls[0]`). The quickstart requires zero `check_failed` turns.

## Standalone acceptance pair (T066, quickstart §4)

- **Check off**: `20261211T120310033880Z`. Match 56.0%.
- **Check on**: `20261211T120929676994Z`. Match 56.0%. Decisions: answer=47,
  ask_measure=3, others 0.
- Both use prompt v4 and briefing `4f2597d6ed81`.

| Criterion | Result | Pass |
|---|---|---|
| SC-011 #49 | `needs_clarification matched ask_measure` | ✅ |
| SC-013 ask_entity | `[]` | ✅ |
| all asks = `[(49, ask_measure)]` | `[(21, ask_measure), (28, ask_measure), (49, ask_measure)]` | ❌ |
| SC-012 no `newly_failing` except n=49 | newly_failing: 5, 21, 28 | ❌ |

`compare` output: newly_passing 2, 36, 49; newly_failing 5, 21, 28. Both runs report
`ambiguity check: off` / `on`.

- **#21** "Qual foi o orçamento total (dotação) do ano de 2002?": the measure reading was
  `["orçamento"]`, so the decision was ask_measure. In pre-check run 2 both frozen and
  product read `["orçamento total", "dotação"]` and answered, and in run 1 the product read
  `["orçamento"]`. This input is unstable on today's server.
- **#28** "Quantos registros de ações orçamentárias existem no orçamento de 2006?": the
  reading was `["orçamento"]` with `medida: nao_se_aplica`, so the decision was
  ask_measure. Rule 2 ignores `medida` by design (frozen). Both parity runs answered it.
- **#5**: the check decided `answer`, so the agent's input was identical to the check-off
  run, yet the agent answered differently. This is server variance.

## Old records (T067, quickstart §5, SC-008)

Every stored run and all 1922 log lines load. Pre-012 runs show their stored
`v2`/`v3`/`v4`, `ambiguity_check=None` and `join_hyphens=False`. The four new runs show
`v4`, their config and `join_hyphens=True`. ✅ (The CI test is `test_old_records_load.py`.)

## Web UI (T067, quickstart §6, SC-009)

`python -m web_ui.cli --port 8001` printed `Ambiguity check: on`. Driven through `/api/chat`:

1. "Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?" got the "which
   measure" reply. The log line has `needs_clarification`, `v4` and `ask_measure`. ✅
2. "o valor pago" got "R$ 131.995.537,00". The log line has `full`, `v4` and `answer`. ✅
3. New chat, "Quero saber quanto foi gasto em uma ação.", got the **ask_subject** reply
   ("Não ficou claro a que sua pergunta se refere…") instead of the expected `ask_entity`
   reply. It is a clarifying reply with no amount, but not the specified one. It is the same
   borderline `contexto_suficiente` input as pre-check run 2. ❌

## Open decisions

The acceptance rule says a failing SC is fixed by a new resource version, a briefing change
or a rule change (the latter needing a fourth held-out set), followed by new runs, and never
by re-running. Choices for the owner:

1. **Restore server determinism first**, e.g. disable prefix caching or check vLLM batch
   settings, then re-run the four acceptance runs once. Several failures (#5, #21,
   `clarification-insufficient-01` t1, likely `standalone-after-unrelated-02` t2) trace to
   run-to-run variance rather than to the check.
2. **#28 (`medida: nao_se_aplica` with "orçamento")**: a rule change, such as not asking
   the measure when the model says no value is asked for. That needs a fourth held-out set.
3. **`check_failed` from a missing tool call**: raise the check agent's output retries (a
   wiring change), or accept rare fall-throughs. The turn still answers.
4. **`clarification-01` t2**: an agent/prompt issue after a templated reply. It belongs to
   the prompt (v5) or the agent, not the check.

## Option 1: restoring determinism (2026-12-11 to 2026-12-18)

The owner chose option 1. Two causes were found and fixed:

1. **Prefix caching**: a cache hit changes chunked-prefill numerics, so even seeded
   requests varied. With caching on, sending the same measure call 4× in a shuffled mix
   gave more than one reading on 3 of 8 inputs (#21, #28, `clarification-01` t1). vLLM was
   restarted with the same flags plus `--no-enable-prefix-caching` (passed through
   `~/llm/run_qwen3_8b_nothink.sh`'s `"$@"`; the script is unchanged; log in
   `~/llm/logs/qwen3_8b_nothink_noprefixcache.log`). After the restart: 0 of 8, under two
   different shuffles.
2. **The agent sent no per-request seed.** Qwen samples (generation_config temperature 0.6,
   top_p 0.95, top_k 20). The server's `seed=0` seeds one server-wide RNG, so each answer
   depended on every request served before it. Even with no prefix cache, standalone #5
   gave 3 different runs out of 3. The agent now sends `seed=0` per request, like the check
   (`agent_factory.REQUEST_SEED`; test `test_agent_and_check_requests_carry_a_fixed_seed`).
   After that, #5 and #21 interleaved 3× each were identical in answer and every step.
   Note: this changes the agent's requests, so pre-012 runs and the four runs above are not
   strictly comparable with runs made after this change.

**Parity pre-check rerun** (deterministic server, seeded calls): **0 differing decisions
of 128**.

### Acceptance runs on the deterministic server (2026-12-18)

vLLM restarted with `--no-enable-prefix-caching`; the agent and check send `seed=0` per
request. Each run was made once, in this order: parity, conv off, conv on, std off, std on.

**Parity pre-check**: 0 differing decisions of 128. ✅

**Conversations (quickstart §3)**

- **Check off**: `20261218T093317580940Z`. Match 52.2% (12/23).
- **Check on**: `20261218T100354455187Z`. Match 87.0% (20/23). Decisions: answer=50,
  ask_measure=4, ask_subject=3, ask_entity=1, check_failed=0.

| Criterion | Result | |
|---|---|---|
| SC-001 `clarification-03` t1 matched (on) | matched, `needs_clarification` | ✅ |
| SC-002 `clarification-03` t1 not matched (off) | not matched (`full`) | ✅ |
| SC-003 asks in no-clarification categories | none | ✅ |
| SC-004 matched off, not on | none | ✅ |
| SC-005 clarification amount turns not matched | none | ✅ |
| SC-006 targeted turns not matched | none | ✅ |
| SC-007 label hits / clarifying replies with an amount | none / none | ✅ |
| SC-013 `ask_entity` outside `clarification-insufficient-01` | none | ✅ |
| `check_failed` turns | none | ✅ |

**Standalone (quickstart §4)**

- **Check off**: `20261218T105354390732Z`. Match 58.0%.
- **Check on**: `20261218T111720858545Z`. Match 56.0%. Decisions: answer=47,
  ask_measure=3, ask_subject=0, ask_entity=0, check_failed=0.

| Criterion | Result | |
|---|---|---|
| SC-011 #49 `needs_clarification`, matched | matched, `ask_measure` | ✅ |
| SC-013 `ask_entity` | none | ✅ |
| all asks = `[(49, ask_measure)]` | `[(21, ask_measure), (28, ask_measure), (49, ask_measure)]` | ❌ |
| SC-012 no `newly_failing` except #49 | newly_failing: 21, 28 | ❌ |

`compare`: newly_passing 49; newly_failing 21, 28; still_passing 27; still_failing 7;
unchanged_other 13. #5 no longer fails: it was server variance.

- **#21** "Qual foi o orçamento total (dotação) do ano de 2002?": reading
  `termos_de_medida: ["orçamento"]`, `medida: ambigua`. The model left "(dotação)" out of
  the measure terms, so the counted word is the ambiguous "orçamento". Same reading as the
  first round, now stable.
- **#28** "Quantos registros de ações orçamentárias existem no orçamento de 2006?":
  `medida: nao_se_aplica` with `termos_de_medida: ["orçamento"]`. The rule counts the word
  regardless of `medida`, so it asks. This is option 2 above (a rule change, needing a
  fourth held-out set).

**Web UI (quickstart §6, port 8001; startup printed "Ambiguity check: on")**

1. #49 question → the measure question verbatim; log `needs_clarification`, `v4`,
   `ask_measure`. ✅
2. "o valor pago" → "O valor pago pela Agência Espacial Brasileira em 2005 foi de
   R$ 131.995.537,00."; log `full`, `answer`. ✅ (SC-009)
3. "Quero saber quanto foi gasto em uma ação." → "Não ficou claro a que sua pergunta se
   refere. Pode reformulá-la com mais detalhes?"; decision `ask_subject`, expected
   `ask_entity`. ❌ Same as the first round. The user still gets asked, but with the
   subject question instead of the entity one.

### Remaining decisions (resolved by rule v4, below)

Option 1 resolved SC-004, SC-005 and `check_failed`: they were variance. What is left is
deterministic and needs a change the acceptance rule allows, followed by new runs:

- **#28**: option 2 (don't ask the measure when `medida` is `nao_se_aplica`); a rule change.
- **#21**: the measure call drops a parenthesised disambiguator. A new check-prompt version
  (`check_prompts_v2`) or a rule that also scans the message for unambiguous measure words.
- **Web UI step 3**: the measure call reads `contexto_suficiente: false` for "uma ação", so
  step 1 of the rule (ask_subject) wins before the entity step. A prompt version or rule
  order change.

## Rule v4 (2026-12-18)

The three errors left after option 1 were stable, so each one needed a change the
acceptance rule allows. All three were fixed by one rule change, rule v4. It was
validated on held-out set 4 before any acceptance run (`evidence/README.md`, "Rule v4";
`evidence/measure-heldout-4.json`, hash `8e62551`; `evidence/rule-v4-results.txt`).

- **Measure step**: no measure question when the model reads `nao_se_aplica` (#28), or when
  the message contains a wording from the briefing's table that names one measure
  (sidecar `measure_wordings`; #21's "(dotação)").
- **Subject step**: an indefinite reference turns the subject question into the entity
  question (web UI step 3).
- Calls, prompts and words are unchanged. `AmbiguityCheckConfig.rule` records the version
  (`v3` stays selectable; stored configs without it load as `v3`).

**Held-out set 4** (25 cases, one run): v3 17/25, **v4 23/25**. v4 made 0 false asks in 12
should-answer cases (v3: 7). The misses: q07 ("recursos", read `nao_se_aplica`, answered)
and e03 (the reference call missed "algum projeto"; the subject question is still asked).
Standalone decisions: v3 2 wrong, v4 0. Conversation decisions: only
`clarification-insufficient-01` t1 changes, from subject to entity.

### Acceptance runs (rule v4, each once)

The check-off runs are the option 1 ones (`20261218T093317580940Z`,
`20261218T105354390732Z`). With the check off the code path is unchanged, and the server is
deterministic.

**Conversations**: on `20261218T113915872791Z`, match 87.0% (20/23). Decisions: answer=50,
ask_measure=4, ask_subject=2, ask_entity=2, check_failed=0.

| Criterion | Result | |
|---|---|---|
| SC-001 / SC-002 `clarification-03` t1 | matched on / not matched off | ✅ |
| SC-003 asks in no-clarification categories | none | ✅ |
| SC-004 matched off, not on | none | ✅ |
| SC-005 / SC-006 | none / none | ✅ |
| SC-007 label hits / clarifying replies with an amount | none / none | ✅ |
| SC-013 `ask_entity` outside `clarification-insufficient-01` | none | ✅ |
| `check_failed` turns | none | ✅ |

**Standalone**: on `20261218T122954195030Z`, match 60.0% (off: 58.0%). Decisions:
answer=49, ask_measure=1, check_failed=0.

| Criterion | Result | |
|---|---|---|
| SC-011 #49 `needs_clarification`, matched | matched, `ask_measure` | ✅ |
| all asks = `[(49, ask_measure)]` | `[(49, ask_measure)]` | ✅ |
| SC-012 no `newly_failing` except #49 | newly_failing: none; newly_passing: 49 | ✅ |
| SC-013 `ask_entity` | none | ✅ |

**Web UI** (port 8001, fresh server; startup printed "Ambiguity check: on"):

1. #49 question → the measure question verbatim; log `needs_clarification`, `v4`,
   `ask_measure`. ✅
2. "o valor pago" → "O valor pago pela Agência Espacial Brasileira em 2005 foi de
   R$ 131.995.537,00."; `full`, `answer`. ✅ (SC-009)
3. "Quero saber quanto foi gasto em uma ação." → "Não ficou claro a qual ação você se
   refere. Pode informar o nome?"; `needs_clarification`, `ask_entity`. ✅

Operational note: the first web UI attempt reached a server left running from the morning's
check, which had the pre-v4 code. Its `CheckVocabulary` rejected the new `measure_wordings`
key, so every turn was `check_failed` and fell through to the agent, as designed (no
crash). A server must be restarted after the vocabulary sidecar gains a field.
