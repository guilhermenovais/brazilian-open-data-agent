# Research: Structured YAML Briefings and LLM-Assisted Briefing Generation

**Feature**: `011-structured-briefings` | **Date**: 2026-10-23 | **Plan**: [plan.md](./plan.md)

The Technical Context had no open `NEEDS CLARIFICATION` items: the spec, its clarifications and
the format study (`evidence/formato-briefing-estruturado.md`) fix the format, the schema keys
and the evaluation protocol. This document records the design decisions the spec leaves to the
plan. Each one gives what was chosen, why, and what was rejected.

Planning evidence came from a prototype profiler run on `data/datasets/orcamentos-aeb-csv`
(scratch script, not committed). Its findings appear in R5–R7 and R12.

---

## R1. Package layout: a framework-free `briefings` package and a thin `briefing_generator`

**Decision**: Put the schema, loader, validator, renderers, profiler and merge in a new package
`src/briefings/` that imports `pydantic`, `pandas`, `yaml` and `data_access`, but never
`pydantic_ai`, `qa_agent` or `dataset_selector`. Put the model call, the generation prompt, the
generation log and the CLI in a new package `src/briefing_generator/`. That is the only place
that imports `pydantic_ai` for this feature. `StructuredBriefingSource` lives in
`dataset_selector/briefing.py` next to `FileBriefingSource`, because that is where the
`BriefingSource` protocol lives.

