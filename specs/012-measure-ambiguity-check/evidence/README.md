# 012 evidence: held-out entity cases

- `entity-heldout.json`: 18 cases written and labelled **before** any run of the entity rule on them (7 ask, 11 answer). Labels were checked against the action/program names in `tb_geral.csv` for the year asked, not against the rule.
- `frozen_rule.py`: the check as the spec describes it (FR-002/003/004/016), frozen before the run: one narrow call with three fields, then the fixed rule. `run_frozen.py` runs it on the held-out cases, the 50 standalone questions and the 58 conversation turns (history from run `20261211T094901983341Z`).
- `frozen-results-20261211.txt`: the one run's raw output (`qwen3-8b-nothink`, seed 0, local vLLM). Reproduce from the repo root with `.venv/bin/python specs/012-measure-ambiguity-check/evidence/run_frozen.py specs/012-measure-ambiguity-check/evidence` (needs the server).

## Results

| Set | Result |
|---|---|
| Held-out, should not ask (11) | 11 answered, **0 false asks** |
| Held-out, should ask (7) | **4 asked**, 3 missed |
| Standalone (50) | **5 wrong decisions**: #2 ask_entity; #21, #25, #28, #29 ask_measure |
| Conversations (58) | asks exactly on the 7 targeted turns (measure, subject, `clarification-insufficient-01` t1/t2); 0 elsewhere |

## Misses on held-out "should ask"

- **h01** "um programa da AEB": the reference was copied with the unit ("da AEB"), so a content word remained. The indefinite rule didn't apply, and "aeb" matched no name.
- **h04** "ação de infraestrutura": the names are spelled "Infra-Estrutura", which normalizes to two words. Prefix matching finds 0 names instead of 3.
- **h07** "o de política" (a reply to "which program?"): the call returned "programa" from the history, not the literal "de política". The literal-presence guard dropped it, so nothing was checked.

## Regressions on the standalone set

