# Data Model: Structured YAML Briefings and LLM-Assisted Briefing Generation

**Feature**: `011-structured-briefings` | **Plan**: [plan.md](./plan.md) | **Research**: [research.md](./research.md)

All models are pydantic v2. `briefings.*` models import nothing from `pydantic_ai`, `qa_agent`
or `dataset_selector` (Engineering Principle 1). **P** = `PROFILED`, **S** = `SEMANTIC`
(research R2). "opt" = optional (`None` / omitted when absent).

---

## 1. Structured briefing (`briefings/schema.py`)

Stored as `<root>/<dataset_key>.yaml` and serialized in this declaration order (research R3).
`extra="forbid"` on every model, so an unknown key is a schema error with its path (FR-006).

### Briefing (top level)

| Field | Type | Origin | Rules |
|---|---|---|---|
| `version` | `Literal["1"]` | — | Unknown version → `UnknownSchemaVersionError(file, version, known=["1"])`, checked before full validation |
| `name` | `str` | P | Must equal the file stem (dataset key) |
| `title` | `str` | S | non-empty |
| `description` | `str` | S | non-empty |
| `ai_context` | `AIContext` opt | S | |
| `coverage` | `Coverage` | mixed | |
| `datasets` | `list[DatasetEntry]` | mixed | ≥ 1; unique `name`; unique `source` |
| `relationships` | `list[Relationship]` | mixed | default `[]`; unique `name` |
| `question_terms` | `list[QuestionTerm]` | S | default `[]` |
| `ambiguities` | `list[Ambiguity]` | S | default `[]` |
| `quality` | `list[str]` | S (wording) / P (fact prefix in generated briefings) | default `[]` |
| `provenance` | `Provenance` | — | required |

### AIContext

| Field | Type | Origin |
|---|---|---|
| `instructions` | `str` opt | S |
| `synonyms` | `list[str]` | S (default `[]`) |
| `examples` | `list[str]` | S (default `[]`) |

A plain string on load is accepted as `{instructions: <str>}` (Ossie allows both). The output is
always the object form.

### Coverage

| Field | Type | Origin | Rules |
|---|---|---|---|
| `grain` | `str` | S | |
| `period` | `Period` opt | mixed | |
| `entities` | `list[str]` | S | each must be a stored value of some field → `entity_not_stored` |
| `answers` | `list[str]` | S | |
| `cannot_answer` | `list[str]` | S | |

### Period

| Field | Type | Origin | Rules |
|---|---|---|---|
| `field` | `str` | S | resolves to ≥ 1 declared field (research R5) |
| `min` | `int \| str` | P | equals data min after parsing → `period_mismatch` |
| `max` | `int \| str` | P | equals data max after parsing → `period_mismatch` |
| `granularity` | `Literal["year","month","day","timestamp"]` | P | |

### DatasetEntry (Ossie `datasets[]`)

| Field | Type | Origin | Rules |
|---|---|---|---|
| `name` | `str` | P | identifier, unique |
| `source` | `str` | P | POSIX path relative to dataset root; must exist → `missing_source` |
| `role` | `Literal["primary","secondary"]` | S | at most one `primary` (schema rule) |
| `csv` | `CsvSettings` opt | P | defaults applied when absent |
| `row_count` | `int ≥ 0` opt | P | equals data → `row_count_mismatch` |
| `primary_key` | `list[str]` opt | P | each column exists → `unknown_column` |
| `description` | `str` opt | S | |
| `ai_context` | `AIContext` opt | S | |
| `same_as` | `str` opt | P | names another entry → `unknown_dataset`; may not point to itself or to an entry that itself has `same_as` (schema rule) |
| `fields` | `list[Field]` | mixed | default `[]`; may be empty only when `same_as` is set (schema rule); unique `name` |

### CsvSettings

