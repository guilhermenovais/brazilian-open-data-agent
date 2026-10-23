# Implementation Plan: Structured YAML Briefings and LLM-Assisted Briefing Generation

**Branch**: `011-structured-briefings` | **Date**: 2026-10-23 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/011-structured-briefings/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

The only briefing today is 10.9k characters of hand-written Markdown. It took the standalone
test set from 68.7% to 92.0%, but nothing checks it against the data and it cannot be produced
for the other 19k datasets of the portal. This feature does four things:

1. **Schema + validator (US1)**: a new framework-free package, `src/briefings/`, defines the
   briefing as typed pydantic models with Ossie key names. Every leaf is marked `PROFILED` or
   `SEMANTIC` in the schema itself. A validator reads each source CSV with the briefing's
   declared dialect and reports every violation at once: 12 typed kinds, each with a location
   and expected/actual values. The AEB Markdown briefing is converted by hand to
   `data/briefings/orcamentos-aeb-csv.yaml`, with a fact-by-fact checklist. `MCT`/`MCTI` are
   kept as former names of the ministry, with cited sources (research R12).
2. **Sources, renderers, records (US2)**: `StructuredBriefingSource` implements the existing
   `BriefingSource` protocol. Typed `BriefingSettings` (source, root, renderer) select it.
   `YamlRenderer` and `MarkdownRenderer` turn a briefing into prompt text, and the fingerprint
   stays SHA-256 of that text. The Markdown file moves to `data/briefings_markdown/`, byte for
   byte, so the two formats never share a root. The run log, `TestRun`, `ConversationRun` and
   `compare` record and show the briefing configuration. The test sets run in three
   configurations, and FR-016's rule picks the default.
3. **Generator (US3)**: a deterministic profiler covers dialect, encoding, types, value lists,
   keys, FKs, `same_as`, ordering anomalies and a fingerprint. Its FK rule picks the
   highest-coverage parent key, because the planning prototype found 31 naive FK candidates on
   AEB where the real answer is 4 (research R7). The model step is pydantic-ai structured
   output, split into a dataset-level call and per-file calls, with output retries. A pure merge
   drops unsupported items and builds quality statements from code-made facts plus model notes.
   The briefing is then validated, written only if clean, and logged as JSONL.
4. **Evaluation (US4)**: generation with seeds 1–3. vLLM is deterministic at seed 0, so
   variation must be induced and recorded (research R10). Then test-set runs with the seed-1
   output, chosen before scoring, and a VALID-style review in `results.md`.

## Technical Context

**Language/Version**: Python 3.11+ (venv 3.12)

**Primary Dependencies**: `pydantic` 2.13, `pydantic-settings`, `pydantic-ai` 2.45 (structured
output, `output_retries`, `usage()`, `FunctionModel` for tests), `pandas` 3.0, and **`pyyaml`
≥ 6**, newly declared as a direct dependency (FR-011; 6.0.3 already locked). Standard library
`csv.Sniffer`, `hashlib`, `difflib`. No other new dependency.

**Storage**: Files only. Briefing roots are `data/briefings/` (structured),
`data/briefings_markdown/` (moved Markdown) and `data/briefings_generated/`. Failed drafts are
`<key>.failed.yaml`. The generation log is `data/logs/briefing_generations.jsonl`. Run files in
`data/testset_runs/` and `data/conversation_runs/` gain optional briefing fields, and
`data/logs/qa_agent_runs.jsonl` entries gain `briefing`. Evidence lives in
`specs/011-structured-briefings/evidence/`.

**Testing**: pytest + pyright (existing CI), all offline. Covered: one fixture test per
violation kind; profiler unit tests, including a surrogate-id FK fixture and fingerprint
stability; merge tests proving profiled values never come from the model; `FunctionModel`
scripts for retries and call splitting; golden renderings of the AEB briefing; loader
conflict and schema-error tests; a contract test that the AEB YAML validates against the real
dataset. Existing tests pass unedited, except fixtures that hard-code the briefings root
default.

**Target Platform**: Linux, local processes (`testset_runner.cli`, `web_ui.cli`, the new
`briefings.cli` and `briefing_generator.cli`). Live steps run against local vLLM
`Qwen/Qwen3-8B-AWQ` (40,960-token context, thinking off, xgrammar without whitespace).

**Project Type**: Single-project Python library + CLIs (`src/` layout).

**Performance Goals**: Validation and profiling of AEB (7 files, at most 438 rows) in well
under a second. Generation for AEB in 7 model calls without retries. Profiling is linear in
cells, plus FK checks bounded by (columns × key candidates) set-subset tests.

**Constraints**:
- `briefings` never imports `pydantic_ai`, `qa_agent` or `dataset_selector`.
- The model never writes YAML or profiled values.
- Credentials come from env/flags and are never logged.
- `FileBriefingSource` behavior is unchanged on non-conflicting roots.
- The Markdown default stays until FR-016 is evaluated.
- The prompt versions (`system_v2`/`system_v3`) stay unchanged across all evaluation runs.
- Only CSV datasets are in scope.

