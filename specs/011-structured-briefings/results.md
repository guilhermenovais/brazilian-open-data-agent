# Results: Structured YAML Briefings and LLM-Assisted Briefing Generation (011)

Live evaluation, 2026-10-23 (T051–T055, T077–T084, T086).

- **Target**: `Qwen/Qwen3-8B-AWQ` at `http://localhost:8000/v1` (local vLLM), thinking off,
  started with `~/llm/run_qwen3_8b_nothink.sh --structured-outputs-config '{"backend":
  "xgrammar", "disable_any_whitespace": true}'`. That script serves the model under the name
  **`qwen3-8b-nothink`**, so that is the `model_name` in every run file and log line below. The
  010 convention keeps the name distinct so run files tell thinking on and off apart.
- **Prompts**: unchanged defaults. The standalone set uses `system_v2`, the conversations use
  `system_v3`, and generation uses `generate_v1`. `git diff main -- src/qa_agent/prompts` is
  empty.
- **Retry policy**: `max_attempts=3, waits 2.0s x2.0 (cap 60.0s)`. History limit 16000.
- **Test sets**: standalone `data/testsets/orcamentos-aeb-csv.json` (50 questions, content
  hash `fa66647e…`). Conversations `data/testsets/conversations/orcamentos-aeb-csv-conversations.json`
  (19 conversations, 56 turns, 18 scored).

Every number below comes from the run files and logs, through
`specs/011-structured-briefings/analyze_runs.py` or `testset_runner compare`.

> **Baseline note.** The spec quotes 92.0% for the Markdown briefing on the standalone set.
> On today's test set content (`fa66647e…`, after the 2026-10 disambiguation commits) and
> this target, the Markdown briefing scores **60.0%**. That is the same as the 010
> thinking-off run on the same content (`20261009T120950189471Z`, 60.0%). The 92.0% figure
> belongs to an earlier test set and target, so all comparisons here use today's
> measured baseline. SC-005's "≥ about 82%" is read as "at most 10 pp below the manual
> briefing measured today".

## Outcome per success criterion

| SC | Target | Measured | Met? |
|---|---|---|---|
| SC-001 manual structured briefing | 0 violations; every Markdown fact has a YAML location | `briefings.cli validate data/briefings/orcamentos-aeb-csv.yaml` → `0 violations`. `conversion-facts.md` maps every fact; one fact is stated more precisely (orderings hold on all 438 rows) | Yes |
| SC-002 a structured configuration matches Markdown within the margin on both sets | ≥ 1 configuration | none (see US2). Markdown stays the default | **No** (documented, as FR-016 requires) |
| SC-003 every violation kind detected; all errors in one report | 12/12 kinds | `tests/contract/briefings/test_validator.py`: one test per kind (guarded by `test_every_violation_kind_has_a_test`) plus `test_all_violations_reported_at_once` | Yes |
| SC-004 generated briefing valid with no manual edit | 0 violations | first live run: exit 0, `0 violations`, 7 calls, 0 retries, 56 s. Seeds 1–3: all valid | Yes |
| SC-005 generated accuracy ≤ 10 pp below manual (standalone, same model/prompt/renderer) | gap ≤ 10 pp | see US4 | see US4 |
| SC-006 traceability | every answer → fingerprint, source, renderer; generated briefing → generation run | checked on run `20261023T111148458985Z` and generation seed 1 (T086, below) | Yes |
| SC-007 profile fingerprint stable | 100% of fixtures | `test_profile_fingerprint_is_stable` (4 fixtures). AEB profiled twice → `2a7d9f756f57…` both times | Yes |
| SC-008 no profiled value from the model | 0 | `test_profiled_values_come_from_the_profile_only` (merge), plus `test_semantic_output_models_contain_no_profiled_path` (schema) | Yes |

## US2: three briefing configurations (FR-014 – FR-016)

