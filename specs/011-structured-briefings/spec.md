# Feature Specification: Structured YAML Briefings and LLM-Assisted Briefing Generation

**Feature Branch**: `011-structured-briefings`

**Created**: 2026-10-23

**Status**: Draft

**Input**: User description: "Structured YAML briefings and LLM-assisted briefing generation. Replace the free-text Markdown briefings in data/briefings/ with structured YAML briefings that follow a typed schema, validated against the dataset they describe. Then add a pipeline that generates these briefings automatically for new datasets: deterministic profiling by code, with an LLM filling only the semantic parts. The new format must keep at least the current accuracy before it becomes the default." (full description with FR-A1–A9, FR-B1–B7, testing notes and SC-1–SC-4 supplied with the command)

## Evidence _(Constitution Principle II)_

- **Manual briefings don't scale.** The only briefing, `data/briefings/orcamentos-aeb-csv.md`, is about 10.9k characters (~2.8k tokens) written by hand. It raised standalone test set accuracy from 68.7% to 92.0%. The target portal has 19,385 datasets, and 65.3% of its CSVs have no data dictionary. The market survey (`pesquisa-mercado-privado.md`, sections 3, 4, 7 and 8) found that platforms facing the same problem (OpenAI, LinkedIn, Pinterest) generate dataset descriptions automatically, and that semantic models are described in YAML (Snowflake Cortex Analyst, Apache Ossie (formerly OSI), dbt MetricFlow).
- **Free text can't be checked mechanically.** Nothing verifies that the column names, values, counts and ranges in the current briefing match the data. Principle VI requires that what can be checked mechanically is checked.
- **No serialization format wins everywhere.** The format study (`formato-briefing-estruturado.md`) found that structure matters more than syntax and that the effect depends on the model. The rendering the agent sees by default must therefore be chosen by the test sets, not assumed.
- **YAML written by an LLM is fragile.** While the current briefing was converted to YAML by hand, an unquoted `:` inside a description (`(ex.: por quantos ...)`) broke parsing. Small models make this kind of mistake, so generated briefings must come from structured output and be serialized by code.

Both research documents live outside the repository today. They are copied into this feature's directory so the evidence can be found next to the decision (see Assumptions).

## Clarifications

### Session 2026-10-23

- Q: How many runs per configuration, and what margin counts as "within noise" when choosing the default briefing configuration? → A: One run per configuration per test set. The fixed margin is 2 questions (4 pp) on the standalone set and 1 scored turn on the conversation set. The results document says that this margin is assumed, not measured.
- Q: What accuracy gap between the generated and the manual briefing is acceptable (SC-005)? → A: Up to 10 percentage points below the manual briefing (about 82% or more against 92.0%).

## User Scenarios & Testing _(mandatory)_

There are three kinds of users. The **question-answering agent** reads the briefing as part of its prompt. The **maintainer/researcher** writes, reviews and evaluates briefings and runs the test sets. The **citizen** asking questions benefits indirectly, through correct answers on more datasets.

### User Story 1 - Briefings are structured and checked against the data (Priority: P1)

The maintainer writes a dataset's briefing as a structured file that follows a typed schema: coverage, files, fields, relationships, question vocabulary, ambiguities, data quality notes and provenance. A validator checks the file against the dataset it describes and reports every mismatch at once: a missing file, an unknown column, a value synonym for a value that is never stored, a wrong row count, a period that doesn't match the data.

**Why this priority**: It is the foundation for everything else. A checked, structured briefing is what the generator (US3) produces and what the evaluation (US2) compares. On its own it already removes a class of silent errors from the existing manual briefing.

**Independent Test**: Convert the existing `orcamentos-aeb-csv` briefing to the structured format and run the validator: zero violations. Run the validator on small fixture datasets with one deliberate error each and check that each error is reported with its location.

**Acceptance Scenarios**:

1. **Given** the structured `orcamentos-aeb-csv` briefing and its dataset, **When** the validator runs, **Then** it reports zero violations.
2. **Given** a briefing that names a source file not present in the dataset, **When** the validator runs, **Then** it reports that file as missing.
3. **Given** a briefing whose field, primary key, `same_as` target, relationship column or question term points to a column or file that doesn't exist, **When** the validator runs, **Then** each such reference is reported separately with its location in the briefing.
4. **Given** a value synonym whose key is not a stored value of its field, **When** the validator runs, **Then** it is reported.
5. **Given** a question term that points to a non-numeric field, **When** the validator runs, **Then** it is reported.
6. **Given** a row count, distinct count or period that differs from the data, **When** the validator runs, **Then** it reports the stated value and the actual value.
7. **Given** the same synonym mapped to two different fields, **When** the validator runs, **Then** it is reported as a conflict naming both fields.
8. **Given** a briefing with several errors, **When** the validator runs, **Then** it reports all of them in one typed report instead of stopping at the first.
9. **Given** a briefing file that does not match the schema (e.g. a missing required key or a wrong type), **When** it is loaded, **Then** the error names the file and the path inside it.