**Rationale**: Engineering Principle 1. FR-001 requires the schema to be framework-free.
Keeping the merge outside the model wiring means SC-008 ("0 profiled values come from the
model") is tested on a pure function. The validator is reused by three callers: the loader
tests, the generator, and a maintainer CLI subcommand.

**Alternatives rejected**:
- *Everything under `dataset_selector`*: that package selects datasets. Adding profiling and
  generation would mix two concerns and pull pandas profiling into the agent's selection path.
- *One `briefings` package that includes the model step*: that breaks Engineering Principle 1,
  since the profiler and validator would then import `pydantic_ai` transitively.

## R2. Profiled/semantic classification lives in the schema as `Annotated` markers

**Decision**: Every leaf field of the schema models carries one marker in its `Annotated`
metadata: `PROFILED` or `SEMANTIC` (two singleton marker objects in `briefings/schema.py`). A
helper, `field_origins(model) -> dict[path, Origin]`, walks the models and returns the
classification. The validator uses it to decide which fields are compared with the data. The
generator uses it to build the profiled skeleton. A test uses it to prove that the semantic
output models (R9) contain no `PROFILED` path. Some fields are split at sub-field level:
`coverage.period.field` is `SEMANTIC` because the model picks the time field, while
`period.min`, `period.max` and `period.granularity` are `PROFILED` because code computes them
from the chosen field. The full table is in [data-model.md](./data-model.md#field-classification).

**Rationale**: FR-004 requires the classification to live in the schema definition, not in the
YAML file. Annotated metadata keeps it on the field it describes, where pyright and readers see
it. The draft's `# [perfil]` / `# [llm]` comments become redundant and are dropped.

**Alternatives rejected**:
- *`Field(json_schema_extra={"origin": …})`*: this leaks into JSON schemas sent to the model.
- *A separate dict of paths*: it drifts silently when a field is renamed.

## R3. YAML library, canonical serialization, and the YAML 1.1 pitfalls

**Decision**: Declare `pyyaml>=6` as a direct dependency (FR-011). It is already locked at
6.0.3 through a transitive dependency. Load files with `yaml.safe_load`. Serialize with one
function, `briefings.serialize.to_yaml(briefing, include_provenance)`, which does
`model_dump(mode="json", by_alias=True, exclude_none=True)` and then
`yaml.safe_dump(sort_keys=False, allow_unicode=True, default_flow_style=False, width=10_000)`.
Canonical key order is the model's declaration order (Ossie order at the top: `version`,
`name`, `title`, `description`, `ai_context`, then the extensions). The key `from` is a Python
keyword, so it is the alias of the attribute `from_`.

Two YAML 1.1 pitfalls are handled by the schema rather than by special parsing:
- Unquoted `2026-09-18` loads as a `date`, and unquoted `001` loads as the integer `1`. Fields
  that hold stored values (`value_synonyms` keys, `coverage.entities`) are typed `str` in
  pydantic strict mode, so a number or date where text was expected is a schema error with its
  path (FR-006). It is never silently coerced. `safe_dump` quotes number-like strings on output,
  so a file written by code round-trips.
- `provenance.profiled_at` is a `datetime | date` and accepts both forms.

**Rationale**: PyYAML is already in the lock file, `safe_*` never runs arbitrary constructors,
and a single serializer is what makes "canonical" a property of code rather than of whoever
edited the file last.

**Alternatives rejected**:
- *ruamel.yaml*: it round-trips comments, which is not needed, since comments are not part of
  the canonical form. It would be a new dependency.
- *JSON files*: the format study chose YAML, the human-reviewed format of Ossie and Snowflake.

## R4. Source selection, roots, and the Markdown/structured conflict

**Decision**:
- A new typed settings object, `BriefingSettings` (env prefix `QA_BRIEFING_`), with
  `source: Literal["markdown", "structured"]`, `root: Path` and
  `renderer: Literal["yaml", "markdown"]`. It is nested in `AgentSettings` as
  `briefing: BriefingSettings` (default factory, so the env vars are read).
- Roots on disk:
  - `data/briefings/` holds the structured `orcamentos-aeb-csv.yaml` (the path FR-012 fixes).
  - `data/briefings_markdown/` holds the existing Markdown file, moved with `git mv` and kept
    byte-identical, so its fingerprint is unchanged (US2 scenario 4).
  - `data/briefings_generated/` holds generated briefings (FR-017).
- Until the evaluation decides (FR-016), the default is `source=markdown`,
  `root=data/briefings_markdown`. That keeps today's behavior and fingerprint. Switching the
  default is a one-line change to `BriefingSettings`, and results.md records it.
- Conflict rule (FR-008): both `FileBriefingSource.get(key)` and
  `StructuredBriefingSource.get(key)` call a shared helper that raises `BriefingConflictError`
  when `<key>.md` and `<key>.yaml` (or `.yml`) both exist under the root. `list_keys()`
  returns the keys of the source's own extension only. `FileBriefingSource` behaves exactly as
  before on any root without a conflict, and its existing tests stay unedited.
- Failed drafts are written as `<key>.failed.yaml` (FR-026). The structured source lists only
  files whose full suffix is `.yaml`/`.yml` with no `.failed` component, so a draft can never
  be loaded.

**Rationale**: Engineering Principle 2 (swap approaches through settings). FR-013 forbids both
formats under the selected root during a run, and moving the Markdown file is the smallest
change that satisfies it while keeping FR-012's YAML path.

**Alternatives rejected**:
- *Keep both files in `data/briefings/` and choose by extension*: FR-008 explicitly requires an
  error in that situation.
- *Subfolders `data/briefings/markdown/`*: harmless, but a root nested inside another root
  invites a later `rglob` mistake. Sibling roots are clearer.

## R5. Validator design: compare against the data, collect every violation

**Decision**: `validate(briefing, dataset_root) -> ValidationReport` never raises for content
problems. It reads each `source` CSV once with the briefing's own `csv` settings (default `,`,
`"`, `utf-8`), as strings, with no NA conversion (like `CsvReader`). Then it runs every check
and appends a typed `Violation(kind, location, message, expected, actual)`. `location` is a
JSON-path-like string built from list indexes and names, for example
`datasets[0](tb_geral).fields[2](nome_unidade).value_synonyms["MCT"]`. The violation kinds map
one-to-one to FR-005 (table in [contracts/validator.md](./contracts/validator.md)), plus
`unreadable_source` (a file that exists but cannot be parsed with the declared settings) and
`entity_not_stored`. The second one applies FR-005's "refers to something that exists" rule to
`coverage.entities`, which are stored values in the manual briefing.

Rules the spec leaves open:
- **References resolve against the data, not against the briefing's `fields` list.** A
  `same_as` dataset omits `fields`, yet its relationship columns (`fk_acao`) must still be
  checked. The CSV header is the ground truth.
