# Results: 012 Ambiguity Check Before Answering

**Date**: 2026-12-11 · **Model**: `qwen3-8b-nothink` (local vLLM, `localhost:8000`) ·
**Prompt**: v4 · **Check resources**: prompts `v1`, words `pt_v1`

**Verdict: acceptance FAILS** on SC-004, SC-005, SC-012 (standalone), the `check_failed`
gate, and the web UI entity step. Per the acceptance rule, nothing was re-run or tuned
after the runs. The failures and their causes are below. The fix needs a decision (see
"Open decisions").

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

## Option 1: restoring determinism (in progress, 2026-12-11)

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

**Not yet done**: the four acceptance runs were started and stopped by request before
finishing; no run file was saved. To continue: start vLLM with `--no-enable-prefix-caching`
(command in the log above), run quickstart §3 and §4 once, judge them, do the web UI
check (§6), and replace the verdict at the top of this file.