---

### User Story 2 - The agent can use structured briefings, and the default is chosen by measurement (Priority: P1)

The maintainer selects, through settings, which briefing source the agent uses (Markdown or structured) and, for structured briefings, how they are rendered into the prompt (as YAML or as Markdown-like sections and tables). Every agent answer and test set run records which source, renderer and exact rendered text (by fingerprint) were used. The maintainer runs the test sets in each configuration and switches the default only if a structured configuration does at least as well as the current Markdown briefing.

**Why this priority**: The structured format only replaces the current one if it doesn't lose accuracy. Without this, US1 is a format change with unknown effect on answers.

**Independent Test**: Run both test sets in the three configurations (Markdown briefing; structured briefing rendered as YAML; structured briefing rendered as Markdown) with the same model and system prompt version, and compare the recorded runs.

**Acceptance Scenarios**:

1. **Given** the source setting set to structured and the renderer set to YAML, **When** the agent answers a question, **Then** the briefing text in its prompt is the structured briefing rendered as YAML in canonical key order, and the run log records source, renderer and fingerprint.
2. **Given** the renderer set to Markdown, **When** the agent answers, **Then** the briefing text has sections and tables equivalent to the current hand-written briefing.
3. **Given** a briefing root that holds both a Markdown and a structured file for the same dataset key, **When** the selected source loads that key, **Then** it fails with an explicit conflict error and never picks one silently.
4. **Given** the Markdown source is selected, **When** the agent answers, **Then** it behaves exactly as today (same text, same fingerprint).
5. **Given** two test set runs with different briefing source or renderer, **When** they are compared, **Then** the comparison shows that the briefing configuration differs.
6. **Given** the three evaluation runs, **When** results are written, **Then** the results document reports accuracy per configuration, briefing size in characters and tokens, and which configuration becomes the default, or states that Markdown stays the default if none matches it.

---

### User Story 3 - Generate a briefing for a new dataset (Priority: P2)

The maintainer runs one command for a dataset under `data/datasets/` and gets a structured briefing for it. Code profiles the data (files, CSV dialect, row counts, keys, types, value lists, ranges, foreign keys, duplicate tables, anomalies). A language model, configured like the agent's model and able to run on the local 8B setup, fills in only the semantic parts: titles, descriptions, citizen vocabulary, value synonyms, coverage, question terms, ambiguities and wording of quality notes. Code merges both parts, validates the result, drops semantic items that point to things that don't exist, writes the file and logs the run.

**Why this priority**: This is what makes briefings scale to thousands of datasets. It depends on US1 (schema and validator) and is only worth using once US2 has shown structured briefings hold accuracy.

**Independent Test**: With a scripted (non-network) model, run generation on a fixture dataset and check the written file, the dropped references, the retry on invalid output, and the log entry. With the local 8B model, run it on `orcamentos-aeb-csv` and check that the output passes the validator with no manual edits.

**Acceptance Scenarios**:

1. **Given** a dataset directory with CSV files, **When** generation runs, **Then** every profiled field of the briefing (file paths, CSV dialect, row counts, primary keys, types, distinct counts, period) is computed by code and the model never supplies them.
2. **Given** the model proposes a field description, value synonym or question term for a field or value that doesn't exist, **When** the parts are merged, **Then** that item is dropped and listed in the report, and the rest of the briefing is kept.
3. **Given** the model returns output that fails structured validation, **When** generation runs, **Then** the call is retried with the validation error fed back, up to a configured limit, and each retry is counted in the log.
4. **Given** a merged briefing that still has validator violations, **When** generation finishes, **Then** it is not written as a usable briefing and the violations are reported.
5. **Given** an existing generated briefing whose reviewer field is set, **When** generation runs without the force option, **Then** the file is not overwritten.
6. **Given** an existing generated briefing with no reviewer, **When** generation runs again, **Then** the file is replaced and a diff against the previous version is shown.
7. **Given** a dataset that ships metadata files (e.g. `metadados/metadados.csv`), **When** the model is called, **Then** that content is passed as source text labelled as hints, not as truth.
8. **Given** a dataset whose profile exceeds what a small model's context can take in one call, **When** generation runs, **Then** it is split into several calls (dataset level, then per file or per group of fields), each with only the part of the profile it needs.
9. **Given** any generation run, **When** it ends (success or failure), **Then** one entry is appended to the generation log with dataset key, profile fingerprint, model, prompt version, number of model calls, token usage, duration, retries, validation result and output fingerprint.
10. **Given** the evidence does not support a single interpretation of a field or term, **When** the model fills the semantic parts, **Then** it records an ambiguity instead of guessing.