- **`question_terms.field` and `coverage.period.field`** are bare field names. They resolve to
  every dataset that declares that field. A dataset with `same_as` declares the fields of its
  target. The reference must resolve at least once, and every resolution must pass the check
  (numeric, or matching range). A name declared nowhere gives `unknown_field`.
- **Numeric** means every non-missing value parses with `data_access.numeric` (the parser the
  query engine uses), so "numeric" means the same thing to the validator and to the agent's
  tools.
- **Synonym conflicts** compare synonyms after `text_matching.normalize`, so "Orçamento" and
  "orcamento" collide. The mapping sources are field `ai_context.synonyms`, `value_synonyms`
  terms (mapped to their field) and `question_terms.terms`. Field identity is the field name,
  because the agent addresses columns by name, and fields of a `same_as` pair are one field.
- **`value_synonyms` keys** must equal a stored value exactly (spec edge case: no case or
  accent folding).
- **Optional profiled fields** (`row_count`, `distinct_count`, `primary_key`) are checked only
  when present. The manual briefing states some counts and omits others, and that is valid.
- **Period**: `min`/`max` are compared after parsing with the field's datatype. A year-like
  Integer is compared as an integer, and Date/Timestamp text as ISO dates. That covers the
  "dates stored as text" edge case.

**Rationale**: FR-005 and SC-003 (all errors in one report). Reusing `numeric` and `normalize`
keeps one definition of "numeric" and "same word" across the codebase (Principle VI).

**Alternatives rejected**:
- *Checking datatypes against the data*: not in FR-005. The manual briefing types money as
  `Decimal` while the values are whole numbers, and a datatype check would add a judgment call
  ("is a whole-number column Decimal?"). The profiler fills datatypes for generated briefings.
- *Validating references against the briefing's own `fields`*: this fails on `same_as`
  datasets, as explained above.
- *pydantic validators that read the CSV*: they would mix I/O into schema parsing and stop at
  the first error.

## R6. Profiler rules (deterministic, fingerprinted)

**Decision**: `profile_dataset(root, settings) -> DatasetProfile`, with no model call (FR-018).

| Concern | Rule |
|---|---|
| File discovery | Every `*.csv` under the root, sorted by POSIX relative path. Files matching `metadata_globs` (default `["metadados/*", "metadata/*"]`, a `ProfilerSettings` field, not code) are read as **metadata hints** (FR-019), not as datasets. |
| Encoding | Strict `utf-8` decode (BOM stripped). On `UnicodeDecodeError`, fall back to `latin-1`, which always decodes. Recorded in `csv.encoding`. |
| Dialect | `csv.Sniffer().sniff(first 64 KiB, delimiters=",;\t|")` for delimiter and quote character. If sniffing fails: `,` and `"`. `has_header` is recorded. A headerless file (the AEB `metadados.csv`) gets positional names only when read as a hint. |
| Dataset name | File stem. If two stems collide, the relative path with `/` replaced by `__`. |
| Types (Ossie) | Integer: all non-missing values match `-?[1-9]\d*\|0`, so leading zeros make the column String (edge case). Decimal: every value parses with `data_access.numeric` and at least one is non-integer. Boolean: values ⊆ {true, false} after casefold. Date: all ISO `YYYY-MM-DD` or `DD/MM/YYYY`. Timestamp: ISO datetime. Otherwise String. Float is never inferred, since values are exact decimal text. |
| Per column | null count (empty/whitespace), distinct count, min/max for numeric/date, the full sorted value list when `distinct_count <= value_list_threshold` (30, reused from `TextMatchingConfig`), otherwise the 10 most frequent values (count desc, value asc). An all-missing or constant column gets no range and is never a key candidate. |
| Primary key candidates | Single columns that are non-missing and unique. Composite keys are out of scope (no evidence of need). |
| Temporal candidates | Date/Timestamp columns, and Integer columns whose values all lie in 1800–2200 ("year-like"). The model picks `period.field` from this list only. Code computes min/max and granularity (`year` for year-like Integer, `day` for Date, `timestamp` for Timestamp). |
| Foreign keys | See R7. |
| `same_as` | See R7. |
| Anomalies | Per numeric column: zero count and negative count. Per ordered pair (a, b) of numeric columns in the same file: number of rows where `a < b`. A relation is reported when it fails in at most 5% of comparable rows, with the exact failing count (edge case: "holds in most but not all rows"). Pairs that fail more often are not reported (noise). |
| Samples | The first 5 data rows of each file, in file order (deterministic, no RNG). |
| Fingerprint | SHA-256 of the profile serialized as canonical JSON (`sort_keys=True`, `ensure_ascii=False`, separators without spaces), excluding nothing time-dependent, because the profile contains no timestamps. SC-007. |

