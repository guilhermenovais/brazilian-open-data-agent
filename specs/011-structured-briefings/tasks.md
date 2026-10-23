---

description: "Task list for 011 Structured YAML Briefings and LLM-Assisted Briefing Generation"
---

# Tasks: Structured YAML Briefings and LLM-Assisted Briefing Generation

**Input**: Design documents from `/specs/011-structured-briefings/`

**Prerequisites**: plan.md, spec.md, research.md (R1–R14), data-model.md, contracts/ (validator, briefing-sources-and-rendering, generator-cli), quickstart.md

**Tests**: Included. FR-032 requires offline tests for every violation kind, the profiler, the
model step (scripted `FunctionModel`), golden renderings and the loader. Constitution Principles
IV and IX apply. Existing suites MUST pass **unedited**, except the two fixtures that hard-code
the briefings root (T003). All new tests are offline and run in the existing pytest + pyright CI.

**Live model**: every task marked "(live)" uses the local vLLM target `Qwen/Qwen3-8B-AWQ` at
`http://localhost:8000/v1` (`--api-key x` or `EMPTY`), served with thinking off
(`~/llm/run_qwen3_8b_nothink.sh`) and `--structured-outputs-config '{"backend": "xgrammar",
"disable_any_whitespace": true}'` (research R9). Confirm with `curl -s
http://localhost:8000/v1/models` first. The web UI, if used, must run with `--port 8001`.
The agent's prompt versions (`system_v2`/`system_v3` defaults) stay unchanged across all
evaluation runs.

**Organization**: Tasks are grouped by user story so each story can be implemented and tested
on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (US1, US2, US3, US4)

## Path Conventions

Single project: `src/` and `tests/` at the repository root (plan.md "Project Structure").
`briefings.*` MUST NOT import `pydantic_ai`, `qa_agent` or `dataset_selector` (R1).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Dependency, package skeletons, the Markdown briefing move, fixture datasets.

- [X] T001 Add `"pyyaml>=6"` to `[project].dependencies` in `pyproject.toml` (FR-011; 6.0.3 is already locked transitively) and add `briefing_generator = ["prompts/*.md"]` to `[tool.setuptools.package-data]`, next to the `qa_agent` entry. Run `uv lock && uv sync --extra dev` and confirm `uv.lock` lists `pyyaml` as a direct dependency.
- [X] T002 [P] Create package skeletons: `src/briefings/__init__.py` (module docstring: framework-free schema, loader, validator, renderers, profiler and merge; never imports `pydantic_ai`, `qa_agent` or `dataset_selector`), `src/briefing_generator/__init__.py` (docstring: pydantic-ai wiring for briefing generation; constant `GENERATOR_VERSION = "1"`), and the empty directory `src/briefing_generator/prompts/`.
- [X] T003 Move the Markdown briefing to its own root (research R4). First compute and write down its current fingerprint: `python -c "from pathlib import Path; from qa_agent.prompt_loader import fingerprint; print(fingerprint(Path('data/briefings/orcamentos-aeb-csv.md').read_text(encoding='utf-8')))"` (check how `answer_question` computes `briefing_fingerprint` and use the same input text; the value is pinned by T034). Then `git mv data/briefings/orcamentos-aeb-csv.md data/briefings_markdown/orcamentos-aeb-csv.md` (byte-identical), create `data/briefings_generated/.gitkeep`, set `DEFAULT_BRIEFINGS_ROOT` in `src/qa_agent/answerer.py` to `REPO_ROOT / "data" / "briefings_markdown"` (interim; T043 replaces it with `BriefingSettings.root`), and update the hard-coded `BRIEFINGS_ROOT` in `tests/contract/qa_agent/test_answer_turn.py:44` and `tests/contract/qa_agent/test_grounded_answers.py:30` (plus its docstring on line 4). `grep -rn "data/briefings\|\"briefings\"" src tests specs/011-structured-briefings` for any other reference. Run `uv run pytest` to confirm green.
- [X] T004 [P] Create fixture dataset `tests/fixtures/briefings/datasets/mini/` (UTF-8, `,`, `"`). Three data files plus one hint file, small enough that every count can be checked by hand: `dimensoes/unidades.csv` (`id_unidade,nome_unidade`; 2 rows: `1,Agência Alfa`, `2,Ministério Beta`); `normalizados/fatos.csv` (`id_fato,fk_unidade,ano,codigo,valor_empenhado,valor_pago`; 20 rows, `id_fato` 1–20, `fk_unidade` in {1,2}, `ano` 2010–2014, `codigo` text codes with leading zeros like `001`/`012` (3 distinct), `valor_empenhado` with at least one decimal value such as `1500.50`, `valor_pago` with exactly 2 rows equal to `0` and exactly 1 row where `valor_pago > valor_empenhado`, no negatives); `geral/geral.csv` (`id_fato,nome_unidade,ano,codigo,valor_empenhado,valor_pago`; the same 20 rows as `fatos.csv` joined with `unidades.csv`, i.e. the denormalized `same_as` target); `metadados/metadados.csv` (`;`-delimited, no header, 3 lines describing the columns). Add `tests/fixtures/briefings/datasets/mini/README.md` listing the hand-computed facts (row counts, distinct counts, min/max of `ano`, zero count, the one ordering failure) for test authors.
- [X] T005 [P] Create fixture datasets: `tests/fixtures/briefings/datasets/semicolon_latin1/dados.csv` (encoded **Latin-1**, `;` delimiter, header `programa;ano;valor`, 6 rows with accented values `Educação`, `Saúde`, `Ciência` and decimal values like `10,5`); `tests/fixtures/briefings/datasets/single_file/tabela.csv` (one file, `id,categoria,ano,valor`, 8 rows, one all-empty column `observacao` and one constant column `fonte`); `tests/fixtures/briefings/datasets/surrogate_ids/` with a fact file `fatos.csv` (`id,fk_a,fk_b,valor`; 10 rows, `fk_a` values {1,2}, `fk_b` values {1,2,3}) and dimension files `a.csv` (`id_a`; 1–2), `b.csv` (`id_b`; 1–3), `grande.csv` (`id_grande`; 1–50), `media.csv` (`id_media`; 1–10), so the naive subset rule finds many parents and the coverage rule (R7) must pick `a.id_a` for `fk_a` and `b.id_b` for `fk_b`. Add one column with an orphan value (e.g. `fk_c` with a value 99 not in any key) to exercise the orphan rule.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The typed schema, loader, canonical serializer and CSV reading helpers that the
validator (US1), sources/renderers (US2) and the generator (US3) all build on.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

### Tests for Foundational ⚠️

> Write these first and confirm they fail before implementing T011–T016.

- [X] T006 [P] Write `tests/unit/briefings/test_loader.py` (FR-006, contract validator.md Guarantee 8): a YAML syntax error raises `BriefingSchemaError` naming the file with a `line:col` path; a missing required key (`datasets[0].source`) and a wrong type (`datasets[0].fields[3].datatype: Text`) raise `BriefingSchemaError` with the pydantic path joined as `a[0].b`; several schema errors are all listed in one error; an unknown top-level key fails (`extra="forbid"`); `version: "2"` raises `UnknownSchemaVersionError` naming `"2"` and `known=["1"]`, checked before full validation; an unquoted `001` or `2026-09-18` as a `value_synonyms` key or in `coverage.entities` is a schema error (strict `str`), never coerced; `ai_context: "texto"` loads as `AIContext(instructions="texto")`; `name` different from the file stem fails; two datasets with `role: primary` fail; `same_as` pointing to itself or to an entry that itself has `same_as` fails; `fields: []` without `same_as` fails; duplicate dataset `name`/`source`, duplicate field `name`, duplicate relationship `name` fail; `to_columns` length ≠ `from_columns` length fails; `profiled_at` accepts both a `date` and a `datetime`.
- [X] T007 [P] Write `tests/unit/briefings/test_serialize.py` (research R3): `to_yaml` emits keys in declaration order (`version`, `name`, `title`, `description`, `ai_context`, `coverage`, `datasets`, `relationships`, `question_terms`, `ambiguities`, `quality`, `provenance`); `from_` is written as `from`; Unicode is kept as is (`Agência`, not `\xe7`); number-like strings (`"001"`, `"2012"` as a value_synonyms key) are quoted so `load → to_yaml → load` round-trips to an equal model; `None` fields are omitted; long strings are not wrapped; `include_provenance=False` drops the `provenance` key; two calls give byte-identical output.
- [X] T008 [P] Write `tests/unit/briefings/test_schema_classification.py` part 1 (FR-004, R2): every leaf of `Briefing` has exactly one origin in `field_origins(Briefing)`; spot checks: `datasets[].fields[].distinct_count` → `PROFILED`, `datasets[].row_count` → `PROFILED`, `datasets[].source` → `PROFILED`, `coverage.period.field` → `SEMANTIC`, `coverage.period.min` → `PROFILED`, `datasets[].role` → `SEMANTIC`, `datasets[].fields[].value_synonyms` → `SEMANTIC`, `question_terms[].field` → `SEMANTIC`. (Part 2, the semantic-model invariants, is T058 in US3.)
- [X] T009 [P] Write `tests/unit/briefings/test_tables.py`: `read_source` reads the `semicolon_latin1` fixture correctly with `CsvSettings(delimiter=";", encoding="latin-1")`, returns all cells as strings with no NA conversion (`""` stays `""`, `"NA"` stays `"NA"`); reading with the wrong encoding raises the typed read error (not `UnicodeDecodeError`); `is_missing` treats empty and whitespace-only cells as missing; `is_numeric_column` is true only when every non-missing value parses with `data_access.numeric.parse_locale_number`.
- [X] T010 [P] Write `tests/unit/briefings/test_no_framework_imports.py`: import every module of `src/briefings/` in a subprocess and assert `pydantic_ai`, `qa_agent` and `dataset_selector` are not in `sys.modules` afterwards (R1, Engineering Principle 1).