---

### User Story 4 - Measure how good generated briefings are (Priority: P3)

The maintainer generates a briefing for `orcamentos-aeb-csv` several times, runs the test sets with the generated briefing, and compares it with the manual one: accuracy, and a field-by-field review of what the generator found or missed and any unsupported or wrong statements.

**Why this priority**: It tells whether generated briefings can replace manual ones and where they fall short. It needs US1–US3 in place.

**Independent Test**: Run generation at least 3 times, run both test sets with one generated briefing under the same model, system prompt and renderer as the manual one, and write the comparison to `results.md`.

**Acceptance Scenarios**:

1. **Given** at least 3 generation runs, **When** results are written, **Then** they show how much the output varies between runs (e.g. which synonyms, value synonyms and question terms appear in every run versus only some).
2. **Given** a generated and the manual briefing, **When** the review is written, **Then** it lists synonyms and question terms recovered, value synonyms found (e.g. "AEB"), coverage limits found, and every unsupported or wrong statement, following the VALID-style review from the market survey.
3. **Given** test set runs with each briefing, **When** results are written, **Then** the accuracy gap is reported and explained.

---

### Edge Cases

- A dataset with a single CSV file: no relationships or `same_as` candidates; the briefing is still valid.
- A CSV with a non-UTF-8 encoding (e.g. Latin-1) or a `;` delimiter: the profiler detects it and records it in the briefing's CSV settings; the validator reads the file with those settings.
- A file that holds the same rows as a join of other files: it is a `same_as` candidate; a briefing that marks it `same_as` may omit its fields, and the validator still checks that the target exists.
- A column with no non-missing values, or all values identical: profiled with its null and distinct counts; no range is reported; it is never a primary key candidate.
- A numeric-looking column with leading zeros (e.g. codes): typed so stored values keep their exact text where that matters for value synonyms.
- Date columns stored as text: the period is checked against the parsed values.
- A pairwise ordering that holds in most but not all rows (e.g. liquidado ≥ pago except in 3 rows): reported with the number of failing rows, not as a rule.
- A value synonym whose key differs from the stored value only in case or accents: reported as a violation; keys must match a stored value exactly.
- The model returns an empty or near-empty semantic part: the briefing is still assembled from the profile and validated; the empty semantic sections are visible in the report.
- The model endpoint is unreachable or the retry limit is reached: generation fails, nothing usable is written, the log entry records the failure.
- A generated briefing is regenerated after the dataset changed: the profile fingerprint differs and the diff shows the changed facts.
- Both `.md` and `.yaml` exist for the same key in the selected root: explicit error (US2, scenario 3).
- A briefing with a schema version the loader does not know: rejected with an error naming the version.

## Requirements _(mandatory)_

### Functional Requirements

**Schema (US1)**