| Field | Type | Default | Origin |
|---|---|---|---|
| `delimiter` | `str` (len 1) | `","` | P |
| `quote` | `str` (len 1) | `'"'` | P |
| `encoding` | `str` | `"utf-8"` | P |

### Field (Ossie `fields[]`)

| Field | Type | Origin | Rules |
|---|---|---|---|
| `name` | `str` | P | column exists in the source → `unknown_column` |
| `datatype` | `Literal["String","Integer","Decimal","Float","Boolean","Date","Timestamp"]` | P | not compared with data (research R5) |
| `description` | `str` opt | S | |
| `unit` | `str` opt | S | |
| `distinct_count` | `int ≥ 0` opt | P | equals data → `distinct_count_mismatch` |
| `ai_context` | `AIContext` opt | S | synonyms take part in the conflict check |
| `value_synonyms` | `dict[str, list[str]]` (strict `str` keys) | S | each key is a stored value, exactly → `value_not_stored` |

### Relationship (Ossie `relationships[]`)

| Field | Type (alias) | Origin | Rules |
|---|---|---|---|
| `name` | `str` | P | unique |
| `from_` (`from`) | `str` | P | dataset name → `unknown_dataset` |
| `to` | `str` | P | dataset name → `unknown_dataset` |
| `from_columns` | `list[str]` (≥ 1) | P | columns of `from` source → `unknown_column` |
| `to_columns` | `list[str]` (same length) | P | columns of `to` source → `unknown_column` |
| `ai_context` | `AIContext` opt | S | |

### QuestionTerm / Ambiguity

| Model | Field | Type | Origin | Rules |
|---|---|---|---|---|
| QuestionTerm | `terms` | `list[str]` (≥ 1) | S | conflict check |
| QuestionTerm | `field` | `str` | S | resolves (`unknown_field`), numeric in every resolution (`non_numeric_measure`) |
| Ambiguity | `terms` | `list[str]` (≥ 1) | S | |
| Ambiguity | `note` | `str` | S | |

### Provenance