### Implementation for Foundational

- [X] T011 Implement origin markers and leaf models in `src/briefings/schema.py` (data-model §1, R2): singleton markers `PROFILED` and `SEMANTIC` of a small `Origin` class, attached via `Annotated[..., PROFILED]`; `model_config = ConfigDict(extra="forbid")` on every model. Models: `AIContext` (`instructions: str | None`, `synonyms: list[str] = []`, `examples: list[str] = []`, all S; a `model_validator(mode="before")` accepts a plain string as `{instructions: <str>}`); `CsvSettings` (`delimiter: str` len 1 default `","`, `quote: str` len 1 default `'"'`, `encoding: str` default `"utf-8"`, all P); `Period` (`field: str` S, `min: int | str` P, `max: int | str` P, `granularity: Literal["year","month","day","timestamp"]` P); `Coverage` (`grain: str` S, `period: Period | None`, `entities: list[StrictStr]` S, `answers: list[str]` S, `cannot_answer: list[str]` S); `Field` (`name: str` P, `datatype: Literal["String","Integer","Decimal","Float","Boolean","Date","Timestamp"]` P, `description: str | None` S, `unit: str | None` S, `distinct_count: int | None` with `ge=0` P, `ai_context: AIContext | None` S, `value_synonyms: dict[StrictStr, list[str]] = {}` S).
- [X] T012 Implement the remaining models in `src/briefings/schema.py`: `DatasetEntry` (`name` P identifier, `source` P POSIX relative path, `role: Literal["primary","secondary"]` S, `csv: CsvSettings | None` P, `row_count: int | None` `ge=0` P, `primary_key: list[str] | None` P, `description` S, `ai_context` S, `same_as: str | None` P, `fields: list[Field] = []`; rule: `fields` may be empty only when `same_as` is set; unique field `name`); `Relationship` (`name` P, `from_: str = Field(alias="from")` P, `to` P, `from_columns: list[str]` min 1 P, `to_columns: list[str]` same length P, `ai_context` S; `populate_by_name=True`); `QuestionTerm` (`terms: list[str]` min 1 S, `field: str` S); `Ambiguity` (`terms: list[str]` min 1, `note: str`, S); `Provenance` (`generated_by: str`, `generator_version: str | None`, `prompt_version: str | None`, `generator_seed: int | None`, `profile_fingerprint: str | None`, `profiled_at: datetime | date | None`, `reviewed_by: str | None = None`); `Briefing` (`version: Literal["1"]`, `name` P, `title` S non-empty, `description` S non-empty, `ai_context`, `coverage`, `datasets: list[DatasetEntry]` min 1 with unique `name` and unique `source`, at most one `role == "primary"`, `same_as` must name another entry that has no `same_as` itself; `relationships: list[Relationship] = []` unique `name`; `question_terms = []`; `ambiguities = []`; `quality: list[str] = []`; `provenance: Provenance` required). Declaration order is the canonical key order (R3).
- [X] T013 Implement `field_origins(model: type[BaseModel]) -> dict[str, Origin]` in `src/briefings/schema.py`: walk the models recursively through `model_fields` and their `Annotated` metadata, producing generic paths with `[]` for lists (`datasets[].fields[].distinct_count`) and the alias for `from_`. Leaves are scalars, `list[str]` and `dict[str, list[str]]`; nested models are traversed, not classified. Make T008 pass.
- [X] T014 Implement `src/briefings/loader.py`: `BriefingSchemaError(file: Path, errors: list[tuple[str, str]])` and `UnknownSchemaVersionError(file, version, known)` (messages name the file and every path); `load_briefing(path: Path) -> Briefing` reads with `yaml.safe_load` (syntax error → path `line:col` from the YAML mark), checks `version` against `["1"]` before full validation, then `Briefing.model_validate(data, context=...)` and maps `ValidationError.errors()` locs to `a[0].b` paths; also checks `name == path.stem` (reported as a schema error at path `name`). Make T006 pass.
- [X] T015 [P] Implement `src/briefings/serialize.py`: `to_yaml(briefing: Briefing, include_provenance: bool = True) -> str` = `model_dump(mode="json", by_alias=True, exclude_none=True)` (drop `provenance` when `include_provenance=False`) then `yaml.safe_dump(sort_keys=False, allow_unicode=True, default_flow_style=False, width=10_000)`. Make T007 pass.
- [X] T016 [P] Implement `src/briefings/tables.py`: `SourceReadError(source, reason)`; `read_source(dataset_root: Path, source: str, csv: CsvSettings | None) -> pandas.DataFrame` (all columns `dtype=str`, `keep_default_na=False`, `sep`/`quotechar`/`encoding` from `csv` or the defaults, UTF-8 BOM stripped, any parse/decode error → `SourceReadError`); helpers `is_missing(value: str) -> bool` (empty or whitespace only), `non_missing(series) -> list[str]`, `is_numeric_column(series) -> bool` (every non-missing value parses with `data_access.numeric.parse_locale_number`), `distinct_non_missing(series) -> set[str]`. Make T009 pass.
- [X] T017 [P] Write valid base briefings for the fixtures, used by every violation test: `tests/fixtures/briefings/briefings/mini.yaml` (all three datasets: `geral` primary with `fields`; `fatos` with `same_as: geral` and no `fields`; `unidades` with fields; one relationship `fatos__unidades` from `fk_unidade` to `id_unidade`; `row_count`, `distinct_count`, `primary_key` set; `coverage.period` on `ano` 2010–2014 `granularity: year`; a `value_synonyms` entry `"Agência Alfa": [AA]`; a `question_terms` entry `[pago, gasto] → valor_pago`; `coverage.entities: ["Agência Alfa"]`; `provenance.generated_by: manual`), `tests/fixtures/briefings/briefings/semicolon_latin1.yaml` (declares `csv: {delimiter: ";", encoding: latin-1}`), `tests/fixtures/briefings/briefings/single_file.yaml` (no relationships, no `same_as`). Each must load with `load_briefing` (file stem = `name`).

**Checkpoint**: Schema, loader, serializer and table helpers are tested and green.

---

## Phase 3: User Story 1 - Briefings are structured and checked against the data (Priority: P1) 🎯 MVP

**Goal**: A deterministic validator reports every violation of a briefing against its dataset in
one typed report, and the AEB Markdown briefing exists as a structured YAML file that validates
with 0 violations.

**Independent Test**: `uv run python -m briefings.cli validate data/briefings/orcamentos-aeb-csv.yaml`
prints `0 violations` and exits 0; `uv run pytest tests/contract/briefings` passes, with one test
per violation kind and a multi-error test.

### Tests for User Story 1 ⚠️

> Each violation test loads the matching valid base briefing (T017), changes **one** thing,
> validates, and asserts exactly one violation of that kind with its location and
> expected/actual values. Name tests after the kind.