Prototype on AEB (planning evidence): every file sniffed as `,`/`"`/utf-8, except
`metadados.csv` (`;`, no header). Ordering relations: `empenhado ≥ liquidado`,
`liquidado ≥ pago` and `dotacao_atual ≥ pago` hold in all 438 rows. `dotacao_atual ≥
empenhado` fails in 8 rows (matching the manual briefing) and `dotacao_atual ≥ liquidado` in 5.
`pago = 0` in 36 rows and no negative values, both matching the manual briefing.

**Rationale**: Every row of the table is a mechanical rule (Principle VI). Thresholds are
settings, not literals buried in code (Principle V / Engineering Principle 7).

**Alternatives rejected**:
- *`chardet`/`charset-normalizer`*: a new dependency for a two-way decision (utf-8 or not) that
  the strict decode already settles.
- *Random row samples*: they break SC-007 unless seeded, and a seed is one more thing to record.

## R7. Foreign-key and `same_as` detection without false positives

**Finding**: The naive rule from FR-018 ("values are a subset of another file's unique key")
produced **31 candidate FKs** on AEB, where the real answer is 4. Small surrogate integer ids
(`1..N`) are subsets of every larger `1..M` key: `fk_unidade` (values {1, 2}) is a subset of
`id_programa`, `id_ano`, `id_acao` and `id_orcamento`.

**Decision**: A column `c` of file `F` is an FK candidate to key `k` of file `G` (`G ≠ F`) when:
1. `c` is not itself `F`'s only primary-key candidate (key-to-key subsets are `same_as`
   evidence, not FKs);
2. the non-missing values of `c` are a subset of `k`'s values (orphans counted, and allowed
   only if `orphans == 0` for a candidate; columns with orphans are reported as anomalies
   instead);
3. among the keys that pass 1–2, keep the **one with the highest coverage**, where coverage is
   `distinct(c) / rows(G)`. Ties are broken by the number of shared name tokens between `c` and
   `k` (split on `_`, compared after `normalize`), then by path order.

On AEB this keeps exactly `fk_acao→tb_acoes.id_acao`, `fk_programa→tb_programas.id_programa`,
`fk_unidade→tb_unidades_orcamentarias.id_unidade` and `fk_ano→tb_anos.id_ano`, each with
coverage 1.0. It also keeps the name-based links of `tb_geral` (`nome_unidade` →
`tb_unidades_orcamentarias.nome_unidade` and so on). Those are dropped by the `same_as` rule
below.

**`same_as` rule**: file `H` is `same_as` candidate of file `G` when `G` has FK candidates,
`rows(H) == rows(G)`, some column of `H` equals `G`'s primary key as a set (the alignment key),
and, after aligning rows on that key, every column of `H` equals, value for value, some column
of `G` joined with its FK parents. The prototype confirmed this for `tb_geral` against
`tb_orcamentos ⋈ dimensions` (exact equality on all 438 rows). In the briefing, `G` (the
normalized fact) gets `same_as: H`, pointing at the denormalized file that needs no join. This
is the direction of the manual briefing. Relationships whose `from` is `H` are not emitted,
because `same_as` already says how `H` relates to the rest.

**Rationale**: The coverage rule needs no name heuristics to pick the right parent on AEB. Name
tokens are only a tie-break, so they generalize to other datasets. The rule is unit-tested on
a fixture with surrogate ids (FR-032).