**Scale/Scope**:
- New packages `src/briefings/` (about 7 modules) and `src/briefing_generator/` (about 5
  modules + prompt).
- Edits to `dataset_selector/{briefing,exceptions}.py`,
  `qa_agent/{settings,models,capabilities,answerer}.py`,
  `testset_runner/{models,conversation_models,runner,conversation_runner,comparator,cli}.py`,
  `web_ui/cli.py` and `pyproject.toml`.
- Three data moves/additions, about 10 new test modules and fixture datasets.
- Feature-local `analyze_runs.py`, `conversion-facts.md` and `results.md`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment |
|-----------|------------|
| I. Reproducibility | Every comparison is a recorded run. Runs now carry source/renderer/root and the fingerprint (FR-010). Generation runs are logged with profile/output fingerprints, model, prompt version and seed. Seeds make the 3-run variation reproducible (R10). Sizes and rates in results.md come from `analyze_runs.py` over run files. **Pass.** |
| II. Evidence Before Implementation | The spec's Evidence section cites the 68.7%→92.0% runs and the format and market studies, now versioned in `evidence/`. The planning prototype measured the FK false-positive problem and confirmed the AEB facts (R6, R7). The default switch is conditional on measured results (FR-016). **Pass.** |
| III. Documentation | research.md records 14 decisions with rejected alternatives. The contracts carry test maps. `conversion-facts.md` documents SC-001's fact mapping and the MCT/MCTI sources. results.md is a deliverable. **Pass**, carried into tasks. |
| IV. Tests Document Behavior | One named test per violation kind. Merge tests are named after US3 scenarios. Golden renderings make the prompt text reviewable. **Pass.** |
| V. Mechanism vs Domain Knowledge | Nothing about AEB lives in code. Metadata folder names, thresholds and sample sizes are settings. FK detection uses coverage, not the `fk_`/`id_` naming of this dataset (R7). Renderer section titles and anomaly fact sentences are Portuguese presentation, not dataset facts. **Pass.** |
| VI. Deterministic over Model Judgment | Code computes counts, types, ranges, keys, FKs, `same_as`, anomalies and quality fact text. The model only supplies semantics (FR-020), and the merge re-checks its references. **Pass.** |
| VII. Simplicity | One new direct dependency (already locked). Two renderers, because FR-009 requires two. No composite keys, no datatype-vs-data check, no Jinja, no ruamel. The conversation comparison stays a feature-local script, as in 009. **Pass.** |
| VIII. Security | The generator API key comes from env/flag only. It is absent from the log, the provenance and the outputs, and errors are scrubbed with the existing redaction. **Pass.** |
| IX. CI Gate | All new tests are offline and run in the existing pytest + pyright CI. Live runs stay outside CI, as in 004–010. **Pass.** |
| X. Usage as Research Data | The generation log (every run, including failures), the briefing record in the agent run log, and the run-file fields. **Pass.** |
| Eng. 1 Thin wiring | Logic is in `briefings` (no pydantic-ai). `briefing_generator` only wires the Agent, prompt, log and CLI. **Pass.** |
| Eng. 2 Interface before 2nd impl | `BriefingSource` gets its second implementation through the existing protocol. `BriefingRenderer` is introduced together with its two implementations. **Pass.** |
| Eng. 3 Polymorphic dispatch | Source and renderer are chosen once, by a small factory from settings, into protocol implementations. There is no format branching inside callers. **Pass.** |
| Eng. 4 DI over globals | `BriefingSettings` → answerer → selector/source. `GeneratorSettings` is injected into the generator. **Pass.** |
| Eng. 5 Validated boundaries | Briefing, profile, semantic output, report and log entry are all pydantic models. YAML enters only through `load_briefing`. **Pass.** |
| Eng. 6 Testable without a model | Profiler, validator, merge and renderers are pure. The model step is tested with `FunctionModel`. **Pass.** |
| Eng. 7 Typed settings | `BriefingSettings`, `ProfilerSettings` and `GeneratorSettings`, all recorded in runs or logs. **Pass.** |
| Eng. 8 Versioned prompts | `generate_v1.md` is versioned by file name. The schema has `version: "1"`. Briefings carry provenance. **Pass.** |
| Eng. 9 Native instrumentation | The generator Agent keeps pydantic-ai instrumentation. The JSONL log holds research fields that tracing does not (fingerprints, drops, validation result), mirroring the existing run log. **Pass.** |
| Eng. 10 Static typing | Full hints, pyright in CI. **Pass.** |

**Post-design re-check (after Phase 1)**: still **Pass** on all rows. Phase 1 made three choices
beyond the spec's wording, each in service of a spec requirement and each documented:
- `entity_not_stored` applies FR-005's "refers to something that exists" rule to
  `coverage.entities`;
- `provenance.generator_seed` is needed for FR-030 to be reproducible;
- the Markdown file moves to `data/briefings_markdown/`, as FR-013 requires.