- [X] T018 [P] [US1] Write the 12 violation-kind tests in `tests/contract/briefings/test_validator.py` (contract validator.md table, SC-003): `test_missing_source` (source renamed to an absent path; actual = source); `test_unreadable_source` (`mini` file declared with `encoding: ascii` or a wrong quote that makes parsing fail; actual = parser error text); `test_unknown_dataset` (`same_as`, relationship `from`, relationship `to` each naming an absent dataset → three separate violations in a parametrized test); `test_unknown_column` (a field name, a `primary_key` column, a relationship `from_columns` and `to_columns` entry not in the CSV header, parametrized; location names list index and item name, e.g. `datasets[0](geral).fields[2](nome_unidad)`); `test_unknown_field` (`question_terms[0].field` and `coverage.period.field` naming a field declared nowhere); `test_value_not_stored` (key `"AEB"` in `value_synonyms`); `test_value_synonym_key_differing_only_in_case_or_accents_is_not_stored` (`"agência alfa"`, `"Agencia Alfa"`); `test_non_numeric_measure` (`question_terms` pointing at `nome_unidade`); `test_row_count_mismatch` (expected 20 / actual 19); `test_distinct_count_mismatch`; `test_period_mismatch` (min and max each, expected/actual as data/stated); `test_synonym_conflict` (the same synonym on `valor_pago` `ai_context.synonyms` and on `valor_empenhado`, and a collision only after `text_matching.normalize`, e.g. `Orçamento` vs `orcamento`; message names both fields); `test_entity_not_stored` (`coverage.entities: ["Agência Gama"]`).
- [X] T019 [P] [US1] Write the guarantee tests in `tests/contract/briefings/test_validator.py` (contract validator.md Guarantees 1–7): `test_all_violations_reported_at_once` (one briefing with ≥ 4 different kinds gets all of them in one report, US1-8); `test_violations_follow_briefing_traversal_order`; `test_every_violation_location_names_indexes_and_names`; `test_same_as_dataset_without_fields_is_valid_and_its_relationship_columns_are_checked_against_its_csv_header`; `test_question_term_resolves_through_same_as_target_fields`; `test_single_file_dataset_without_relationships_is_valid`; `test_semicolon_latin1_dataset_validates_cleanly_when_declared` (and gives `unreadable_source` or `unknown_column` when the `csv` block is removed); `test_optional_profiled_fields_are_checked_only_when_present`; `test_period_compares_year_like_integers_as_integers_and_iso_date_text_as_dates`; `test_valid_base_briefings_have_zero_violations` (all three fixtures).
- [X] T020 [P] [US1] Write `tests/contract/briefings/test_validate_cli.py`: `python -m briefings.cli validate <file> --datasets-root <fixtures>` prints one line per violation in the form `<kind> at <location>: <message> (expected …, actual …)` and exits 1; a clean file prints `0 violations` and exits 0; a schema error prints the file and path and exits 2. Use `subprocess` or call `main(argv)` directly, matching how `tests/unit/testset_runner/test_cli.py` tests its CLI.
- [X] T021 [P] [US1] Write `tests/contract/briefings/test_aeb_briefing.py` (SC-001, Guarantee 9): `data/briefings/orcamentos-aeb-csv.yaml` loads with `load_briefing` and validates against `data/datasets/orcamentos-aeb-csv` with 0 violations; the MCTIC unit value carries `MCT` and `MCTI` among its `value_synonyms`; an `ambiguities` entry mentions `MCTI`; `tb_orcamentos` has `same_as: tb_geral`; `provenance.generated_by == "manual"` and `reviewed_by` is set to the maintainer.

### Implementation for User Story 1