**Alternatives rejected**:
- *Name matching (`fk_x` ↔ `id_x`)*: a convention of this one dataset (Principle V). It is kept
  only as a tie-break.
- *Emitting every subset candidate and letting the model choose*: that hands a deterministic
  question to the model (Principle VI).

## R8. Renderers and what the prompt text contains

**Decision**: `BriefingRenderer` protocol, `render(briefing: Briefing) -> str`, with two
implementations behind it (Engineering Principle 3):
- `YamlRenderer`: `to_yaml(briefing, include_provenance=False)`, the canonical serializer of R3.
- `MarkdownRenderer`: fixed sections in the order of the current hand-written briefing:
  Resumo, Estrutura de arquivos, Dicionário de campos (one table per dataset with fields),
  Qual medida a pergunta pede (question_terms table plus ambiguities), Relacionamentos,
  Cobertura e limitações (answers / cannot_answer), Qualidade dos dados. A dataset with
  `same_as` is rendered as one line saying it holds the same information as its target, with
  its own description and instructions. Section titles are Portuguese constants in the
  renderer. They are presentation, not dataset knowledge.

Both renderers **omit `provenance`**. It carries timestamps and fingerprints that tell the
agent nothing, and including it would change the briefing fingerprint on every regeneration
even when the content is identical. The fingerprint is `prompt_loader.fingerprint(rendered)`,
as today (FR-010).

Golden files for both renderings of the AEB briefing live in `tests/fixtures/briefings/golden/`
(FR-032).

**Rationale**: FR-009. The test sets decide between the two renderings (format study §4: no
format wins everywhere).

**Alternatives rejected**:
- *Jinja templates for the Markdown renderer*: a new dependency for seven sections.
- *Rendering provenance*: see above.

## R9. Model step: pydantic-ai structured output, split calls, retries

**Decision**:
- **Output models** (`briefings/semantic.py`, pure pydantic): `DatasetLevelSemantics` (title,
  description, ai_context, coverage grain/entities/answers/cannot_answer, period field choice,
  question_terms, ambiguities, quality notes keyed by anomaly id, dataset roles, relationship
  notes) and `FileSemantics` (dataset description/ai_context, per-field description, unit,
  synonyms, instructions, value_synonyms). A test asserts that they contain no path classified
  `PROFILED` (R2) and that every `SEMANTIC` schema path is produced by one of them.
- **Calls** (FR-023): one dataset-level call, then one call per data file. A file with more
  fields than fit in `max_profile_chars_per_call` (default 12,000 characters, a
  `GeneratorSettings` field) is split into groups of whole fields, in column order. Each call
  receives only its slice of the profile (serialized as compact JSON), its file's samples, and
  the metadata hints that mention its columns. The dataset-level call receives the compact
  profile: files, row counts, columns with types and value lists, FK/`same_as` candidates,
  temporal candidates and anomalies with ids. On AEB the full profile is about 6.3k characters,
  so the plan is 1 + 6 calls and no field-group split. The split path is covered by a fixture
  test with a small budget.
- **Retries** (FR-024): `Agent(output_type=…, output_retries=settings.max_output_retries)`,
  default 3. pydantic-ai feeds the validation error back on each retry. Retries per call are
  counted from `RetryPromptPart`s in `result.all_messages()`. Requests and tokens come from
  `result.usage()`. If retries run out, the run fails (log entry with
  `validation_result="model_output_invalid"`) and nothing usable is written.
- **Model target**: `GeneratorSettings` (env prefix `BRIEFING_GEN_`): `model_name`, `base_url`,
  `api_key` (env only, never logged), `prompt_version`, `seed`, `temperature`,
  `max_output_retries`, `max_profile_chars_per_call`. The model is built exactly as in
  `qa_agent.agent_factory.build_agent` (OpenAI-compatible provider when `base_url` is set). That
  supports the local `Qwen/Qwen3-8B-AWQ` vLLM server (FR-022).
