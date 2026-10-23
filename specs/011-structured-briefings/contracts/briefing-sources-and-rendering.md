# Contract: Briefing sources, renderers and run records

**Covers**: FR-007–FR-011, FR-013, US2 scenarios 1–5, SC-006. **Model**: [data-model.md §6–7](../data-model.md#6-briefing-selection-and-rendering).

## Settings

| Setting | Env var | CLI flag (`testset_runner run`, `run-conversations`, `web_ui`) | Default |
|---|---|---|---|
| `source` | `QA_BRIEFING_SOURCE` | `--briefing-source {markdown,structured}` | `markdown` (until FR-016 decides) |
| `root` | `QA_BRIEFING_ROOT` | `--briefing-root PATH` | `data/briefings_markdown` (until FR-016 decides) |
| `renderer` | `QA_BRIEFING_RENDERER` | `--briefing-renderer {yaml,markdown}` | `yaml` |

A flag overrides the env var, and the env var overrides the default (same precedence as
`--prompt-version`). Unknown values fail at startup, before any question is asked.

## Sources (`dataset_selector.briefing`)

`BriefingSource` protocol unchanged: `list_keys() -> list[str]`, `get(key) -> str`.

| Behavior | `FileBriefingSource(root)` | `StructuredBriefingSource(root, renderer)` |
|---|---|---|
| `list_keys()` | stems of `*.md` | stems of `*.yaml`/`*.yml`, excluding `*.failed.yaml` |
| `get(key)` text | file text, verbatim | `renderer.render(load_briefing(path))` |
| `<key>.md` and `<key>.yaml` both in root | `BriefingConflictError` | `BriefingConflictError` |
| missing key | `BriefingNotFoundError` | `BriefingNotFoundError` |
| schema error | n/a | `BriefingSchemaError` (file + path) |

A conflict error, like a schema error, surfaces as a dataset-selection failure of the question,
with `FailureDetail.type` set to the error class. It never falls back to the other file.

## Renderers (`briefings.render`)

| Renderer | Output |
|---|---|
| `YamlRenderer` | `to_yaml(briefing, include_provenance=False)`: canonical key order, `allow_unicode`, no comments, no flow style, no line wrapping. Byte-identical across calls and processes. |
| `MarkdownRenderer` | Portuguese sections in this order: `# Estrutura do dataset: <name>`, `## Resumo` (title, description, grain, period, entities), `## Arquivos` (source, role, row count, csv settings; `same_as` noted), `## Dicionário de campos` (one table per dataset with fields: Campo, Tipo, Significado, Unidade, Sinônimos, Valores e termos), `## Qual medida a pergunta pede` (question_terms table, then ambiguities), `## Relacionamentos`, `## Cobertura e limitações` (answers, cannot_answer), `## Qualidade dos dados`. Empty sections are omitted. |

Both omit `provenance`. Golden tests: `tests/fixtures/briefings/golden/orcamentos-aeb-csv.{yaml,md}.txt`.
Regenerating them is an explicit, reviewed step: the test prints the diff and fails.

## Fingerprint and records

- `QuestionAnsweringResult.briefing_fingerprint = sha256(rendered text)`. With the Markdown
  source this equals today's value for the same file (US2 scenario 4, contract test that pins
  the current fingerprint of the moved file).
- `AgentRunLogEntry.briefing = BriefingRecord(source, renderer, root, fingerprint)` on every
  answer after a successful selection. It is `None` when selection failed.
- `TestRun.briefing` and `ConversationRun.briefing` = the answerer's `BriefingConfig`.
  `ConversationRun.briefing_fingerprints` = sorted distinct fingerprints (as `TestRun`).
- `testset_runner compare A B` prints for each run
  `briefing: source=<…> renderer=<…> root=<…>` (or `not recorded`), the fingerprint line as
  today, and `Briefing configuration differs: yes|no`. A difference is informational and never
  makes runs incompatible.
- `run`/`run-conversations` reports print a `Briefing: source=… renderer=… root=…` line.

## Test map

| Scenario | Test |
|---|---|
| US2-1 yaml in prompt + logged | `tests/contract/qa_agent/test_briefing_config.py::test_structured_yaml_briefing_reaches_prompt_and_log` (FunctionModel captures instructions) |
| US2-2 markdown renderer | golden test + same contract test with `renderer="markdown"` |
| US2-3 conflict | `tests/unit/dataset_selector/test_briefing_conflict.py` (both sources) |
| US2-4 markdown unchanged | `test_markdown_source_fingerprint_unchanged` |
| US2-5 comparison shows config | `tests/unit/testset_runner/test_comparator.py` (+ cases) |