| Configuration | Standalone run | Correct | Conversation run | Scored turns matched | Fingerprint |
|---|---|---|---|---|---|
| (1) Markdown, `data/briefings_markdown` | `20261023T105640603932Z` | **30/50 (60.0%)** | `20261023T105642336268Z` | **14/18 (77.8%)** | `4f2597d6ed81` |
| (2) structured, YAML renderer, `data/briefings` | `20261023T111148458985Z` | 27/50 (54.0%) | `20261023T111150248408Z` | 11/18 (61.1%) | `11764f1e47af` |
| (3) structured, Markdown renderer, `data/briefings` | `20261023T112802918462Z` | 28/50 (56.0%) | `20261023T112805362532Z` | 12/18 (66.7%) | `51bd3cfe83d0` |

The Markdown runs' fingerprint, `4f2597d6ed81…`, equals the pre-feature fingerprint of
`orcamentos-aeb-csv.md` recorded in T003. The move to `data/briefings_markdown/` is
byte-identical (US2-4, also pinned by `test_markdown_source_fingerprint_unchanged`). Each run
report printed its `Briefing: source=… renderer=… root=…` line.

**Briefing size** (rendered through the real source; tokens from vLLM `/tokenize`, which is the
evaluated model's tokenizer):

| Configuration | Characters | Tokens |
|---|---|---|
| (1) Markdown | 10,863 | 3,156 |
| (2) structured / YAML | 12,150 | 3,751 |
| (3) structured / Markdown | 11,662 | 3,690 |

**`compare`** (standalone; both show `Briefing configuration differs: yes`):

```text
(1) vs (2): still_passing 26, newly_failing 4 (n=8, 14, 18, 19), newly_passing 1 (n=48),
            still_failing 6, unchanged_other 13
(1) vs (3): still_passing 26, newly_failing 4 (n=2, 8, 19, 29), newly_passing 2 (n=5, 31),
            still_failing 5, unchanged_other 13
```

**FR-016 decision.** The noise margin is **2 questions on the standalone set and 1 scored
turn on the conversation set**. This margin is **assumed, not a measured run-to-run spread**
(FR-015). Each configuration was run once.

| Configuration | Standalone vs (1) | Conversations vs (1) | Qualifies? |
|---|---|---|---|
| (2) structured / YAML | −3 questions (margin −2) | −3 scored turns (margin −1) | No |
| (3) structured / Markdown | −2 questions (within margin) | −2 scored turns (margin −1) | No |

No structured configuration does at least as well as the Markdown briefing on both sets, so
**the Markdown briefing stays the default** (`BriefingSettings` unchanged:
`source="markdown"`, `root=data/briefings_markdown`). SC-002 is not met. The structured
briefing has the same facts (SC-001) but is about 17–19% larger in tokens. On these single
runs the model did slightly worse with it on both sets, and the YAML rendering did worst.
Questions 8 and 19 (both "empenhado em …" lookups) failed under both structured renderings
and passed under Markdown. With one run per configuration this may be noise. Repeated runs
per configuration would separate the two, and that is the obvious next measurement.

**Conflict check** (quickstart §3, T053). With `orcamentos-aeb-csv.md` copied into
`data/briefings/`, the question errored with
`BriefingConflictError: Conflicting briefings for 'orcamentos-aeb-csv' in 'data/briefings':
orcamentos-aeb-csv.md, orcamentos-aeb-csv.yaml` and did not fall back. The copy was removed
afterwards, and `git status` shows no stray file.

## US3: generating the AEB briefing

**Profile** (T077). `briefing_generator.cli profile orcamentos-aeb-csv` gives fingerprint
`2a7d9f756f578e10…` on two runs (SC-007). It matches the planning evidence (research R6/R7):

- the 4 FKs of `tb_orcamentos` (`fk_acao`, `fk_programa`, `fk_unidade`, `fk_ano`), each with
  coverage 1.0, and no other FK;
- `tb_orcamentos` `same_as` `tb_geral` (alignment `id_orcamento`);
- `empenhado ≥ liquidado`, `liquidado ≥ pago` and `dotacao_atual ≥ pago` in all 438 rows;
- `dotacao_atual ≥ empenhado` failing in 8 rows and `dotacao_atual ≥ liquidado` in 5;
- `pago = 0` in 36 rows, and no negatives;
- `metadados.csv` as a hint.

The profiler also reports the implied `empenhado ≥ pago` (438/438), and `empenhado = 0` (24)
and `liquidado = 0` (36). Profiling takes about 0.02 s.

**Generation** (T078). The command was `generate orcamentos-aeb-csv --seed 1`. It exited 0
with `0 violations` and **no manual edit** (SC-004): 7 calls (1 dataset + 6 files), 0 retries,
17,044 input + 5,397 output tokens, 56 s, as the plan's Performance Goals expected. The log
line holds calls, retries, tokens, dropped items and both fingerprints. Items dropped by the
merge:

- 9 `same_as_field`: the model described `tb_orcamentos`' columns although they are described
  on `tb_geral`;
- 2 `synonym_conflict`, such as "Valor disponível para ação" claimed by both `empenhado` and
  `liquidado`, and the bare id "1" claimed by several id columns.

**Protection** (T079). With `reviewed_by: someone`, `generate` exited 3 with no model call,
left the file unchanged and logged `skipped_reviewed`. With `--force` it printed the diff and
replaced the file (`reviewed_by: null` again).

**Finding: the seed does not make generation reproducible.** Research R10 assumed that a
per-request seed makes reruns identical. The second `--seed 1` run (the `--force` one) gave a
different briefing from the first: different wording in most semantic fields, and 5,693 vs
5,397 output tokens. The third `--seed 1` run (`generated/seed1`) was identical to the second
apart from `profiled_at`. So reruns are *usually* but not *always* identical. A likely cause,
not verified here, is vLLM batching or prefix caching on the first request after the test-set
runs. The provenance and the log record the seed, but the seed does not pin the output. The
output fingerprint does: it identifies the exact file used (SC-006).

## US4: how good is the generated briefing

### Seed variation (FR-030, T080–T081)

All three seeds produced valid briefings (0 violations), each with 7 calls, 0 retries and
17,044 input tokens:

| Seed | Output tokens | Duration | Output fingerprint | Dropped | Size (YAML rendering) |
|---|---|---|---|---|---|
| 1 | 5,693 | 56 s | `fd64f6dfcf7f` | 9 `same_as_field`, 4 `synonym_conflict` | 17,699 chars / 5,240 tokens |
| 2 | 5,574 | 55 s | `a24e246d5827` | 9 `same_as_field`, 1 `synonym_conflict` | 16,857 chars / 5,075 tokens |
| 3 | 5,816 | 57 s | `8f0d181e4aa9` | 9 `same_as_field`, 5 `synonym_conflict` | 17,214 chars / 5,232 tokens |

Items present in k of 3 outputs, compared after `text_matching.normalize`:

| Kind | 3/3 | 2/3 | 1/3 | Notes |
|---|---|---|---|---|
| ai_context synonyms | 0 | 3 | 12 | no dataset-level synonym is stable |
| field synonyms | 8 | 20 | 35 | stable ones are generic ("valor pago", "código da ação") |
| value synonyms | 73 | 24 | 111 | mostly noise: ordinals and numbers for id columns ("1 ← primeiro ano"); `AEB` in 2/3; `MCTIC` in 1/3; `MCT`, `MCTI` in 0/3 |
| question terms | 3 | 1 | 9 | only `empenhado`, `liquidado`, `pago` (the column names themselves) are stable |
| ambiguities | 4 | 0 | 3 | all of them are pairs of column names, not citizen wording |
| cannot_answer | 0 | 0 | 9 | every run phrases a different, mostly narrow, limit |

Generation is stable in structure, because the profile fixes it. It is unstable in vocabulary:
most citizen-facing terms appear in only one run of three.

### Accuracy, manual vs generated (FR-031, T082)

FR-016 kept the Markdown default, so the comparison uses the better structured renderer from
US2, the **Markdown renderer** (configuration 3). Manual and generated briefings are compared
on the same model, system prompt and renderer. Seed 1 was chosen by rule, before scoring.

| Briefing (structured, Markdown renderer) | Standalone | Conversations (scored turns) | Fingerprint |
|---|---|---|---|
| manual `data/briefings` (US2 runs `20261023T112802918462Z` / `20261023T112805362532Z`) | 28/50 (56.0%) | 12/18 (66.7%) | `51bd3cfe83d0` |
| generated `generated/seed1` (runs `20261023T114843860628Z` / `20261023T114846238222Z`) | **28/50 (56.0%)** | **9/18 (50.0%)** | `b4c96cf5f3c9` |
| gap | **0.0 pp** | −16.7 pp (−3 turns) | |

`compare` manual vs generated (standalone): still_passing 24, newly_passing 4 (n=2, 8, 19, 29),
newly_failing 4 (n=9, 12, 31, 36), still_failing 5, unchanged_other 13.

The questions that differ:

- Newly failing with the generated briefing:
  - n=9 "orçamento previsto" for launch vehicles. The generated briefing has no "orçamento
    previsto → `dotacao_atual`" term.
  - n=12, an "empenhado" lookup.
  - n=31, the average "empenhado" per action.
  - n=36, the total paid by the AEB across all years.
- Newly passing:
  - n=2, 8 and 19, three "empenhado" lookups that failed with the manual structured
    briefing under this renderer and passed with the Markdown briefing (n=8 and 19 failed
    under both structured renderings).
  - n=29, distinct actions in 2008.

The swaps are evenly split (4 and 4) and mostly within the "empenhado" lookups, which flip
between runs regardless of briefing. They look more like run-to-run variation than a briefing
effect.

Conversations lost three scored turns. Each is the turn *after* an unscored opening turn,
and in each the generated-briefing run answered with a wrong figure where the manual run was
right:

- `clarification-01` t2, "o valor pago pela AEB em 2011": R$ 214,688,562 instead of
  108,537,469, about twice the total.
- `clarification-03` t2, "o valor pago": one action's value (R$ 46,219,753) instead of the
  AEB total for 2005 (131,995,537).
- `follow-up-reference-03` t2, "empenhado nesse programa": it lost the program referred to
  and ranked programs again.

Neither briefing made the agent ask a clarifying question in these conversations (the opening
turns were answered as `full`/`partial`). So this is not about the ambiguities entries. It is
about the agent querying the wrong scope, and one run per side cannot tell how much of it is
the briefing. The doubled 2011 total is consistent with summing both `tb_geral` and `tb_orcamentos`. Both
renderings say `tb_orcamentos` holds the same information as `tb_geral`: the renderer adds
that line from `same_as`. Only the manual briefing adds the instruction to use `tb_geral` for
simple sums and that the two are "não dados complementares". The generated one instead calls
`tb_orcamentos` "útil para responder perguntas sobre o desempenho financeiro". That is a
plausible, not verified, cause.

### VALID-style review of `generated/seed1` against the manual briefing (T083)

Following the market survey's VALID review (`evidence/pesquisa-mercado-privado.md`), field by
field. YAML locations refer to `generated/seed1/orcamentos-aeb-csv.yaml`.

**Recovered (correct and useful)**

- Structure is all code-made and matches the manual briefing: 6 datasets, `tb_geral` primary
  (role chosen by the model), `tb_orcamentos` `same_as: tb_geral`, the 4 FK relationships,
  period `data_ano` 2000–2019 (the model chose the field; code computed min/max), row and
  distinct counts, and both units as `coverage.entities`.
- Quality facts are code-made and correct: the 8-row and 5-row ordering failures, `pago = 0`
  in 36 rows, and the orderings holding on all 438 rows. The manual briefing states the same.
- Value synonym `Agência Espacial Brasileira ← AEB` on `tb_geral.nome_unidade`
  (`datasets[0](tb_geral).fields[2](nome_unidade).value_synonyms`). This is the single most
  important vocabulary item, and it was found.
- Basic field descriptions of ids, years, unit/program/action names, and `unit: reais` on the
  four money fields.

**Missed (in the manual briefing, absent here)**

- Citizen vocabulary for the measures. The manual briefing's `question_terms` map "gasto",
  "gastou", "pagamento", "desembolso" → `pago`, and "orçamento previsto", "autorizado" →
  `dotacao_atual`. The generated terms are only the column names plus wrong words (below).
  "gasto" appears nowhere, although it is the most common citizen word for `pago`.
- `MCT` and `MCTI` as former names of the MCTIC, and the MCTI ambiguity. MCTIC itself
  appears as a value synonym in only one of the three seeds.
- The ambiguity of "orçamento" / "valor do orçamento" / "recursos" (no measure implied), and
  the counting-question rule ("quantas ações tiveram execução" counts rows).
- Coverage limits. `cannot_answer` has 2 vague items ("órgãos não mencionados", "setor não
  mencionado"). It misses the years outside 2000–2019, monthly/creditor/source/expense-nature
  granularity, inflation-adjusted values and justifications. `answers` misses rankings and
  time series.
- Relationship notes. The 34 of 116 actions that change program across years, and the 11/7
  programs per unit, are not inferable from the profile, and the notes say only "Relaciona
  orçamentos com …".
- Money values are whole reais, not thousands (the unit is just "reais").
- The `metadados.csv` caveat: its wording is not the official budget terminology.

**Unsupported or wrong statements**

| Location | Statement | Problem |
|---|---|---|
| `question_terms[0].terms` | "disposição" → `dotacao_atual` | not a term for dotação; unsupported |
| `question_terms[1].terms` | "disponível" → `empenhado` | taken from `metadados.csv` ("Valor disponível para a realização da ação"); wrong for empenho |
| `question_terms[2].terms` | "liquido" → `liquidado` | "líquido" (net) is not "liquidado" (settled); wrong |
| `question_terms[3].terms` | "homologado" → `pago` | from `metadados.csv` ("Valor homologado para a ação"); not budget terminology |
| `ambiguities[0].note` | "a dotação atual é o valor disponível para a ação, enquanto o empenhado é o valor disponível para a realização da ação" | confuses the two; copies the source text the prompt said may be wrong |
| `ambiguities[1].note` | "o pago é o valor homologado" | same: the hint text taken as truth |
| `datasets[0](tb_geral).fields[7](liquidado).ai_context.synonyms` | "Valor disponível" | wrong meaning |
| `datasets[0](tb_geral).fields[5](dotacao_atual).description` | "Valor total disponível para o orçamento" | vague; not "autorizado" |
| `quality[*]` notes | e.g. "pago = 0 … pode indicar que a ação não foi paga ou não foi homologada"; "dotacao_atual ≥ pago … pode indicar que a ação foi realizada ou não foi paga" | tautological or meaningless interpretations. The facts are right (code-made); the notes add nothing |
| `datasets[1..5].fields[*].value_synonyms` on id columns | "1 ← primeiro ano", "2 ← dois", program ids → "Programa 2" | technically stored values (so the merge kept them), but noise that can mislead lookups |
| `datasets[5](tb_unidades_orcamentarias).fields[1](nome_unidade).value_synonyms` | MCTIC ← "Ministério da Tecnologia" | not a name the ministry used |

**Ambiguity over guessing (US3-10).** No. The two `ambiguities` entries are pairs of column
names with definitions copied from the hint file. None is a reading of a citizen's word, and
the real ambiguities ("orçamento", "MCTI") were not recorded. On this evidence the 8B model
does not follow the "ambiguity instead of guess" instruction. It also does not follow the
"hints may be wrong" instruction: `metadados.csv` was the main source of its wrong
statements.

### Conclusion (T084)

**SC-005: met on its stated measure.** On the standalone set, with the same model, system
prompt and renderer, the generated briefing scores the same as the manual one (56.0% vs
56.0%, gap 0 pp ≤ 10 pp). Against the Markdown default (60.0%) it is 4 pp lower. Two caveats:

1. The standalone set mostly asks lookups by action name, unit and year, with the measure
   named in the question. The code-made structure (files, `same_as`, relationships, value
   lists in the tools) carries most of what those questions need, and the generated
   briefing has it all. The gap the review finds is in citizen vocabulary, ambiguities and
   file-usage guidance. The **conversation set** shows a gap: the generated briefing is
   16.7 pp lower (3 turns), all of them wrong-scope sums.
2. Single runs per side. The 4 ↔ 4 question swaps are within the assumed 2-question margin's
   spirit, but neither the 0 pp gap nor the −3 turns is a measured spread.

**SC-004: met.** Every generation was valid without edits (4 runs, 0 violations, 0 retries).
**SC-006, SC-007, SC-008: met** (sections above and tests). **SC-002: not met.** The structured
manual briefing did not match the Markdown one within the margin, so Markdown stays the
default.

**What would improve the generator.** In order of the review's evidence:

1. Stop the hint text from becoming definitions. Most wrong statements come from
   `metadados.csv`, despite the prompt's warning.
2. Ask explicitly for the measure vocabulary of public budgets, and for "which words don't
   name a measure" as ambiguities.
3. Drop value synonyms on id/key columns, and synonyms that normalize to the stored value
   itself. This is a mechanical merge rule.
4. Skip the field part of the per-file call for `same_as` files. That removes the 9
   `same_as_field` drops and one call's worth of tokens.

Items 1–2 need a `generate_v2.md`, a new prompt version (Engineering Principle 8) that is
out of this feature's scope. Items 3–4 are code changes to the merge and to inference.

## Traceability (SC-006, T086)

- Standalone run `20261023T111148458985Z` records `briefing = {source: structured,
  renderer: yaml, root: data/briefings}` and fingerprint `11764f1e47af…`.
  `data/logs/qa_agent_runs.jsonl` has 50 entries for its questions in the run's window, all
  with the same `briefing` record `{source: structured, renderer: yaml, root: data/briefings,
  fingerprint: 11764f1e47afb79c…}`.
- Generated briefing `generated/seed1/orcamentos-aeb-csv.yaml`: the seed-1 entry in
  `data/logs/briefing_generations.jsonl` has a `profile_fingerprint` equal to the file's
  `provenance.profile_fingerprint` (`2a7d9f756f57…`), and an `output_fingerprint` equal to
  the SHA-256 of the file (`fd64f6dfcf7f…`).

## Deviations from the plan, recorded

- **Served model name** `qwen3-8b-nothink` instead of `Qwen/Qwen3-8B-AWQ`, as explained at the
  top. The quickstart's prerequisites were updated (T087).
- **`compare` layout**: the per-run `briefing:` lines are printed after the existing
  fingerprint block (`Run A briefing: …`, `Run B briefing: …`), not inside each run's block.
  That keeps the line positions the existing CLI tests assert. The run reports print
  `Briefing: …` as specified. One existing test asserts the conversation report line by
  line; it gained the two new lines.
- **Root constants**: T003 named two tests that hard-code `data/briefings`. Nine more files
  did (seven contract tests, one web UI test, and `qa_agent/eval_harness.py`), and all were
  pointed at `data/briefings_markdown`. That is a constant-only change.
- **Merge drop kinds**: two kinds were added to data-model §5's list. `duplicate_primary` is
  for a second `primary` role. `same_as_field` is for field descriptions given for a
  `same_as` dataset.
- **Profiler**: Decimal columns are never key candidates, and a key column of a file is never
  an FK (the stricter reading of R7 rule 1, needed on AEB where `tb_acoes` has two unique
  columns). The `same_as` direction is decided by which file has more text columns. Both
  files must hold the same information both ways, which rejects a one-column key table.
- **pydantic-ai 2.45** has no `output_retries` argument. The output budget is
  `Agent(retries={"output": N})` with the same semantics.