- **Prompt** (FR-021): `briefing_generator/prompts/generate_v1.md`, in Portuguese, versioned by
  file name like `qa_agent/prompts/system_v*.md`. It holds one dataset-level and one per-file
  section, separated by fixed markers, and asks for the citizen's vocabulary (acronyms,
  everyday terms, official terminology). It requires every claim to be supported by the
  profile, the samples or the hints. It says that hints are source text, not truth, and asks
  for an `ambiguities` entry instead of a guess.

**vLLM specifics** (from the 010 model comparison): pydantic-ai sends `tool_choice="required"`,
so vLLM uses guided JSON for the output tool. The server must run with
`--structured-outputs-config '{"backend": "xgrammar", "disable_any_whitespace": true}'`.
Without it, small models run away on whitespace. Thinking is off
(`~/llm/run_qwen3_8b_nothink.sh`), which was better and twice as fast in 010.

**Rationale**: Structured output means the model never writes YAML (FR-020, Evidence bullet 4).
Splitting by file keeps each call well inside the 40,960-token context of the local server.

**Alternatives rejected**:
- *One call for the whole dataset*: it fits AEB, but not a dataset with dozens of wide files,
  and FR-023's split would then be an untested path.
- *A hand-rolled retry loop*: pydantic-ai already does this and records it in the message
  history.

## R10. Run-to-run variation: seeds, not luck

**Finding** (010 memory and results): vLLM 0.29 defaults to `seed=0`, so repeated runs with
identical settings return identical outputs. Three generation runs with the same settings would
report zero variation, and that zero would be an artifact of the server, not a property of the
generator.