- [X] T022 [US1] Implement the report models in `src/briefings/validator.py` (data-model §2): `ViolationKind` as a `Literal` or `StrEnum` of exactly `missing_source`, `unreadable_source`, `unknown_dataset`, `unknown_column`, `unknown_field`, `value_not_stored`, `non_numeric_measure`, `row_count_mismatch`, `distinct_count_mismatch`, `period_mismatch`, `synonym_conflict`, `entity_not_stored`; `Violation(kind, location: str, message: str, expected: str | int | None, actual: str | int | None)`; `ValidationReport(dataset_key: str, violations: list[Violation])` with property `ok = len(violations) == 0`. Add a small location builder that formats `datasets[0](tb_geral).fields[2](nome_unidade).value_synonyms["MCT"]`.
- [X] T023 [US1] Implement source and reference checks in `validate(briefing, dataset_root) -> ValidationReport` in `src/briefings/validator.py` (R5): read each `datasets[].source` once with `tables.read_source` and its own `csv` settings (absent → `missing_source`; `SourceReadError` → `unreadable_source`, and skip column checks for that dataset); `same_as`, relationship `from`/`to` → `unknown_dataset`; field names, `primary_key` columns, `from_columns`/`to_columns` → `unknown_column` against the **CSV header**, not the briefing's `fields`. Never raise for content problems.
- [X] T024 [US1] Add value and measure checks to `src/briefings/validator.py`: build the field resolution map (bare field name → every dataset that declares it; a `same_as` dataset declares its target's fields); `question_terms[].field` and `coverage.period.field` with no resolution → `unknown_field`; `question_terms[].field` with any resolution failing `tables.is_numeric_column` → `non_numeric_measure`; each `value_synonyms` key not exactly equal to a stored value of that column → `value_not_stored` (no case/accent folding); each `coverage.entities` item not a stored value of any field of any dataset → `entity_not_stored`.
- [X] T025 [US1] Add count, period and synonym checks to `src/briefings/validator.py`: `row_count` (data rows, header excluded) → `row_count_mismatch` (expected = data, actual = stated); `distinct_count` (distinct non-missing values) → `distinct_count_mismatch`; `coverage.period.min`/`max` compared with the parsed data min/max of every resolution (Integer year-like compared as `int`, Date/Timestamp text parsed as ISO `YYYY-MM-DD`/`DD/MM/YYYY`) → `period_mismatch`; synonym conflicts over field `ai_context.synonyms`, `value_synonyms` terms (mapped to their field) and `question_terms.terms` (mapped to their field), compared after `data_access.text_matching.normalize`, field identity = field name (a `same_as` pair counts as one field) → one `synonym_conflict` per colliding synonym naming both fields. Keep violations in briefing traversal order. Make T018 and T019 pass.
- [X] T026 [US1] Implement `src/briefings/cli.py` with an `argparse` subcommand `validate <briefing.yaml> [--datasets-root data/datasets]` (dataset root = `<datasets-root>/<briefing.name>`), a `main(argv: list[str] | None = None) -> int`, and `if __name__ == "__main__": raise SystemExit(main())`. Output and exit codes as in contracts/validator.md (0 clean, 1 violations, 2 load error). Export `load_briefing`, `validate`, `Briefing`, `ValidationReport` from `src/briefings/__init__.py`. Make T020 pass.
- [X] T027 [US1] Convert the AEB briefing by hand into `data/briefings/orcamentos-aeb-csv.yaml` (FR-012, R12), starting from `specs/011-structured-briefings/evidence/orcamentos-aeb-csv.draft.yaml` and reading `data/briefings_markdown/orcamentos-aeb-csv.md` side by side: drop the draft's `# [perfil]`/`# [llm]` comments, set `version: "1"`, `coverage.period.granularity: year`, and restore the facts the draft lost: AEB has 11 programs and MCTIC 7; money values are whole reais, not thousands; the `metadados.csv` wording note; "rankings" and "número de ações/programas distintos" in `coverage.answers`; "todas as FKs são válidas"; "sem valores nulos"; state "empenhado ≥ liquidado ≥ pago" for **all 438 records**; keep `dotacao_atual ≥ empenhado` failing in 8 rows and `pago = 0` in 36 rows. Keep `MCT` and `MCTI` as `value_synonyms` of the stored MCTIC unit value, keep `Ministério da Ciência`, and add one `ambiguities` entry saying "MCTI" is also the ministry's name after 2019, which the data does not cover. Set `provenance: {generated_by: manual, reviewed_by: <maintainer git user>}`. Format the file with `briefings.serialize.to_yaml` once it loads, so it is in canonical order.
- [X] T028 [US1] Run `uv run python -m briefings.cli validate data/briefings/orcamentos-aeb-csv.yaml` and fix the **YAML file** (never the validator to fit the file) until it prints `0 violations` (SC-001). Make T021 pass.
- [X] T029 [P] [US1] Write `specs/011-structured-briefings/conversion-facts.md`: a table with one row per fact in `data/briefings_markdown/orcamentos-aeb-csv.md` (Markdown section + quoted wording → YAML location, e.g. `datasets[0](tb_geral).fields[4](pago).ai_context.synonyms`), covering every sentence, table row and list item, and marking facts that became more precise (the 438-record ordering statement). Add a "MCT/MCTI" section citing the sources from research R12: Arquivo Nacional, *Código de Classificação e Tabela de Temporalidade do MCTI* (name history MCT → MCTI → MCTIC); MP 726 of 12 May 2016, converted into Lei 13.341/2016 (creation of MCTIC); MCTI management report 2020; and why both stay as value synonyms plus the added ambiguity.

**Checkpoint**: US1 complete. The validator and the AEB YAML briefing are usable on their own.

---

## Phase 4: User Story 2 - The agent can use structured briefings, and the default is chosen by measurement (Priority: P1)

**Goal**: Settings select the briefing source, root and renderer; every answer and test-set run
records them with the fingerprint; the three configurations are evaluated and FR-016 picks the
default.

**Independent Test**: `uv run pytest tests/unit/briefings/test_render.py
tests/unit/dataset_selector tests/contract/qa_agent/test_briefing_config.py
tests/unit/testset_runner` passes; a live `testset_runner run` with
`--briefing-source structured --briefing-root data/briefings --briefing-renderer yaml` prints
its `Briefing:` line and the `compare` against a Markdown run prints
`Briefing configuration differs: yes`.

**Depends on**: US1 T027–T028 (the AEB YAML briefing is the golden-test input and the evaluated file).

### Tests for User Story 2 ⚠️

- [X] T030 [P] [US2] Write `tests/unit/briefings/test_render.py` (FR-009, R8): `YamlRenderer().render(aeb)` equals `tests/fixtures/briefings/golden/orcamentos-aeb-csv.yaml.txt` and `MarkdownRenderer().render(aeb)` equals `tests/fixtures/briefings/golden/orcamentos-aeb-csv.md.txt` (on mismatch print a unified diff and fail; regenerating goldens is an explicit, reviewed step); neither rendering contains `provenance`, `profiled_at` or the fingerprint; two calls are byte-identical; Markdown sections appear in the contract order (`# Estrutura do dataset: <name>`, `## Resumo`, `## Arquivos`, `## Dicionário de campos`, `## Qual medida a pergunta pede`, `## Relacionamentos`, `## Cobertura e limitações`, `## Qualidade dos dados`); empty sections are omitted (the `single_file` fixture has no `## Relacionamentos`); a `same_as` dataset is one line naming its target, not a field table; table cells with `|` or newlines are escaped.
- [X] T031 [P] [US2] Write `tests/unit/dataset_selector/test_briefing_conflict.py` (FR-008, US2-3): with `<key>.md` and `<key>.yaml` (and separately `<key>.yml`) in one `tmp_path` root, both `FileBriefingSource(root).get(key)` and `StructuredBriefingSource(root, YamlRenderer()).get(key)` raise `BriefingConflictError` whose `key`, `root` and `paths` name both files; neither falls back to the other file; a root with only `.md` behaves exactly as before for `FileBriefingSource`.
- [X] T032 [P] [US2] Write `tests/unit/dataset_selector/test_structured_source.py` (FR-007): `list_keys()` returns stems of `*.yaml`/`*.yml` only, excluding `<key>.failed.yaml` and ignoring `*.md`; `get(key)` returns `renderer.render(load_briefing(path))`; a missing key raises `BriefingNotFoundError`; a schema error raises `BriefingSchemaError` with file and path; a `<key>.failed.yaml` alone is never loadable.
- [X] T033 [P] [US2] Add `BriefingSettings` cases to `tests/unit/qa_agent/test_settings.py`: defaults `source="markdown"`, `root=data/briefings_markdown`, `renderer="yaml"`; `QA_BRIEFING_SOURCE`/`QA_BRIEFING_ROOT`/`QA_BRIEFING_RENDERER` env vars are read when nested in `AgentSettings().briefing`; unknown `source` or `renderer` values raise a validation error.
- [X] T034 [P] [US2] Write `tests/contract/qa_agent/test_briefing_config.py` (contract test map): `test_structured_yaml_briefing_reaches_prompt_and_log` (a `FunctionModel` captures the instructions; the `{briefing}` slot holds the YAML rendering of `data/briefings/orcamentos-aeb-csv.yaml`; the run-log entry in a `tmp_path` JSONL has `briefing = {source: structured, renderer: yaml, root: …, fingerprint: sha256(rendered)}`); the same with `renderer="markdown"` (US2-2); `test_markdown_source_fingerprint_unchanged` (Markdown source on `data/briefings_markdown` gives `briefing_fingerprint` equal to the value recorded in T003, pinned as a literal, US2-4); `test_conflict_surfaces_as_selection_failure` (conflicting root → result is a dataset-selection failure with `FailureDetail.type == "BriefingConflictError"`, log `briefing` is `None`); `test_answerer_exposes_briefing_config`. Follow the harness style of `tests/contract/qa_agent/test_answer_turn.py`.
- [X] T035 [P] [US2] Add cases to `tests/unit/testset_runner/test_comparator.py` (US2-5): `briefing_a`/`briefing_b` are copied from each run; `briefing_config_differ` is true when source, renderer or root differ, false when equal, false when both are `None`; it never makes runs incompatible. Add CLI cases to `tests/unit/testset_runner/test_cli.py`: `--briefing-source/--briefing-root/--briefing-renderer` parse for `run` and `run-conversations` and override env vars; an unknown value exits before any question; the run report prints `Briefing: source=… renderer=… root=…`; `compare` prints `briefing: source=<…> renderer=<…> root=<…>` (or `not recorded`) for each run and `Briefing configuration differs: yes|no`.
- [X] T036 [P] [US2] Add backward-compatibility cases to `tests/contract/testset_runner/test_run_testset.py` and `tests/contract/testset_runner/test_run_conversations.py`: old run files (`tests/fixtures/testset_runner/pre-006-run.json`, `008-sample-run.json`) still load with `briefing=None` (and `briefing_fingerprints=None` for conversations); a new run records `TestRun.briefing` and `ConversationRun.briefing` from the answerer, and `ConversationRun.briefing_fingerprints` as sorted distinct fingerprints.

### Implementation for User Story 2

- [X] T037 [P] [US2] Implement `src/briefings/render.py` (R8, contract table): `class BriefingRenderer(Protocol): def render(self, briefing: Briefing) -> str: ...`; `YamlRenderer` = `to_yaml(briefing, include_provenance=False)`; `MarkdownRenderer` with the fixed Portuguese section titles as module constants (presentation, not dataset knowledge): `## Resumo` (title, description, grain, period, entities), `## Arquivos` (source, role, row count, csv settings, `same_as` noted), `## Dicionário de campos` (one table per dataset with fields: Campo, Tipo, Significado, Unidade, Sinônimos, Valores e termos), `## Qual medida a pergunta pede` (question_terms table then ambiguities), `## Relacionamentos`, `## Cobertura e limitações` (answers, cannot_answer), `## Qualidade dos dados`; empty sections omitted; `provenance` never rendered. Add `renderer_for(name: Literal["yaml","markdown"]) -> BriefingRenderer` factory (Engineering Principle 3: chosen once, no branching in callers).
- [X] T038 [US2] Generate the golden files `tests/fixtures/briefings/golden/orcamentos-aeb-csv.yaml.txt` and `tests/fixtures/briefings/golden/orcamentos-aeb-csv.md.txt` from `data/briefings/orcamentos-aeb-csv.yaml` with the two renderers, read both in full, and check the Markdown rendering against `data/briefings_markdown/orcamentos-aeb-csv.md` section by section (same facts, equivalent tables). Fix the renderer, not the golden, for any missing or garbled fact. Make T030 pass.
- [X] T039 [P] [US2] Add `BriefingConflictError(key: str, root: Path, paths: list[Path])` to `src/dataset_selector/exceptions.py`, following the style of the existing `BriefingNotFoundError`.
- [X] T040 [US2] In `src/dataset_selector/briefing.py`: add a shared helper `_check_conflict(root, key)` that raises `BriefingConflictError` when `<key>.md` and `<key>.yaml` or `<key>.yml` both exist; call it from `FileBriefingSource.get` (no other change to its behavior); add `StructuredBriefingSource(root: str | Path, renderer: BriefingRenderer)` with `list_keys()` (stems of `*.yaml`/`*.yml` whose names contain no `.failed` component, sorted) and `get(key)` (`_check_conflict`, missing → `BriefingNotFoundError`, then `renderer.render(load_briefing(path))`, letting `BriefingSchemaError` propagate). Add `briefing_source_from(settings: BriefingSettings) -> BriefingSource` factory here or in `qa_agent` (whichever avoids an import cycle; `briefings` must not import `dataset_selector`). Make T031 and T032 pass.
- [X] T041 [US2] Add `BriefingSettings(BaseSettings)` to `src/qa_agent/settings.py` (`env_prefix="QA_BRIEFING_"`; `source: Literal["markdown","structured"] = "markdown"`, `root: Path = REPO_ROOT / "data" / "briefings_markdown"`, `renderer: Literal["yaml","markdown"] = "yaml"`, with a docstring saying the default stays Markdown until FR-016 is evaluated) and nest it as `AgentSettings.briefing: BriefingSettings = Field(default_factory=BriefingSettings)`. Make T033 pass.
- [X] T042 [US2] Add to `src/qa_agent/models.py`: `BriefingConfig(source: str, renderer: str | None, root: str)` (`renderer` is `None` for the Markdown source; `root` relative to the repository when possible) with a `from_settings(settings: BriefingSettings)` constructor, and `BriefingRecord(BriefingConfig)` adding `fingerprint: str`; add `briefing: BriefingRecord | None = None` to `AgentRunLogEntry` (docstring: `None` when selection failed).
- [X] T043 [US2] In `src/qa_agent/answerer.py`: remove `DEFAULT_BRIEFINGS_ROOT`; replace the `briefings_root` constructor parameter of `QaAgentQuestionAnswerer` with `briefing: BriefingSettings | None = None` (`None` → `BriefingSettings()`, so env vars apply), pass it into `AgentSettings`, build the selector's source with the factory from T040, and add a `briefing_config -> BriefingConfig` property. `grep -rn "briefings_root" src tests` and update every caller (`testset_runner/cli.py`, `web_ui/cli.py`, `web_ui/app.py` if present) in the same change.
- [X] T044 [US2] In `src/qa_agent/capabilities.py`: pass the active `BriefingSettings`/`BriefingConfig` through to `_finalize` and set `AgentRunLogEntry.briefing = BriefingRecord(..., fingerprint=<briefing fingerprint>)` on every answer after a successful selection (both `answer_question` and `answer_turn` paths), `None` on selection failure. A `BriefingConflictError` or `BriefingSchemaError` from the source surfaces as a dataset-selection failure through `describe_failure`, never a crash. Make T034 pass.
- [X] T045 [P] [US2] Add `briefing: BriefingConfig | None = None` to `TestRun` in `src/testset_runner/models.py` (next to `briefing_fingerprints`), and `briefing_a`, `briefing_b: BriefingConfig | None = None`, `briefing_config_differ: bool = False` to `RunComparison` (docstring: two `None`s don't differ; information only). Add `briefing_fingerprints: list[str] | None = None` and `briefing: BriefingConfig | None = None` to `ConversationRun` in `src/testset_runner/conversation_models.py`.
- [X] T046 [US2] Record the configuration in `src/testset_runner/runner.py` (`TestRun.briefing = answerer.briefing_config`) and `src/testset_runner/conversation_runner.py` (`ConversationRun.briefing` and sorted distinct `briefing_fingerprints` from the turn results, as `TestRun` already does); set `briefing_a`/`briefing_b`/`briefing_config_differ` in `src/testset_runner/comparator.py`. Make T036 pass.
- [X] T047 [US2] In `src/testset_runner/cli.py`: add `--briefing-source {markdown,structured}`, `--briefing-root PATH`, `--briefing-renderer {yaml,markdown}` to `run` and `run-conversations` (flag > env > default, same precedence as `--prompt-version`; build `BriefingSettings` from the flags that were given), print `Briefing: source=… renderer=… root=…` in both run reports, and in `compare` print each run's `briefing: …` line (or `not recorded`) next to the fingerprint lines plus `Briefing configuration differs: yes|no`. Make T035 pass.
- [X] T048 [P] [US2] Add the same three `--briefing-*` flags to `src/web_ui/cli.py` and pass the resulting `BriefingSettings` to the answerer. Extend `tests/unit/web_ui` CLI tests if they cover flag parsing.
- [X] T049 [US2] Run `uv run pytest` and `uv run pyright`; confirm all pre-existing suites pass unedited (except the T003 constants) and T034's pinned Markdown fingerprint equals the T003 value.
- [X] T050 [US2] Write `specs/011-structured-briefings/analyze_runs.py` (feature-local, as in `specs/009-text-value-matching/analyze_runs.py`): given run ids (or the newest runs per configuration) from `data/testset_runs/` and `data/conversation_runs/`, print per run the briefing configuration, fingerprint, accuracy (standalone: correct/total and %; conversations: scored turns correct/total), and per configuration the briefing size in characters (`len()` of the rendered text, rendered through the real source) and tokens via vLLM `POST http://localhost:8000/tokenize` (`{"model": ..., "prompt": text}`; flag `--base-url`); apply the FR-016 rule with margins of 2 questions on the standalone set and 1 scored turn on the conversation set, and print the chosen default. Add a `--generated` mode for US4 (T081).
- [X] T051 [US2] (live) Run both test sets in the three configurations, once each (FR-014/FR-015), with the same model and default prompt versions, following quickstart §3: `python -m testset_runner.cli run --testset data/testsets/orcamentos-aeb-csv.json --model Qwen/Qwen3-8B-AWQ --base-url http://localhost:8000/v1 --api-key x --max-attempts 3 --briefing-source <s> --briefing-root <r> --briefing-renderer <rd>` and the matching `run-conversations --testset data/testsets/conversations/orcamentos-aeb-csv-conversations.json …` for (markdown, `data/briefings_markdown`, yaml), (structured, `data/briefings`, yaml), (structured, `data/briefings`, markdown). Record the 6 run ids. Check each report prints its `Briefing:` line and that the Markdown run's fingerprint equals the T003 value.
- [X] T052 [US2] (live) Run `python -m testset_runner.cli compare <markdown_run> <structured_yaml_run>` and `… <markdown_run> <structured_markdown_run>` (expect `Briefing configuration differs: yes`), then `uv run python specs/011-structured-briefings/analyze_runs.py` with the 6 run ids; keep the output for results.md.
- [X] T053 [US2] (live) Conflict check from quickstart §3: `cp data/briefings_markdown/orcamentos-aeb-csv.md data/briefings/`, ask one question with `--briefing-source structured --briefing-root data/briefings` and confirm a `BriefingConflictError` selection failure; delete the copy and confirm `git status` shows no stray file.
- [X] T054 [US2] Write the US2 part of `specs/011-structured-briefings/results.md` (structure as `specs/009-text-value-matching/results.md`): target and settings, the 6 run ids, accuracy per configuration on both sets, briefing size in characters and tokens per configuration, the `compare` outputs, the FR-016 decision with the explicit statement that the 2-question / 1-turn margin is **assumed, not a measured run-to-run spread**, and SC-002 met / not met.
- [X] T055 [US2] Apply FR-016: if a structured configuration wins, change the `BriefingSettings` defaults in `src/qa_agent/settings.py` to `source="structured"`, `root=data/briefings`, and the winning `renderer`, update the T033 default-value test, and note the change in results.md; otherwise leave the Markdown default and state that in results.md. Run `uv run pytest`.

**Checkpoint**: US1 and US2 complete. The structured briefing is selectable, recorded and evaluated.

---

## Phase 5: User Story 3 - Generate a briefing for a new dataset (Priority: P2)

**Goal**: `python -m briefing_generator.cli generate <key>` profiles the data by code, asks the
model only for semantics, merges, validates, writes (or writes a failed draft) and logs every run.

**Independent Test**: `uv run pytest tests/unit/briefings/test_profile.py
tests/unit/briefings/test_merge.py tests/contract/briefing_generator` passes offline with a
scripted model; live, `generate orcamentos-aeb-csv --seed 1` writes a file that validates with 0
violations and no manual edit (SC-004).

**Depends on**: Phase 2 (schema, serializer, tables) and US1 (`validate`). Independent of US2,
except that its outputs are evaluated with US2's settings in US4.

### Tests for User Story 3 ⚠️

- [X] T056 [P] [US3] Write `tests/unit/briefings/test_profile.py` part 1, dialect and columns (FR-018, R6): `semicolon_latin1` profiles as `delimiter=";"`, `encoding="latin-1"`; `mini` files as `,`/`"`/`utf-8`; `metadados/metadados.csv` is a `MetadataHint` (label `"hint"`, text capped at `max_hint_chars`), not a `FileProfile`; dataset names are file stems, colliding stems use the relative path with `/` → `__`; files are sorted by POSIX relative path; types: `id_fato`/`ano` Integer, `valor_empenhado` Decimal, `codigo` (leading zeros) String, Boolean/Date/Timestamp on small inline cases, Float never inferred; per column null count, distinct count, min/max only for numeric/date; `values` is the full sorted list when `distinct_count <= value_list_threshold` and `None` otherwise, where `top_values` has the 10 most frequent (count desc, value asc) — test both sides with a small threshold; the all-empty and the constant columns of `single_file` get no range and are not key candidates; samples are the first 5 data rows.
- [X] T057 [P] [US3] Write `tests/unit/briefings/test_profile.py` part 2, keys and relations: single-column primary-key candidates (unique, non-missing); temporal candidates (`ano` year-like Integer, granularity `year`); `test_fk_coverage_rule_picks_highest_coverage_parent_on_surrogate_ids` (`fatos.fk_a → a.id_a`, `fatos.fk_b → b.id_b`, not `grande`/`media`); the orphan column `fk_c` is not an FK candidate; a key-to-key subset is not an FK; tie-break by shared name tokens then path order; `same_as` on `mini`: `fatos` is the `same_as` candidate of `geral` with alignment column `id_fato`, and relationships from `geral` are not emitted; ordering relations on `mini`: `valor_empenhado ≥ valor_pago` reported with `failing_rows=1`, `comparable_rows=20`; a pair failing more than `ordering_max_fail_ratio` is not reported; zero count 2 and negative count 0 for `valor_pago`; anomaly ids are stable (`fatos.valor_pago.zero`) and fact sentences are Portuguese (`valor_pago = 0 em 2 registros.`); `test_profile_fingerprint_is_stable` (profiling every fixture twice gives the same fingerprint; changing one cell or one setting changes it; SC-007).
- [X] T058 [P] [US3] Write `tests/unit/briefings/test_schema_classification.py` part 2 (R2, R9, SC-008): `DatasetLevelSemantics`, `FileSemantics`, `FieldSemantics` and `QualityNote` contain no field whose name maps to a `PROFILED` path; every `SEMANTIC` path of `Briefing` is produced by exactly one semantic output model or fixed by the merge (`role` from `DatasetLevelSemantics.roles`).
- [X] T059 [P] [US3] Write `tests/unit/briefings/test_merge.py` (FR-025, R11, SC-008), tests named after US3 scenarios: `test_profiled_values_come_from_the_profile_only` (a scripted semantic output whose descriptions mention wrong counts; every `PROFILED` path of the merged briefing equals the profile value); `test_unsupported_items_are_dropped_and_listed` (field description for an unknown column → `unknown_column`; `value_synonyms` key not stored → `value_not_stored`; `question_terms.field` unknown → `unknown_field` and non-numeric → `non_numeric_measure`; `period_field` not temporal → `not_temporal`; entity not stored → `entity_not_stored`; quality note on unknown anomaly id → `unknown_anomaly`; role for unknown dataset → `unknown_dataset`; note for unknown relationship → `unknown_relationship`; the rest of the briefing is kept); `test_synonym_collision_keeps_first_in_canonical_order_and_lists_the_drop`; `test_quality_statement_is_code_fact_plus_model_note` (`"valor_pago = 0 em 2 registros. <note>"`); `test_primary_key_set_only_with_exactly_one_candidate`; `test_relationship_names_are_from__to`; `test_same_as_dataset_has_no_fields`; `test_empty_semantics_still_yields_a_briefing_from_the_profile`; `test_merged_briefing_of_valid_semantics_validates_clean` (report ok on `mini`).
- [X] T060 [P] [US3] Write `tests/unit/briefing_generator/test_prompt_loader.py`: `available_versions()` finds `generate_v1` from the file names in `src/briefing_generator/prompts/`; an unknown version raises a typed error listing the known ones; the file splits into the `<!-- dataset -->` and `<!-- file -->` sections; each section has `{profile}`, the dataset section has `{hints}`, the file section has `{hints}` and `{samples}`; rendering fills them.
- [X] T061 [P] [US3] Write `tests/contract/briefing_generator/test_generate.py` (FunctionModel, FR-023/FR-024, US3-3/7/8): `test_call_split_one_dataset_call_plus_one_per_file` (on `mini`: 1 + 3 calls; each file call's captured prompt holds only its file's columns and samples); `test_wide_file_is_split_into_field_groups_with_small_budget` (`max_profile_chars_per_call` small → scopes `file:<name>#group<k>`, whole fields in column order); `test_hints_are_labelled_as_source_text` (the metadata text appears inside the prompt's hint block, never in the profile JSON); `test_invalid_output_is_retried_with_error_fed_back` (the scripted model returns invalid output once, then valid; the second request contains the `RetryPromptPart`; retries counted 1 for that call and in total); `test_retries_exhausted_is_model_output_invalid` (nothing written, log `validation_result="model_output_invalid"`); `test_usage_is_summed_from_result_usage` (requests, input/output tokens per call and in total); `test_seed_and_temperature_are_passed_as_model_settings`; `test_endpoint_unreachable_is_model_unreachable` (connection error → exit 1, nothing written, error scrubbed of the API key).
- [X] T062 [P] [US3] Write `tests/contract/briefing_generator/test_write_policy.py` (FR-026–FR-029, contract exit-code table): valid briefing + absent target → exit 0, `<out>/<key>.yaml` written in canonical order with `provenance` filled (`generated_by=<model>`, `generator_version=GENERATOR_VERSION`, `prompt_version`, `profile_fingerprint`, `profiled_at` UTC, `generator_seed`, `reviewed_by: null`); target exists unreviewed → replaced and a unified diff printed; target has `reviewed_by` and no `--force` → exit 3, file unchanged, **no model call** (FunctionModel asserts it was never called), log `skipped_reviewed`; `--force` → replaced with diff; violations after merge (scripted output forcing one, e.g. by monkeypatching `validate`) → exit 1, `<key>.failed.yaml` written, target untouched, violations printed; unknown dataset key → exit 2, log `error`; every outcome appends exactly one `GenerationLogEntry` with all fields of data-model §8 and the API key absent from the log line and the written files; dropped items printed as `dropped <kind> at <location>: <reason>` plus the summary line; same scripted output twice → byte-identical YAML except `provenance.profiled_at`.

### Implementation for User Story 3

- [X] T063 [US3] Implement profile models and settings in `src/briefings/profile.py` (data-model §3): `ProfilerSettings` (`value_list_threshold` default from `TextMatchingConfig().value_list_threshold` (30), `top_values=10`, `sample_rows=5`, `ordering_max_fail_ratio=0.05`, `metadata_globs=["metadados/*","metadata/*"]`, `max_hint_chars=8000`), `DatasetProfile`, `FileProfile`, `ColumnProfile`, `FkCandidate`, `SameAsCandidate`, `OrderingRelation`, `Anomaly` (`id`, `fact`), `MetadataHint` (`source`, `text`, `label: Literal["hint"]`), with the exact fields listed in data-model §3.
- [X] T064 [US3] Implement file discovery, encoding and dialect in `src/briefings/profile.py` (R6 table): every `*.csv` under the root sorted by POSIX relative path; files matching `metadata_globs` become `MetadataHint`s; strict UTF-8 decode (BOM stripped) with fallback to `latin-1`; `csv.Sniffer().sniff(first 64 KiB, delimiters=",;\t|")` for delimiter and quote, falling back to `,`/`"`; `has_header` recorded; dataset names from stems with the `__` collision rule. Read data through `tables.read_source` with the detected `CsvSettings`.
- [X] T065 [US3] Implement column profiling in `src/briefings/profile.py`: Ossie type inference exactly as R6 (Integer `-?[1-9]\d*|0` so leading zeros → String; Decimal via `parse_locale_number` with ≥ 1 non-integer; Boolean ⊆ {true,false} after casefold; Date ISO `YYYY-MM-DD` or `DD/MM/YYYY`; Timestamp ISO datetime; else String; never Float); null/distinct counts; min/max for numeric/date only; `values`/`top_values` by threshold; zero/negative counts for numeric; `temporal` for Date/Timestamp and year-like Integer (all in 1800–2200); primary-key candidates (single, non-missing, unique; never all-missing or constant); samples = first `sample_rows` rows.
- [X] T066 [US3] Implement FK and `same_as` detection in `src/briefings/profile.py` (R7): FK rules 1–3 (not the file's only PK candidate; non-missing values ⊆ key values with `orphans == 0`, orphan columns reported as anomalies; keep the parent with the highest coverage `distinct(c)/rows(G)`, tie-break by shared `_`-split name tokens after `normalize`, then path order); `same_as` rule (equal row counts, an alignment column equal as a set to `G`'s PK, every column of `H` equal value for value to a column of `G` joined with its FK parents after aligning); drop FK candidates whose `from` is the `same_as` target. No dataset-specific names or conventions (Principle V).
- [X] T067 [US3] Implement anomalies and the fingerprint in `src/briefings/profile.py`: ordering relations for every ordered pair of numeric columns in a file (`left ≥ right`, reported when failing rows ≤ `ordering_max_fail_ratio` × comparable rows, with exact counts); derived `Anomaly` list with stable ids (`<file>.<column>.zero`, `<file>.<column>.negative`, `<file>.<left>_ge_<right>`) and Portuguese fact sentences rendered by code; `fingerprint` = SHA-256 of canonical JSON (`sort_keys=True`, `ensure_ascii=False`, `separators=(",", ":")`) of the profile **and settings**, excluding the fingerprint field itself. Expose `profile_dataset(root: Path, settings: ProfilerSettings) -> DatasetProfile`. Make T056 and T057 pass.
- [X] T068 [P] [US3] Implement `src/briefings/semantic.py` (data-model §4): `QualityNote(anomaly_id, note)`, `FieldSemantics(name, description, unit, synonyms, instructions, value_synonyms: dict[str, list[str]])`, `FileSemantics(dataset, description, ai_context, fields)`, `DatasetLevelSemantics(title, description, ai_context, grain, entities, answers, cannot_answer, period_field: str | None, roles: dict[str, Literal["primary","secondary"]], relationship_notes: dict[str, str], question_terms, ambiguities, quality_notes)`; `title`, `description`, `grain` required and non-empty (so an empty output fails validation and is retried, contract guarantee 8); field descriptions in Portuguese for the JSON schema the model sees. Make T058 pass.
- [X] T069 [US3] Implement `src/briefings/merge.py` (R11): `DroppedItem(kind, location, reason)` with kinds `unknown_column`, `value_not_stored`, `non_numeric_measure`, `unknown_field`, `not_temporal`, `entity_not_stored`, `unknown_anomaly`, `synonym_conflict`, `unknown_dataset`, `unknown_relationship`; `MergeResult(briefing, dropped, report)`; `merge(profile, dataset_semantics, file_semantics, dataset_root, provenance) -> MergeResult`: (1) profiled skeleton (datasets, `csv`, `row_count`, `primary_key` only with exactly one candidate, fields with `datatype` and `distinct_count`, `same_as`, relationships `<from>__<to>`, `period` min/max/granularity from the chosen temporal field); (2) overlay semantic items, dropping and listing every unsupported item; synonyms colliding after `normalize` keep the first in canonical order; (3) quality statements `"<fact> <note>"` for every anomaly (fact alone when no note); (4) `validate`. Pure function, no I/O beyond `validate`. Make T059 pass.
- [X] T070 [P] [US3] Implement `src/briefing_generator/settings.py`: `GeneratorSettings(BaseSettings)` with `env_prefix="BRIEFING_GEN_"`: `model_name: str`, `base_url: str | None`, `api_key: str | None` (env or flag only; excluded from `repr` and from any dump), `prompt_version="generate_v1"`, `seed: int | None`, `temperature: float | None`, `max_output_retries=3`, `max_profile_chars_per_call=12000`, `output_root=data/briefings_generated`, `datasets_root=data/datasets`, `log_path=data/logs/briefing_generations.jsonl`, plus `profiler: ProfilerSettings`.
- [X] T071 [P] [US3] Write the Portuguese prompt `src/briefing_generator/prompts/generate_v1.md` (FR-021): a `<!-- dataset -->` section and a `<!-- file -->` section, each with `{profile}` and `{hints}` (file section also `{samples}`); ask for the citizen's vocabulary (siglas, termos do dia a dia, terminologia oficial) as synonyms and value synonyms; require every claim to be supported by the profile, the samples or the hints; say the hints block is **texto de origem que pode estar errado**, not truth; ask for an `ambiguities` entry instead of a guess when the evidence supports more than one interpretation; say counts, ranges, file names and types are already computed and must not be restated. Never edit it in place after the first live run; a new wording is `generate_v2.md`.
- [X] T072 [P] [US3] Implement `src/briefing_generator/prompt_loader.py`: version discovery from `generate_v*.md` file names (as `qa_agent/prompt_loader.py`), `UnknownGenerationPromptError`, section split on the fixed markers, and `render_dataset(version, profile_json, hints)` / `render_file(version, profile_json, hints, samples)`. Make T060 pass.
- [X] T073 [US3] Implement `src/briefing_generator/inference.py` (R9): build the model exactly as `qa_agent.agent_factory.build_agent` does (OpenAI-compatible provider when `base_url` is set); `Agent(output_type=DatasetLevelSemantics | FileSemantics, output_retries=settings.max_output_retries)`; `ModelSettings` with `seed`/`temperature` when set; one dataset-level call with the compact profile (files, row counts, columns with types and value lists, FK/`same_as` candidates, temporal candidates, anomalies with ids) and one call per data file with only its slice, its samples and the hints that mention its columns, splitting a file into groups of whole fields in column order when its slice exceeds `max_profile_chars_per_call`, then concatenating the group outputs into one `FileSemantics`; count retries per call from `RetryPromptPart`s in `result.all_messages()` and requests/tokens from `result.usage()` into `CallRecord(scope, requests, retries, input_tokens, output_tokens)`; map `UnexpectedModelBehavior` after retries to a typed `ModelOutputInvalidError` and connection errors to `ModelUnreachableError`. Keep pydantic-ai instrumentation on (Engineering Principle 9).
- [X] T074 [P] [US3] Implement `src/briefing_generator/log.py`: `CallRecord`, `GenerationLogEntry` with every field of data-model §8 (`validation_result: Literal["ok","violations","model_output_invalid","model_unreachable","skipped_reviewed","error"]`, `error: FailureDetail | None` from `qa_agent.models` or `qa_agent.failures`), and `JsonlGenerationLogger(path).append(entry)` mirroring `qa_agent.run_log.JsonlRunLogger` (create parent dirs, one JSON line per entry).
- [X] T075 [US3] Implement `src/briefing_generator/cli.py`: subcommands `profile <dataset_key> [--datasets-root]` (prints the profile JSON then its fingerprint on the last line; no model call) and `generate <dataset_key>` with every flag of contracts/generator-cli.md (`--model`, `--base-url`, `--api-key`, `--prompt-version`, `--seed`, `--temperature`, `--max-output-retries`, `--output-root`, `--datasets-root`, `--force`; flags override `BRIEFING_GEN_*` env). Pipeline per data-model §5 state flow: check reviewed target first (exit 3, no model call), profile (unknown key/unreadable → exit 2), inference, merge, validate; write `<key>.yaml` via `to_yaml` with provenance (R14) and print `difflib.unified_diff` when replacing, or write `<key>.failed.yaml` and print violations (exit 1); `output_fingerprint` = SHA-256 of the written text. Print dropped items and the summary line (calls, retries, tokens, duration, profile fingerprint, output fingerprint) on every outcome. Append one `GenerationLogEntry` in a `finally` block; scrub errors with `qa_agent.failures.redact(..., secrets=[settings.api_key])`. Make T061 and T062 pass.
- [X] T076 [US3] Run `uv run pytest` and `uv run pyright`; confirm the `briefings` no-framework-imports test (T010) still passes now that `profile.py`, `semantic.py` and `merge.py` exist.
- [X] T077 [US3] (live, offline step) Run `uv run python -m briefing_generator.cli profile orcamentos-aeb-csv | tail -1` twice and confirm the same fingerprint (SC-007). Check the profile against research R6/R7 planning evidence: 4 FKs of `tb_orcamentos` (`fk_acao`, `fk_programa`, `fk_unidade`, `fk_ano`) with coverage 1.0, `tb_orcamentos` `same_as` candidate of `tb_geral`, `empenhado ≥ liquidado`, `liquidado ≥ pago`, `dotacao_atual ≥ pago` in all 438 rows, `dotacao_atual ≥ empenhado` failing in 8, `dotacao_atual ≥ liquidado` failing in 5, `pago = 0` in 36, `metadados.csv` as a hint. Fix the profiler (not the expectation) for any mismatch.
- [X] T078 [US3] (live) Run `uv run python -m briefing_generator.cli generate orcamentos-aeb-csv --seed 1 --model Qwen/Qwen3-8B-AWQ --base-url http://localhost:8000/v1 --api-key x`, then `uv run python -m briefings.cli validate data/briefings_generated/orcamentos-aeb-csv.yaml` and `tail -1 data/logs/briefing_generations.jsonl`. Expect exit 0, 0 violations with **no manual edit** (SC-004), 7 model calls without retries (plan Performance Goals), the log line with calls, retries, tokens, dropped items and both fingerprints. If it fails, fix the generator code (merge, drops, prompt as a new `generate_v2.md` only if needed) and rerun; never edit the output file.
- [X] T079 [US3] (live) Protection check from quickstart §4: set `reviewed_by: someone` in `data/briefings_generated/orcamentos-aeb-csv.yaml`, rerun `generate` (expect exit 3, no model call, file unchanged, log `skipped_reviewed`), then rerun with `--force` (expect a printed diff and the file replaced). Restore the unreviewed state.

**Checkpoint**: US3 complete. A dataset gets a validated briefing from one command.

---

## Phase 6: User Story 4 - Measure how good generated briefings are (Priority: P3)

**Goal**: Report run-to-run variation of the generator, test-set accuracy of the generated
briefing against the manual one, and a VALID-style review.

**Independent Test**: `specs/011-structured-briefings/results.md` contains the seed-variation
table, the accuracy gap on both test sets under the same model, prompt and renderer, and the
field-level review.

**Depends on**: US2 (settings, run records, FR-016 renderer choice) and US3 (generator).

- [X] T080 [US4] (live) Generate with seeds 1, 2 and 3 (FR-030, R10): `for s in 1 2 3; do uv run python -m briefing_generator.cli generate orcamentos-aeb-csv --seed $s --output-root specs/011-structured-briefings/generated/seed$s --model Qwen/Qwen3-8B-AWQ --base-url http://localhost:8000/v1 --api-key x; done`. Confirm each exits 0 and validates; record the three log entries (fingerprints, calls, retries, tokens). Seed 1 is the accuracy run **by rule, chosen before scoring**.
- [X] T081 [US4] Extend `specs/011-structured-briefings/analyze_runs.py` with `--generated`: load the three seed outputs and print, for ai_context synonyms, field synonyms, value synonyms, question terms, ambiguities and `cannot_answer` items, which appear in 3/3, 2/3 and 1/3 runs (after `normalize`), plus each output's size in characters and tokens and the dropped items from the log.
- [X] T082 [US4] (live) Pick the renderer: the FR-016 winner from T055; if Markdown stayed the default, use the better structured renderer from T054 so manual and generated are compared on the **same** structured renderer. Run `python -m testset_runner.cli run --testset data/testsets/orcamentos-aeb-csv.json --model Qwen/Qwen3-8B-AWQ --base-url http://localhost:8000/v1 --api-key x --max-attempts 3 --briefing-source structured --briefing-root specs/011-structured-briefings/generated/seed1 --briefing-renderer <renderer>` and the matching `run-conversations` on `data/testsets/conversations/orcamentos-aeb-csv-conversations.json`. Record both run ids and `compare` each with the manual structured run of the same renderer from T051.
- [X] T083 [US4] Write the VALID-style review (FR-031, market survey `evidence/pesquisa-mercado-privado.md`) of `generated/seed1/orcamentos-aeb-csv.yaml` against `data/briefings/orcamentos-aeb-csv.yaml`, field by field: synonyms and question terms recovered or missed, value synonyms found (e.g. `AEB` for "Agência Espacial Brasileira", `MCT`/`MCTI`), coverage limits found (`cannot_answer`), relationships and `same_as`, quality notes, and **every unsupported or wrong statement** with its YAML location. Also note whether ambiguities were recorded instead of guesses (US3-10).
- [X] T084 [US4] Write the US4 part of `specs/011-structured-briefings/results.md`: the seed-variation table from T081, the generation log summary per seed, accuracy of manual vs generated (seed 1) on both sets with the same model, prompt and renderer, the gap in percentage points and whether SC-005 (≤ 10 pp on the standalone set, i.e. ≥ about 82% against 92.0%) is met, the explanation of the gap linked to the T083 review, the failing questions that differ between the two runs, and SC-004, SC-006, SC-007 and SC-008 each reported as met / not met with evidence.

**Checkpoint**: All user stories complete and measured.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Final checks, documentation and traceability.

- [X] T085 [P] Review docstrings in `src/briefings/*.py` and `src/briefing_generator/*.py` (Principle III): each module states its role and what it never does (no model call in `briefings`; model never writes profiled values or YAML); public functions document their errors.
- [X] T086 [P] Traceability check (SC-006): pick one standalone run from T051 and one from T082, and confirm from the run file and `data/logs/qa_agent_runs.jsonl` that each answer has source, renderer, root and fingerprint, and that the generated briefing's `provenance.profile_fingerprint` and the generation log entry for seed 1 match. Note the result in results.md.
- [X] T087 Run the full `specs/011-structured-briefings/quickstart.md` top to bottom (§1–§5), including the §2 negative check (`row_count: 437` and an `"AEB"` key in a copy → two violations, exit 1), and fix any command or expectation that drifted.
- [X] T088 Final gate: `uv run pytest` and `uv run pyright` green; `git status` shows no stray copies in `data/briefings/` and no `*.failed.yaml` committed by mistake; `data/logs/` changes follow the repository's existing convention for log files.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies. T003 must finish before any test that reads the Markdown briefing.
- **Foundational (Phase 2)**: depends on Setup. Blocks all user stories.
- **US1 (Phase 3)**: depends on Foundational.
- **US2 (Phase 4)**: depends on Foundational and on US1 T027–T028 (AEB YAML). Its code tasks (T037–T048) can start right after Foundational; only T038 (goldens), T034 and the live tasks T051+ need the AEB YAML.
- **US3 (Phase 5)**: depends on Foundational and US1's `validate` (T022–T025). Can run in parallel with US2.
- **US4 (Phase 6)**: depends on US2 (T055 renderer decision) and US3 (T078).
- **Polish (Phase 7)**: after all stories.

### User Story Dependencies

- **US1 (P1)**: no story dependency. MVP.
- **US2 (P1)**: needs the US1 AEB briefing as input.
- **US3 (P2)**: needs the US1 validator; independent of US2.
- **US4 (P3)**: needs US2 and US3.

### Within Each Story

- Tests first, confirmed failing, then implementation.
- `schema.py` T011 → T012 → T013 (same file); `validator.py` T022 → T023 → T024 → T025; `profile.py` T063 → T064 → T065 → T066 → T067.
- Models (T042, T045) before the code that sets them (T044, T046, T047).
- Live tasks only after the offline suite is green (T049, T076).

### Parallel Opportunities

- Setup: T002, T004, T005 in parallel (T001 and T003 touch shared files).
- Foundational tests T006–T010 in parallel; T015, T016, T017 in parallel once T011–T014 are done.
- US1 tests T018–T021 in parallel; T029 in parallel with T026–T028.
- US2 tests T030–T036 in parallel; T037, T039, T045, T048 in parallel.
- US3 tests T056–T062 in parallel; T068, T070, T071, T072, T074 in parallel.
- US2 and US3 can proceed in parallel after US1's validator and AEB YAML exist.

---

## Parallel Example: User Story 1

```bash
# Tests together:
Task: "Write the 12 violation-kind tests in tests/contract/briefings/test_validator.py"   # T018 + T019 share the file: one agent
Task: "Write tests/contract/briefings/test_validate_cli.py"                              # T020
Task: "Write tests/contract/briefings/test_aeb_briefing.py"                              # T021

# While the validator is implemented (T022–T026), in parallel:
Task: "Write specs/011-structured-briefings/conversion-facts.md"                         # T029
```

## Parallel Example: User Story 3

```bash
Task: "Write tests/unit/briefings/test_profile.py"                     # T056 + T057
Task: "Write tests/unit/briefings/test_merge.py"                       # T059
Task: "Write tests/contract/briefing_generator/test_generate.py"       # T061
Task: "Write tests/contract/briefing_generator/test_write_policy.py"   # T062

Task: "Implement src/briefings/semantic.py"                            # T068
Task: "Implement src/briefing_generator/settings.py"                   # T070
Task: "Write src/briefing_generator/prompts/generate_v1.md"            # T071
Task: "Implement src/briefing_generator/prompt_loader.py"              # T072
Task: "Implement src/briefing_generator/log.py"                        # T074
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup (including the Markdown move, T003).
2. Phase 2 Foundational.
3. Phase 3 US1: validator, CLI, AEB YAML with 0 violations, conversion-facts.md.
4. **STOP and VALIDATE**: `python -m briefings.cli validate data/briefings/orcamentos-aeb-csv.yaml` → 0 violations; the violation suite is green.

### Incremental Delivery

1. Setup + Foundational → schema ready.
2. US1 → checked structured briefing (MVP).
3. US2 → agent can use it; three-configuration evaluation; FR-016 default decision.
4. US3 → generator for new datasets (offline-tested, then live on AEB).
5. US4 → seed variation, accuracy gap, VALID review in results.md.

### Parallel Team Strategy

After US1: one developer on US2 (wiring + live evaluation), one on US3 (profiler, merge,
generator). US4 starts when both are done.

---

## Notes

- [P] tasks = different files, no dependencies on incomplete tasks.
- Never fix data files or expectations to make code pass: fix the YAML only in T028 (manual conversion), and the code everywhere else.
- Prompts are versioned artifacts: `generate_v1.md` is never edited after its first live run; the agent's `system_v*` prompts are not touched by this feature.
- Live runs are not part of CI; record every run id in results.md.
- Commit after each task or logical group.