- **FR-001**: The briefing schema MUST be defined as typed models in a module that does not depend on the agent framework (Engineering Principle 1). A structured briefing is stored as `data/briefings/<dataset_key>.yaml`.
- **FR-002**: Key names MUST follow Apache Ossie where Ossie has the concept (`version`, `name`, `description`, `ai_context`, `datasets`, `fields`, `primary_key`, `relationships`, `from`, `to`, `from_columns`, `to_columns`). Ossie's mandatory SQL expression is not adopted, because the agent uses typed tools, not SQL.
- **FR-003**: The schema MUST contain:
  - top level: `version` (schema version), `name` (= dataset key), `title`, `description`, `ai_context` (instructions, synonyms, examples);
  - `coverage`: `grain` (what one row represents), `period` (field, min, max, granularity), `entities`, `answers` (kinds of questions the dataset answers), `cannot_answer` (kinds of questions it does not answer);
  - `datasets[]`: `name`, `source` (path relative to the dataset root), `role` (primary | secondary), `csv` (delimiter, quote, encoding), `row_count`, `primary_key`, `description`, `ai_context`, `same_as` (another dataset holding the same information; when set, `fields` may be omitted), `fields[]`;
  - `fields[]`: `name`, `datatype` (Ossie data types: String, Integer, Decimal, Float, Boolean, Date, Timestamp), `description`, `unit`, `distinct_count`, `ai_context` (synonyms, instructions), `value_synonyms` (map from a stored value to the citizen terms that mean it, e.g. "Agência Espacial Brasileira": [AEB]);
  - `relationships[]`: `name`, `from`, `to`, `from_columns`, `to_columns`, `ai_context`;
  - `question_terms[]`: `terms` and `field`, mapping question wording to the measure it asks for (e.g. "gasto", "pago" → `pago`);
  - `ambiguities[]`: `terms` and `note`, for wording that does not pick a single field or interpretation;
  - `quality[]`: short statements about data quality that matter for queries;
  - `provenance`: `generated_by` (manual or model name), `generator_version`, `prompt_version`, `profile_fingerprint`, `profiled_at`, `reviewed_by` (empty until a person reviews it).
- **FR-004**: Each schema field MUST be classified as **profiled** (computed from the data) or **semantic** (written by a person or inferred by a model). The classification MUST live in the schema definition, not in the briefing file, and MUST drive both validation (FR-005) and generation (FR-020–FR-023).

**Validation (US1)**

- **FR-005**: A deterministic validator MUST check a briefing against its dataset and report every violation, not only the first, in a typed report that gives each violation's kind, location in the briefing and expected/actual values where relevant. It MUST check that:
  - every `source` file exists;
  - every field, `primary_key` column, `same_as` target, relationship column and `question_terms.field` refers to something that exists;
  - every key in `value_synonyms` is a stored value of that field;
  - every `question_terms.field` is a numeric field;
  - `row_count`, `distinct_count` and `coverage.period` match the data;
  - no synonym is mapped to two different fields.
- **FR-006**: Loading a briefing file that does not match the schema MUST fail with an error naming the file and the path inside it.

**Loading and rendering (US2)**

- **FR-007**: A structured briefing source MUST implement the existing briefing source interface. It loads the file, validates it against the schema and returns the briefing. The existing Markdown source MUST stay available unchanged.
- **FR-008**: A typed setting MUST select the briefing source and the briefing root. If both a Markdown and a structured file exist for the same key under the selected root, loading that key MUST fail with an explicit error.
- **FR-009**: A renderer interface MUST turn a validated briefing into the text that replaces `{briefing}` in the system prompt, with two implementations:
  - **yaml**: canonical key order, no comments, Unicode kept as is, deterministic output;
  - **markdown**: sections and tables equivalent to the current hand-written briefing.
- **FR-010**: The renderer MUST be a typed setting. The briefing fingerprint MUST be computed over the rendered text. Run logs and test set runs MUST record the briefing source, the renderer and the fingerprint, and test set comparisons MUST show when any of them differs.
- **FR-011**: The YAML serialization library MUST be declared as an explicit project dependency (today it is only installed transitively).

**Manual conversion (US1/US2)**

- **FR-012**: `data/briefings/orcamentos-aeb-csv.md` MUST be converted by hand into `data/briefings/orcamentos-aeb-csv.yaml`, keeping every fact in the Markdown version, starting from the draft prepared during the format study. The value synonyms "MCTI" and "MCT" for the ministry MUST be confirmed against the data or a cited source before they are kept; otherwise they are removed or recorded as an ambiguity.
- **FR-013**: The converted file MUST pass the validator with zero violations. The Markdown file MUST be kept for the comparison. Because both files share the same key, they MUST NOT sit under the same selected root during a run (FR-008); the comparison selects each through settings.

**Evaluation of the format (US2)**

- **FR-014**: The standalone test set (`data/testsets/orcamentos-aeb-csv.json`) and the conversation test set (`data/testsets/conversations/orcamentos-aeb-csv-conversations.json`) MUST be run with the same model and system prompt version in three configurations: (1) the Markdown briefing; (2) the structured briefing with the yaml renderer; (3) the structured briefing with the markdown renderer.
- **FR-015**: The runs and their comparison MUST be recorded in this feature's `results.md`, with briefing size in characters and tokens per configuration. Each configuration is run once per test set. The noise margin is fixed at 2 questions (4 percentage points) on the standalone set and 1 scored turn on the conversation set. `results.md` MUST state that this margin is an assumption, not a measured run-to-run spread.
- **FR-016**: The default configuration MUST be the best structured configuration that does at least as well as configuration (1) within the margin of FR-015. If none does, the Markdown briefing stays the default and `results.md` says so.