**Decision**: `GeneratorSettings.seed` (default `None`, meaning the server's default) and
`temperature` (default `None`) are passed through `ModelSettings`. The FR-030 protocol runs
generation with seeds 1, 2 and 3 at the server's default temperature. The seed is recorded in
the generation log and in `provenance` (`generator_seed`). The run used for the accuracy
comparison (SC-005) is the seed-1 output, chosen **before** its test-set score is known, so
there is no picking the best run.

**Rationale**: Principle I. The variation reported in results.md must be reproducible and must
mean something.

**Alternatives rejected**:
- *Raising the temperature*: it changes the generator's quality, not only its variance.
- *Picking the best of three by accuracy*: optimistic bias.

## R11. Merge, drop rules, and quality statements

**Decision**: `merge(profile, semantics) -> MergeResult(briefing, dropped)` is a pure function:
1. Build the profiled skeleton from the profile: datasets, `csv`, `row_count`, `primary_key`
   (only when there is exactly one candidate), fields with `datatype` and `distinct_count`,
   `same_as`, relationships with generated names `<from>__<to>`, and `period` min/max.
2. Overlay semantic items. Each item that references something absent is dropped and recorded
   as `DroppedItem(kind, location, reason)`: a field description for an unknown column, a
   `value_synonyms` key that is not a stored value, a `question_terms.field` that is unknown or
   not numeric, a `period.field` not among the temporal candidates, an entity that is not a
   stored value, or a quality note citing an unknown anomaly id. A synonym that collides with
   one already mapped to another field is also dropped. The first mapping in canonical order
   wins, and the collision is listed.
3. **Quality statements**: the model never writes the numbers. Each anomaly has a Portuguese
   fact sentence rendered by code (e.g. `pago = 0 em 36 registros.`), and the model may attach
   an interpretation (`note`) to an anomaly id. The stored statement is
   `"<fact> <note>"`. That keeps the counts in quality statements code-made (SC-008) while the
   wording stays the model's (FR-020).
4. Run `validate`. A non-empty report after the drops means a failed draft (FR-026).

SC-008 is tested by giving a scripted model output that *tries* to supply profiled values (for
example, a description field stuffed with a count is allowed, but no profiled field exists in
the output model) and asserting that every `PROFILED` path of the merged briefing equals the
profile's value.

## R12. Manual conversion: `MCT`/`MCTI` and the fact checklist

**Decision**: Start from `evidence/orcamentos-aeb-csv.draft.yaml`, drop the provenance
comments, set `granularity: year`, and restore the Markdown facts the draft lost. Those are:
AEB has 11 programs and MCTIC 7; the money values are whole reais, not thousands; the
`metadados.csv` wording note; "rankings" and "number of distinct actions/programs" in
`answers`; "all FKs valid"; and "no nulls". Every fact in the Markdown briefing is listed in
`specs/011-structured-briefings/conversion-facts.md` with the YAML location that holds it.
That checklist is how SC-001's "every fact" is reviewed.

`MCT` and `MCTI` are former names of the same ministry: Ministério da Ciência e Tecnologia (MCT)
→ Ministério da Ciência, Tecnologia e Inovação (MCTI) → Ministério da Ciência, Tecnologia,
Inovações e Comunicações (MCTIC). MCTIC was created by MP 726 of 12 May 2016, converted into
Lei 13.341/2016. Sources: Arquivo Nacional, *Código de Classificação e Tabela de Temporalidade
do MCTI* (name history), and the MCTI management report 2020. The dataset labels all 20 years
with the MCTIC name, so `MCT` and `MCTI` are kept as value synonyms of the stored MCTIC value.
One ambiguity is added: "MCTI" is also the name in use after 2019, which the data does not
cover. The sources are cited in `conversion-facts.md`. "Ministério da Ciência" stays as a value
synonym.

The statement "empenhado ≥ liquidado ≥ pago" is now stated for **all 438 records**, as verified
by the prototype. The Markdown briefing said "in the observed sample", so the YAML statement is
more precise, not a new claim.

## R13. Recording the briefing configuration in runs and logs

**Decision**: Two small models. `BriefingConfig(source, renderer, root)` describes the
configuration, and `BriefingRecord` adds `fingerprint` to it. `renderer` is `None` for Markdown.
`root` is the path as configured, made relative to the repository when possible.
- `AgentRunLogEntry.briefing: BriefingRecord | None` is set on every answer once selection
  succeeds (the run log has no fingerprint today, so FR-010 requires adding it).
- `TestRun.briefing: BriefingConfig | None` is added next to the
  existing `briefing_fingerprints`. `ConversationRun` gains both `briefing_fingerprints` and
  `briefing` (it records neither today). Both are optional, so old run files still load.
- `RunComparison` gains `briefing_a`, `briefing_b` and `briefing_config_differ`. The `compare`
  CLI prints them next to the fingerprint lines. Conversation-run comparison for results.md is
  done by a feature-local `analyze_runs.py`, as in 009, which also prints the configuration.
- Briefing size for results.md (FR-015): characters with `len()`, and tokens from the
  evaluation model's own tokenizer through vLLM's `POST /tokenize` endpoint on the same server,
  computed by `specs/011-structured-briefings/analyze_runs.py`. That needs no new dependency,
  and the tokenizer is exactly the evaluated one (spec Assumptions).

## R14. Generation log and write policy

**Decision**:
- Log path `data/logs/briefing_generations.jsonl`, one `GenerationLogEntry` per run, appended
  in a `finally` block so failures are logged too (FR-029). Fields are listed in
  [data-model.md](./data-model.md#generationlogentry). The API key is never present. Error
  messages go through `qa_agent.failures`' credential scrubbing rule (the same `secrets=[…]`
  redaction).
- Write policy (FR-026–FR-028): when validation passes and the target `<key>.yaml` does not
  exist, it is written. When the target exists with `reviewed_by` set and `--force` is not
  given, the run aborts before any model call (no wasted calls; the log entry says
  `skipped_reviewed`). When the target exists unreviewed, or `--force` is given, the file is
  replaced and a unified diff (`difflib.unified_diff`) of old and new canonical YAML is printed.
  On violations, `<key>.failed.yaml` is written (overwritten freely) and the target is
  untouched.
- `output_fingerprint` is the SHA-256 of the written file's text. `provenance` gets
  `generated_by=<model_name>`, `generator_version` (the package version constant
  `briefing_generator.GENERATOR_VERSION`), `prompt_version`, `profile_fingerprint`,
  `profiled_at` (UTC) and `generator_seed`, with `reviewed_by: null`.

**Rationale**: Principles I and X. The log entry plus provenance tie every generated briefing to
its exact inputs (SC-006).