No Complexity Tracking entry is needed.

## Project Structure

### Documentation (this feature)

```text
specs/011-structured-briefings/
├── plan.md                    # This file
├── research.md                # Phase 0: R1–R14
├── data-model.md              # Phase 1
├── quickstart.md              # Phase 1
├── contracts/
│   ├── validator.md                        # US1: loader + violation kinds
│   ├── briefing-sources-and-rendering.md   # US2: settings, sources, renderers, run records
│   └── generator-cli.md                    # US3: profile/generate commands, guarantees
├── evidence/                  # copied research inputs (spec Assumptions)
│   ├── pesquisa-mercado-privado.md
│   ├── formato-briefing-estruturado.md
│   └── orcamentos-aeb-csv.draft.yaml
├── checklists/requirements.md
├── conversion-facts.md        # implementation: Markdown fact → YAML location (SC-001)
├── analyze_runs.py            # implementation: rates, sizes (/tokenize), config, seed variation
├── generated/seed{1,2,3}/     # implementation: US4 generation outputs
├── results.md                 # implementation: US2 + US4 evaluation record
└── tasks.md                   # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
src/
├── briefings/                  # NEW, framework-free (no pydantic_ai/qa_agent/dataset_selector)
│   ├── __init__.py
│   ├── schema.py               # Briefing models, PROFILED/SEMANTIC markers, field_origins()
│   ├── loader.py               # load_briefing(), BriefingSchemaError, UnknownSchemaVersionError
│   ├── serialize.py            # to_yaml() canonical serializer
│   ├── tables.py               # read_source(path, csv) + column helpers shared by validator/profiler
│   ├── validator.py            # validate() → ValidationReport
│   ├── render.py               # BriefingRenderer, YamlRenderer, MarkdownRenderer
│   ├── profile.py              # profile_dataset(), ProfilerSettings, DatasetProfile, anomalies
│   ├── semantic.py             # model output models (no PROFILED paths)
│   ├── merge.py                # merge() → MergeResult (drops, quality facts)
│   └── cli.py                  # `validate` subcommand
├── briefing_generator/         # NEW, pydantic-ai wiring
│   ├── __init__.py             # GENERATOR_VERSION
│   ├── settings.py             # GeneratorSettings (BRIEFING_GEN_)
│   ├── inference.py            # build agents, split calls, count retries/usage
│   ├── prompt_loader.py        # generate_v<N>.md discovery + section split
│   ├── prompts/generate_v1.md
│   ├── log.py                  # GenerationLogEntry, JsonlGenerationLogger
│   └── cli.py                  # `profile`, `generate`
├── dataset_selector/
│   ├── briefing.py             # + StructuredBriefingSource, conflict check in both sources
│   └── exceptions.py           # + BriefingConflictError
├── qa_agent/
│   ├── settings.py             # + BriefingSettings; AgentSettings.briefing
│   ├── models.py               # + BriefingConfig, BriefingRecord; AgentRunLogEntry.briefing
│   ├── capabilities.py         # log BriefingRecord in _finalize
│   └── answerer.py             # build source from settings.briefing; briefing_config property
├── testset_runner/
│   ├── models.py, conversation_models.py   # + briefing fields
│   ├── runner.py, conversation_runner.py   # record config (+ fingerprints for conversations)
│   ├── comparator.py           # + briefing_a/b, briefing_config_differ
│   └── cli.py                  # --briefing-* flags; report/compare lines
└── web_ui/cli.py               # --briefing-* flags

data/
├── briefings/orcamentos-aeb-csv.yaml          # NEW (manual conversion)
├── briefings_markdown/orcamentos-aeb-csv.md   # MOVED (git mv, byte-identical)
└── briefings_generated/                       # NEW root

pyproject.toml                  # + pyyaml>=6; package data briefing_generator/prompts/*.md

tests/
├── fixtures/briefings/{datasets/{mini,semicolon_latin1,single_file,surrogate_ids}, golden/, briefings/}
├── unit/briefings/{test_schema_classification,test_loader,test_serialize,test_render,test_profile,test_merge}.py
├── contract/briefings/{test_validator,test_aeb_briefing}.py
├── unit/dataset_selector/test_briefing_conflict.py, test_structured_source.py
├── contract/qa_agent/test_briefing_config.py
├── contract/briefing_generator/{test_generate,test_write_policy}.py
└── unit/testset_runner/test_comparator.py, contract/testset_runner/* (+ briefing fields)
```

**Structure Decision**: Keep the single `src/` layout and add two packages. The split puts the
pure logic in `briefings` and the model wiring in `briefing_generator`, following Engineering
Principle 1, so the validator and profiler can be benchmarked and tested without any model in
the loop. `qa_agent.answerer.DEFAULT_BRIEFINGS_ROOT` is replaced by
`BriefingSettings.root`. The source types stay in `dataset_selector`, where the protocol is.

## Complexity Tracking

No Constitution Check violations. The table is intentionally empty.