- **Measure rule, 4 false asks (#21, #25, #28, #29).** With the third field (`mencoes`) in the same call, the measure-word extraction changed: "orçamento total (dotação)" now yields only "orçamento". The 2-field call of 011 gave 0 wrong decisions on the same 50 questions. So the spec's measure evidence holds only for a call that doesn't also extract references.
- **Entity rule, 1 false ask (#2), and the extraction isn't stable.** "Quanto foi empenhado para o auxílio-transporte dos servidores da AEB em 2000?" got "servidores" as a separate reference (4 names match). An earlier run of the same call, at the same seed, returned one reference and didn't ask. So identical calls can extract differently.

# Split-call rule (option 1): held-out set 2

- **What changed**, decided from set 1's misses before set 2 existed (`frozen_rule_v2.py`):
  - The measure/context call is 011's call, unchanged. A separate call extracts only the references. It runs only when the subject and measure rules let the turn through.
  - Names match when they match in the standard form or with hyphens between letters removed on both sides ("Infra-Estrutura" ~ "infraestrutura").
- `entity-heldout-2.json`: 20 new cases (8 ask, 12 answer), labelled before the run. Hash `4a1e974`.
- `frozen-v2-results-run1.txt` / `-run2.txt`: two identical back-to-back runs. Reproduce with `.venv/bin/python specs/012-measure-ambiguity-check/evidence/run_frozen_v2.py specs/012-measure-ambiguity-check/evidence`.

| Set | Run 1 | Run 2 |
|---|---|---|
| Held-out 2, should not ask (12) | 0 false asks | 1 false ask (k17) |
| Held-out 2, should ask (8) | 6 asked entity; k06 asked subject instead (still a clarification, no amount); k02 missed | 5 asked entity, k06 asked subject; k02 and k07 missed |
| Standalone (50) | 1 wrong (#14, false entity ask); **0 measure errors** (fixed) | same |
| Conversations (58) | asks exactly on the 8 targeted turns, including `fresh-chat-follow-up-02` t1, which the single call lost | same |
| Held-out 1 (tuning now, information only) | 16/18 | same decisions |

## What the remaining errors are

- **Fragment references (the main failure).** The model sometimes splits a full name into pieces and lists a generic piece as its own reference:
  - #14 got "satélite" (11 names) next to "imageador óptico" (1 name);
  - k17, run 2 only, got "servidores" (3 names) next to "benefícios obrigatórios" (1 name);
  - set 1's #2 got "servidores" next to "auxílio-transporte".

  In every case another reference in the same message identified exactly one name.
- **Copied examples.** The call sometimes returns the field description's own examples ("uma ação", "aquela do satélite") instead of the message's text. The literal-presence guard drops them, which kept k09 and k11 right but made k02 miss: its real reference was never returned.
- **Run-to-run variance.** Same seed, same server, 3 of 20 held-out decisions differed between the two runs (k07, k17 and one harmless extraction change). Every difference came from the reference call. The measure call didn't vary.

# Fragment guard (v3): held-out set 3

- **What changed** (`frozen_rule_v3.py`), decided from set 2's errors before set 3 was written: a reference that matches several names no longer triggers the entity question when another reference in the same message is identified (an exact match or exactly one name). Indefinite references still always ask.
- `entity-heldout-3.json`: 20 new cases (8 ask, 12 answer). Hash `604ccc6`. m05 and m07 measure what the guard costs. n01–n05 and n10 measure what it fixes.
- `frozen-v3-results-run1.txt` / `-run2.txt`: two identical runs.

| Set | Run 1 | Run 2 |
|---|---|---|
| Held-out 3, should not ask (12) | 0 false asks | 1 (n01: "satélite" extracted alone) |
| Held-out 3, should ask (8) | 3 entity asks + 1 subject ask; 4 missed | same |
| Standalone (50) | **0 wrong decisions** | **0** |
| Conversations (58) | exactly the 8 targeted turns | same |

## Misses (set 3, should ask)

- **m05, m07: the guard's cost, as designed.** One identified item plus one ambiguous item ("Formação de Astronautas e … desenvolvimento de satélites") is answered without asking.
- **m04:** "uma ação do programa Política Espacial" was returned as one reference. The program name resolves it to one name, so the indefinite "uma ação" is lost.
- **m06:** "algum programa" was never extracted; the call returned only "2018".

## Across all three held-out sets (58 cases, first run of each rule on its fresh set)

| Rule | Fresh set | False asks | Should-ask cases that got a clarifying question |
|---|---|---|---|
| v1 single call | set 1 | 0/11 | 4/7 |
| v2 split calls | set 2 | 0/12 (1 in rerun) | 7/8 (6 entity + 1 subject) |
| v3 + fragment guard | set 3 | 0/12 (1 in rerun) | 4/8 (3 entity + 1 subject) |

The rule rarely asks when it shouldn't. It catches only about half of the realistic unidentified references, and the main limit is the reference call: fragments, copied examples, merged references and missing references.

# Rule v4 (subject and measure steps): held-out set 4

- **Why**: on the deterministic server (per-request seed, no prefix caching), the final
  acceptance runs under v3 had three stable errors: standalone #21 and #28 got the measure
  question, and "Quero saber quanto foi gasto em uma ação." got the subject question
  instead of the entity one.
- **What changed** (product `decide(..., rule="v4")`, decided from those three errors
  before set 4 was written):
  - measure step: no measure question when the model reads that no value is asked
    (`medida == "nao_se_aplica"`, #28), or when the message itself contains a wording from
    the briefing's table that names one measure (sidecar `measure_wordings`, matched at a
    word start; #21, "orçamento total (dotação)");
  - subject step: when the context is insufficient, the reference call also runs, and an
    indefinite reference turns the subject question into the entity question.
  The calls, prompts and words are unchanged; v3 stays selectable (`AmbiguityCheckConfig.rule`).
- `measure-heldout-4.json`: 25 new cases (12 answer, 7 ask_measure, 4 ask_entity, 2
  ask_subject), labelled from the briefing before the run. Hash `8e62551`.
- `run_rule_v4.py` / `rule-v4-results.txt`: one run (the server is deterministic). Both
  rules run on the same model readings; the script asserts the measure reading is identical.

| Set | Rule v3 | Rule v4 |
|---|---|---|
| Held-out 4 (25) | 17/25 | **23/25** |
| Held-out 4, should answer (12) | 7 false measure asks | **0 false asks** |
| Held-out 4, should ask measure (7) | 7/7 | 6/7 (q07 missed) |
| Held-out 4, should ask entity (4) | 2/4 (2 got the subject ask) | 3/4 (e03 got the subject ask) |
| Held-out 4, should ask subject (2) | 2/2 | 2/2 |
| Standalone (50) | 2 wrong (#21, #28) | **0 wrong** |
| Conversations (58) | the 8 targeted turns | the same 8; only `clarification-insufficient-01` t1 changes, subject → entity |
| Held-out 1-3 (spent, information) | 16/18, 18/20, 15/20 | the same |

## Misses (set 4)

- **q07** "Quais foram os recursos da Agência Espacial Brasileira em 2019?": the model read
  `nao_se_aplica`, so v4 answers. This is the cost of trusting the model's `medida`: one
  missed ask in 7, against 5 false asks avoided in 12 (p07-p10, and #28).
- **e03** "Qual foi o gasto de algum projeto?": the reference call returned the whole
  message, not "algum projeto", so no indefinite reference was found. The subject question
  is still asked (no amount). Both rules miss it the same way.