| Field | Type | Notes |
|---|---|---|
| `generated_by` | `str` | `"manual"` or the model name |
| `generator_version` | `str` opt | set by the generator |
| `prompt_version` | `str` opt | e.g. `"generate_v1"` |
| `generator_seed` | `int` opt | research R10 (an addition to FR-003's list, needed for FR-030) |
| `profile_fingerprint` | `str` opt | SHA-256 hex |
| `profiled_at` | `datetime \| date` opt | UTC |
| `reviewed_by` | `str \| None` | `None` until a person reviews it; it gates overwrite (FR-028) |

### Field classification

`briefings.schema.field_origins(Briefing)` returns `{path: Origin}` for every leaf. The paths are
generic (`datasets[].fields[].distinct_count`). Mixed blocks are classified per leaf, as in the
tables above. Invariants tested:
- the semantic output models (§4) contain no `P` path;
- every `S` path is produced by exactly one semantic output model or is fixed by the merge
  (`role` comes from `DatasetLevelSemantics.roles`).

---

## 2. Validation (`briefings/validator.py`)

### ViolationKind

`missing_source`, `unreadable_source`, `unknown_dataset`, `unknown_column`, `unknown_field`,
`value_not_stored`, `non_numeric_measure`, `row_count_mismatch`, `distinct_count_mismatch`,
`period_mismatch`, `synonym_conflict`, `entity_not_stored`. The mapping to FR-005 is in
[contracts/validator.md](./contracts/validator.md).

### Violation

| Field | Type | Notes |
|---|---|---|
| `kind` | `ViolationKind` | |
| `location` | `str` | e.g. `datasets[0](tb_geral).fields[2](nome_unidade).value_synonyms["MCT"]` |
| `message` | `str` | one sentence |
| `expected` | `str \| int \| None` | what the data holds (e.g. `438`) |
| `actual` | `str \| int \| None` | what the briefing states |

### ValidationReport

| Field | Type |
|---|---|
| `dataset_key` | `str` |
| `violations` | `list[Violation]` (ordered by briefing traversal order: deterministic) |
| `ok` (property) | `len(violations) == 0` |

### Load errors (`briefings/loader.py`)

`BriefingSchemaError(file, errors: list[(path, message)])` for YAML syntax errors (path =
`line:col` from the YAML mark) and pydantic errors (path = `loc` joined as `a[0].b`).
`UnknownSchemaVersionError(file, version, known)`.

---

## 3. Dataset profile (`briefings/profile.py`)

| Model | Fields |
|---|---|
| `DatasetProfile` | `dataset_key`, `files: list[FileProfile]`, `fk_candidates: list[FkCandidate]`, `same_as_candidates: list[SameAsCandidate]`, `metadata_hints: list[MetadataHint]`, `fingerprint` (computed; excluded from its own hash) |
| `FileProfile` | `name`, `source`, `csv: CsvSettings`, `has_header`, `row_count`, `primary_key_candidates: list[str]`, `columns: list[ColumnProfile]`, `samples: list[dict[str,str]]` (first 5 rows), `ordering_relations: list[OrderingRelation]` |
| `ColumnProfile` | `name`, `datatype`, `null_count`, `distinct_count`, `min`/`max` (opt, numeric/date only), `values: list[str] \| None` (full list when `distinct ≤ threshold`), `top_values: list[str] \| None` (otherwise, 10), `zero_count`/`negative_count` (opt, numeric only), `temporal: bool` |
| `FkCandidate` | `from_file`, `from_column`, `to_file`, `to_column`, `coverage: float`, `orphans: int` (always 0 for kept candidates, see research R7) |
| `SameAsCandidate` | `file` (normalized, gets `same_as`), `target` (denormalized), `alignment_column` |
| `OrderingRelation` | `file`, `left`, `right` (meaning `left ≥ right`), `failing_rows: int`, `comparable_rows: int` |
| `Anomaly` (derived) | `id` (stable, e.g. `tb_geral.pago.zero`), `fact` (Portuguese sentence rendered by code), from zero/negative counts and ordering relations |
| `MetadataHint` | `source`, `text` (raw file content, capped at `max_hint_chars`), `label="hint"` |

`ProfilerSettings`: `value_list_threshold` (from `TextMatchingConfig`, default 30),
`top_values=10`, `sample_rows=5`, `ordering_max_fail_ratio=0.05`,
`metadata_globs=["metadados/*","metadata/*"]`, `max_hint_chars=8000`.

Fingerprint: SHA-256 of canonical JSON (research R6). Equal data and settings give an equal
fingerprint (SC-007). Settings are part of the hashed content.

---

## 4. Semantic part (`briefings/semantic.py`): the model's output

No field here is `P` (tested).

| Model | Fields |
|---|---|
| `DatasetLevelSemantics` | `title`, `description`, `ai_context`, `grain`, `entities: list[str]`, `answers`, `cannot_answer`, `period_field: str \| None`, `roles: dict[dataset_name, "primary"\|"secondary"]`, `relationship_notes: dict[relationship_name, str]`, `question_terms: list[QuestionTerm]`, `ambiguities: list[Ambiguity]`, `quality_notes: list[QualityNote]` |
| `QualityNote` | `anomaly_id`, `note` |
| `FileSemantics` | `dataset: str`, `description`, `ai_context`, `fields: list[FieldSemantics]` |
| `FieldSemantics` | `name`, `description`, `unit`, `synonyms`, `instructions`, `value_synonyms: dict[str, list[str]]` |

## 5. Merge (`briefings/merge.py`)

| Model | Fields |
|---|---|
| `DroppedItem` | `kind` (`unknown_column`, `value_not_stored`, `non_numeric_measure`, `unknown_field`, `not_temporal`, `entity_not_stored`, `unknown_anomaly`, `synonym_conflict`, `unknown_dataset`, `unknown_relationship`), `location`, `reason` |
| `MergeResult` | `briefing: Briefing`, `dropped: list[DroppedItem]`, `report: ValidationReport` |

State flow of one generation run:

```
profile ─► semantic calls ─► merge (drop) ─► validate ─┬─ ok ─────► write <key>.yaml (+ diff if replacing)
   │            │ retries exhausted                    └─ violations ► write <key>.failed.yaml
   │            └──────────────────────────────────────────────────────► failed (nothing written)
   └─ target reviewed & no --force ─► skipped_reviewed (no model call)
every path ─► append GenerationLogEntry
```

---

## 6. Briefing selection and rendering

| Model | Where | Fields |
|---|---|---|
| `BriefingSettings` (BaseSettings, `QA_BRIEFING_`) | `qa_agent/settings.py`, nested in `AgentSettings.briefing` | `source: "markdown"\|"structured"` (default `markdown` until FR-016 decides), `root: Path` (default `data/briefings_markdown`), `renderer: "yaml"\|"markdown"` (default `yaml`; ignored for Markdown source) |
| `BriefingConfig` | `qa_agent/models.py` | `source`, `renderer: str \| None` (`None` for markdown source), `root: str` |
| `BriefingRecord` | `qa_agent/models.py` | `BriefingConfig` fields + `fingerprint` |
| `BriefingRenderer` (Protocol) | `briefings/render.py` | `render(briefing) -> str`; `YamlRenderer`, `MarkdownRenderer` |
| `StructuredBriefingSource` | `dataset_selector/briefing.py` | `(root, renderer)`; `list_keys()`, `get(key) -> str` (load → schema-validate → render) |
| `BriefingConflictError` | `dataset_selector/exceptions.py` | `(key, root, paths)` |

## 7. Run records (extended, all new fields optional so old files load)

| Model | New field |
|---|---|
| `AgentRunLogEntry` | `briefing: BriefingRecord \| None` |
| `TestRun` | `briefing: BriefingConfig \| None` |
| `ConversationRun` | `briefing_fingerprints: list[str] \| None`, `briefing: BriefingConfig \| None` |
| `RunComparison` | `briefing_a`, `briefing_b: BriefingConfig \| None`, `briefing_config_differ: bool` (two `None`s don't differ) |

## 8. Generation (`briefing_generator/`)

### GeneratorSettings (BaseSettings, `BRIEFING_GEN_`)

`model_name`, `base_url` opt, `api_key` opt (env only, never logged), `prompt_version`
(default `generate_v1`), `seed` opt, `temperature` opt, `max_output_retries=3`,
`max_profile_chars_per_call=12000`, `output_root=data/briefings_generated`,
`datasets_root=data/datasets`, `log_path=data/logs/briefing_generations.jsonl`.

### GenerationLogEntry

| Field | Type |
|---|---|
| `dataset_key` | `str` |
| `profile_fingerprint` | `str \| None` (None if profiling itself failed) |
| `model_name`, `base_url` | `str`, `str \| None` |
| `prompt_version`, `generator_version` | `str` |
| `seed`, `temperature` | opt |
| `model_calls` | `int` (requests, from usage) |
| `calls` | `list[CallRecord]`: `scope` (`dataset` / `file:<name>` / `file:<name>#group<k>`), `requests`, `retries`, `input_tokens`, `output_tokens` |
| `input_tokens`, `output_tokens` | `int` totals |
| `retries` | `int` total |
| `duration_seconds` | `float` |
| `dropped` | `list[DroppedItem]` |
| `validation_result` | `"ok"`, `"violations"`, `"model_output_invalid"`, `"model_unreachable"`, `"skipped_reviewed"`, `"error"` |
| `violations` | `list[Violation]` |
| `written_path` | `str \| None` (target or failed draft) |
| `output_fingerprint` | `str \| None` |
| `error` | `FailureDetail \| None` (credential-scrubbed) |
| `started_at` | `datetime` (UTC) |