**Generation command (US3)**

- **FR-017**: A command MUST produce `<dataset_key>.yaml` for a dataset under `data/datasets/`, writing to a separate root for generated briefings (e.g. `data/briefings_generated/`), so manual and generated briefings can be swapped through the briefing source setting (Engineering Principle 2) and compared side by side.

**Step 1 – Profiling (deterministic)**

- **FR-018**: The profiler MUST fill every profiled field and build the evidence the model reads, without any model call:
  - discover the CSV files and detect delimiter, quote character and encoding;
  - per file: row count, candidate primary keys (unique, non-missing columns) and a sample of rows;
  - per column: inferred type, null count, distinct count, min/max for numeric and date columns, the full value list when the distinct count is at most the existing value-list threshold, and the most frequent values otherwise;
  - foreign-key candidates (a column whose values are a subset of another file's unique key), with orphan counts;
  - files that hold the same rows as a join of other files (`same_as` candidates);
  - simple anomalies: zero and negative values in numeric columns, and pairwise ordering relations between numeric columns (e.g. liquidado ≥ pago in every row, or the number of rows where it fails).
- **FR-019**: Metadata files shipped with the dataset (e.g. `metadados/metadados.csv`) and portal metadata, when present, MUST be passed to the model labelled as source text (hints), not as truth. The profile MUST be serialized deterministically and fingerprinted (`profile_fingerprint`); the same data MUST give the same fingerprint.

**Step 2 – Semantic inference (model)**

- **FR-020**: A model with structured output MUST produce only the semantic fields: `title`, `description`, `ai_context` at every level, field `description`/`unit`/synonyms, `value_synonyms`, `coverage.grain`/`answers`/`cannot_answer`, dataset `role`, relationship notes, `question_terms`, `ambiguities` and the wording of `quality` statements. Its output model MUST contain no profiled fields: the model never writes counts, ranges, file names or types, and never writes YAML text.
- **FR-021**: The generation prompt MUST be a versioned file, written in Portuguese, that asks for the citizen's vocabulary (acronyms, everyday terms, official terminology), requires every claim to be supported by the profile, the samples or the metadata hints, and asks for an `ambiguities` entry when the evidence does not support one interpretation.
- **FR-022**: The generator's model name, base URL and API key MUST come from typed settings in the same way as the agent's model settings, with credentials read from the environment only (Principle VIII). The local Qwen3-8B setup MUST be supported.
- **FR-023**: Generation MAY run as several model calls (dataset level, then one call per file or per group of fields), each given only the part of the profile it needs, so small models fit their context window.
- **FR-024**: Structured-output validation failures MUST be retried with the error fed back, up to a configured maximum.

**Step 3 – Merge and validate**

- **FR-025**: Code MUST merge the profiled and semantic parts into one briefing, run the validator, and drop semantic items that reference fields, files or values that don't exist, listing every dropped item in the report.
- **FR-026**: A briefing with violations remaining after merging MUST NOT be written as usable. It is written next to the target as a separate failed-draft file that no briefing source loads, and the violations are reported; the usable target file is not created or changed.

**Step 4 – Write**

- **FR-027**: The briefing MUST be serialized by code in canonical key order, with `provenance` filled: model, generator version, prompt version, profile fingerprint, timestamp, and `reviewed_by` empty.
- **FR-028**: The command MUST NOT overwrite a briefing whose `reviewed_by` is set unless a force option is given. When it replaces an existing file, it MUST print a diff between the old and new content.

**Generation log**

- **FR-029**: Every generation run, successful or not, MUST be appended to a JSON-lines generation log (Principles I and X) with: dataset key, profile fingerprint, model, prompt version, generator version, number of model calls, token usage, duration, retries, dropped items, validation result and output fingerprint.

**Evaluation of generation (US4)**

- **FR-030**: A briefing MUST be generated for `orcamentos-aeb-csv` at least 3 times, and the variation between runs reported in `results.md`.
- **FR-031**: `results.md` MUST compare the generated and the manual briefing: test set accuracy with the same model, system prompt and renderer; and a field-level review of synonyms and question terms recovered, value synonyms found (e.g. "AEB"), coverage limits found, and any unsupported or wrong statements, following the VALID-style review described in the market survey.

**Testing**

- **FR-032**: The test suite MUST cover, without network access:
  - schema and validator: small fixture datasets with one test per violation kind in FR-005;
  - profiler: delimiter and encoding detection, key and foreign-key detection, value lists above and below the threshold, `same_as` detection and ordering relations;
  - model step: scripted test models covering the merge, the dropping of unsupported references and the retry path;
  - renderers: golden tests of the rendered output for the `orcamentos-aeb-csv` briefing;
  - loader: the Markdown/structured conflict for the same key, and schema errors reported with file and path.

### Key Entities

- **Structured briefing**: the typed description of one dataset (coverage, datasets, fields, relationships, question terms, ambiguities, quality notes, provenance). Stored as one YAML file per dataset key.
- **Field classification**: for each schema field, whether it is profiled or semantic. Part of the schema definition.
- **Validation report**: the list of violations for one briefing against one dataset, each with kind, location and expected/actual values.
- **Briefing source**: where briefings come from (Markdown files, structured files, a generated root), selected by settings.
- **Briefing renderer**: turns a structured briefing into prompt text (yaml or markdown); the rendered text's fingerprint identifies what the agent saw.
- **Dataset profile**: the deterministic evidence computed from the data (files, dialect, counts, types, value lists, keys, foreign-key and `same_as` candidates, anomalies, metadata hints), with a fingerprint.
- **Semantic part**: the model's structured output, holding only semantic fields.
- **Generation run**: one execution of the generator, recorded as a log entry linking the profile fingerprint, model, prompt version and output fingerprint.

## Success Criteria _(mandatory)_

### Measurable Outcomes

- **SC-001**: The structured `orcamentos-aeb-csv` briefing passes the validator with 0 violations, and every fact in the Markdown briefing can be found in it.
- **SC-002**: At least one structured configuration matches or beats the Markdown briefing on both test sets within the margin defined in FR-015; otherwise `results.md` documents that Markdown stays the default.
- **SC-003**: Each violation kind in FR-005 is detected on a fixture built to trigger it (100% of kinds covered), and a briefing with several errors gets all of them in one report.
- **SC-004**: The generator produces a briefing for `orcamentos-aeb-csv` with the local 8B model that passes the validator with 0 violations and no manual edits to the file.
- **SC-005**: The generated briefing's test set accuracy is at most 10 percentage points below the manual briefing's, measured on the standalone set with the same model, system prompt and renderer (with the manual briefing at 92.0%, that means at least about 82%), and the gap is explained in `results.md`.
- **SC-006**: Every agent answer and test set run can be traced to the exact briefing text (fingerprint, source and renderer) and, for generated briefings, to the generation run that produced it (through the log entry and the provenance block).
- **SC-007**: Profiling the same dataset twice gives the same profile fingerprint (100% of fixture datasets).
- **SC-008**: In generated briefings, 0 profiled values (counts, ranges, file names, types) come from the model, verified by tests on the merge step.

## Assumptions

- Several requirement lines in the input were cut off. They were completed as follows: field `datatype` covers Ossie's Date and Timestamp as well and fields have a `description`; the validator "reports every violation"; references are checked to "exist"; retries go "up to a configured maximum"; generated briefings are written to a separate root "and compared side by side"; the generation log line lists the dataset key and profile fingerprint first; SC-4 traceability covers "fingerprint, source and renderer, and, for generated briefings, the generation run".
- Where the input left a choice open (FR-B4: write with failure status or not at all), a failed briefing is written as a separate failed-draft file that no source loads, so it can be inspected but never used by mistake.
- "The test sets" in the evaluation means both the standalone set and the conversation set, as in SC-1 of the input.
- The research documents `pesquisa-mercado-privado.md` and `formato-briefing-estruturado.md`, and the starting YAML draft, currently live outside the repository. They are copied into `specs/011-structured-briefings/` (research and draft) so the evidence and the starting point are versioned with the feature.
- The existing value-list threshold (30) from feature 009 is reused by the profiler; no new threshold is introduced.
- The agent's system prompt version stays the same across all evaluation runs of this feature; only the briefing configuration changes.
- Only CSV datasets are in scope for profiling and generation. Portal metadata is used only when it is already available locally; fetching it from the portal is out of scope.
- Generating briefings for datasets other than `orcamentos-aeb-csv`, and a human review workflow beyond the `reviewed_by` field, are out of scope.
- Token counts for briefing size use the tokenizer of the model used in the evaluation.
