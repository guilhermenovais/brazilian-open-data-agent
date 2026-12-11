# Implementation Plan: Ambiguity Check Before Answering (Measure and Entity)

**Branch**: `012-measure-ambiguity-check` | **Date**: 2026-12-11 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/012-measure-ambiguity-check/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

`qwen3-8b-nothink` never asks which measure an ambiguous value question means, on either
path, whatever the prompt says (spec Evidence). The decision works only when it is taken
out of the agent loop. This plan ships the frozen prototype
(`evidence/frozen_rule_v3.py`) as product code, and makes the standalone path the same
code path as a first chat turn:

1. **An ambiguity check before the agent** (`qa_agent/ambiguity.py`, pure;
   `qa_agent/ambiguity_check.py`, pydantic-ai wiring).
   - It runs after dataset selection on both paths.
   - Two narrow structured calls with no tools: the **measure call** (011's call,
     unchanged) and the **reference call**. The reference call runs only if the measure
     call lets the turn through.
   - A fixed rule in plain Python decides: ask subject → ask measure → ask entity →
     answer. It is the v3 rule with the literal-presence guard, the indefinite and
     several-matches tests, the period filter and the fragment guard.
   - A clarifying reply is templated, has outcome `needs_clarification`, and makes no
     data query.
   - If the check fails, the turn goes on to the agent.

   See research R1–R8 and [contracts/ambiguity-check.md](./contracts/ambiguity-check.md).
2. **Domain knowledge stays in data** (Principle V).
   - The dataset declares its vocabulary in a sidecar file next to the briefing,
     `data/briefings/orcamentos-aeb-csv.ambiguity.json`: ambiguous wordings, measure
     names, checked entity fields with their nouns, the period field, and the
     dataset-specific fragments of the two calls' instructions.
   - The language's indefinites, demonstratives and reply templates go in a versioned
     word file, `words_pt_v1.json`.
   - The calls' generic instructions go in a versioned prompt file,
     `check_prompts_v1.json`.
   - A unit test pins the rendered instructions byte-for-byte to the frozen prototype's
     strings, so the evidence carries over.

   See research R3–R5 and [contracts/check-resources.md](./contracts/check-resources.md).
3. **One path, one prompt, one record.**
   - `answer_question` becomes "the first turn of a new chat". It shares selection,
     check, agent and finalization with `answer_turn`.
   - `AgentSettings` keeps a single `prompt_version`, default `v4`. Both CLIs' existing
     `--prompt-version` flags and env vars set it.
   - `AgentSettings.ambiguity_check` (on by default) has a `--no-ambiguity-check` flag on
     all three CLIs. Every run file records it.
   - Each usage-log line, answer result, `QuestionResult` and `TurnResult` carries the
     check's result. Each usage-log line also carries the prompt version actually used.

   See research R9–R11 and
   [contracts/paths-and-records.md](./contracts/paths-and-records.md).
4. **Hyphen-insensitive matching** in the shared `MatchRules` (FR-017). The new
   `TextMatchingConfig.join_hyphens` field defaults to on. Stored run files that lack it
   load as `false`. See research R12 and
   [contracts/hyphen-matching.md](./contracts/hyphen-matching.md).
5. **Test set edits** (FR-015): three first turns in the conversation set become scored
   `needs_clarification`, and descriptions are updated. The standalone sets don't change.
   See [data-model.md](./data-model.md).

Acceptance first runs a parity pre-check, which compares the product check's decisions
with the frozen prototype's. Then it takes a conversation pair and a standalone pair, each
with the check off and on: `qwen3-8b-nothink`, seed 0, prompt v4. They are judged by the
helper in [quickstart.md](./quickstart.md) (research R14).

## Technical Context

**Language/Version**: Python ≥ 3.11

**Primary Dependencies**: pydantic v2, pydantic-ai 2.45 (`Agent`, `ToolOutput`),
pydantic-settings, pandas (existing; nothing new)

**Storage**:
- JSON run files (`data/testset_runs/`, `data/conversation_runs/`) and the JSONL usage log
  (`data/logs/qa_agent_runs.jsonl`). They gain optional fields only.
- One new data file per dataset, next to its briefing.
- Two new versioned resource files in `src/qa_agent/ambiguity_resources/`.

**Testing**: pytest (unit and contract, no model in the loop; pydantic-ai `FunctionModel`
for the check calls), pyright. Live acceptance runs against local vLLM
(`qwen3-8b-nothink`, server default seed 0).

**Target Platform**: Linux / WSL2 dev machine, CI on GitHub Actions

**Project Type**: Single Python project (library + two CLIs + FastAPI web UI)

**Performance Goals**: One or two extra short calls per turn, with no tools and a small
instruction. That is far smaller than the agent loop (spec Assumptions). A clarifying turn
skips the agent loop, so it is faster than today.

**Constraints**:
- The rendered check instructions and schemas must reproduce the frozen prototype's
  (research R3). Any change to the rule or the reference call needs a fourth held-out set
  (spec Assumptions).
- Prompt files v1–v4, the grading rules and the standalone test sets stay byte-identical
  (FR-013, FR-015).
- Every stored run and log line still loads (SC-008).
- No dataset fact in code or generic prompt files (Principle V).

**Scale/Scope**:
- 2 new modules and 3 new resource files.
- About 12 source files touched: `capabilities`, `answerer`, `agent_factory`, `models`,
  `settings`, `prompt_loader` in qa_agent; `text_matching` in data_access; `models`,
  `conversation_models`, `runner`, `conversation_runner`, `comparator`, `cli` in
  testset_runner; `cli` in web_ui.
- 1 test set edited.
- 4 acceptance runs and 1 parity pre-check.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | How this plan meets it | Status |
|---|---|---|
| I. Reproducibility | Every run records whether the check was on, its resource versions, the prompt version, the text-matching config (with `join_hyphens`) and the test-set hash. Each turn records the check's readings and decision, so every ask can be re-derived from the run file. Acceptance is 4 recorded runs and a scripted helper. | ✅ |
| II. Evidence before implementation | The spec's Evidence cites the 011 failure run, 300 stored v2 answers, 5 failed prompt variants, and three frozen held-out sets with reproducible scripts in `evidence/`. | ✅ |
| III. Documentation | research.md records each decision and what was rejected. Docstrings that say "standalone uses v2" (`prompt_loader`, `answerer`, `capabilities`, both CLIs) are rewritten. Results go in `results.md`. | ✅ |
| IV. Tests document behavior | Rule tests are written as cases from the spec (US1, US3, US6, edge cases), one per behavior. Contract tests cover: templated reply with no agent call, failure falls through, path equality (SC-010) and old records load. | ✅ |
| V. Mechanism vs domain | Wordings, measure names, entity fields, nouns, the period field and the dataset fragments of the call instructions live in the dataset's sidecar file. Language words and reply templates live in a versioned word file. The code has no Portuguese word and no column name. | ✅ |
| VI. Deterministic over model judgment | The model only copies words out (measure words, references) and rates the context. The decision, literal-presence, name matching, period filter and replies are code. | ✅ |
| VII. Code quality / simplicity | No new package and no new protocol beyond the vocabulary source (one file reader, mirroring `BriefingSource`). The check reuses `MatchRules`, `Dataset.read`, `fit_history`'s output, `describe_failure` and `_finalize`. Collapsing the two prompt-version settings into one removes code. | ✅ |
| VIII. Security | No credential handling changes. The check's failures go through `describe_failure` with the same secret redaction. | ✅ |
| IX. CI gate | All new tests run in the existing CI job without a model. | ✅ |
| X. Usage as research data | Every turn's usage-log line carries the check result: decision, words found and counted, references with resolution, context flag and failure. It also carries the prompt version, now for standalone too. | ✅ |
| Eng. 1 Thin orchestration | `ambiguity.py` (rule, resolution, replies, resource loading) has no pydantic-ai import. Only `ambiguity_check.py` and `agent_factory.py` touch pydantic-ai. | ✅ |
| Eng. 5 Validated boundaries | The readings are pydantic models validated from the call's tool output. The check result and vocabulary are pydantic models. | ✅ |
| Eng. 7 Typed config | `AgentSettings.ambiguity_check: AmbiguityCheckConfig` (frozen, recorded). `TextMatchingConfig.join_hyphens`. | ✅ |
| Eng. 8 Versioned prompts | The check instructions are `check_prompts_v1.json` and the language words are `words_pt_v1.json`. Runs record both names, and a change is a new file. | ✅ |

**Post-design re-check (after Phase 1)**: still all ✅. One point to watch, not a
violation: the measure call's field descriptions contain two dataset fragments (the
longest-wording example and the subject parts). The design moves them into the sidecar as
named slots instead of leaving them in the generic prompt file (research R3).
Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/012-measure-ambiguity-check/
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R14
├── data-model.md        # Phase 1: new/changed models, resource files, test-set edits
├── quickstart.md        # Phase 1: CI gate, parity pre-check, 4 acceptance runs, web UI
├── contracts/
│   ├── ambiguity-check.md      # run order, rule, resolution, replies, failure
│   ├── check-resources.md      # sidecar vocabulary, word file, check prompt file
│   ├── paths-and-records.md    # one path, settings/CLI, result and run records
│   └── hyphen-matching.md      # FR-017 in MatchRules and record compatibility
├── evidence/            # frozen prototype and held-out sets (from /speckit-specify)
├── checklists/
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
src/qa_agent/
├── ambiguity.py               # NEW, framework-free: resources + loaders, period years,
│                              #   resolve_reference, decide, build_reply
├── ambiguity_check.py         # NEW, pydantic-ai wiring: render calls, run them, record
├── ambiguity_resources/
│   ├── check_prompts_v1.json  # NEW: generic call instructions with {slots}
│   └── words_pt_v1.json       # NEW: indefinites, demonstratives, reply templates
├── agent_factory.py           # + build_model() (extracted), build_check_agent()
├── capabilities.py            # answer_question = first turn; shared _answer():
│                              #   select → check → reply | _answer_with_selection
├── models.py                  # + MeasureReading/ReferenceReading/ReferenceResolution/
│                              #   AmbiguityCheckResult; QuestionAnsweringResult.ambiguity;
│                              #   AgentRunLogEntry.ambiguity, .prompt_version
├── settings.py                # one prompt_version (v4); + ambiguity_check config;
│                              #   conversation_prompt_version removed (env alias kept)
├── prompt_loader.py           # DEFAULT_PROMPT_VERSION = "v4"; docstring
└── answerer.py                # one prompt_version; + ambiguity_check kwarg/property;
                               #   builds FileCheckVocabularySource(briefings_root)

src/data_access/text_matching.py   # + TextMatchingConfig.join_hyphens; MatchRules uses it

src/testset_runner/
├── models.py                  # QuestionResult.ambiguity; TestRun.ambiguity_check;
│                              #   text_matching loader fills join_hyphens=false
├── conversation_models.py     # TurnResult.ambiguity; ConversationRun.ambiguity_check; same loader
├── runner.py                  # records ambiguity per question and the config per run
├── conversation_runner.py     # same per turn/run; default version from prompt_loader
├── comparator.py              # RunComparison.ambiguity_check_a/_b (information only)
└── cli.py                     # --no-ambiguity-check on run and run-conversations;
                               #   summary prints check on/off and asks per decision

src/web_ui/cli.py              # --no-ambiguity-check; --prompt-version now applies to chat

data/briefings/orcamentos-aeb-csv.ambiguity.json                    # NEW
data/testsets/conversations/orcamentos-aeb-csv-conversations.json   # FR-015 edits
pyproject.toml                 # package-data: qa_agent ambiguity_resources/*.json

tests/unit/qa_agent/test_ambiguity_rule.py        # NEW: decide/resolve cases from the spec
tests/unit/qa_agent/test_ambiguity_resources.py   # NEW: loaders; byte-parity with frozen
tests/unit/data_access/test_text_matching.py      # + hyphen cases
tests/unit/qa_agent/test_settings.py              # one version; check config; env aliases
tests/unit/testset_runner/test_cli.py             # --no-ambiguity-check; recorded
tests/unit/testset_runner/test_conversation_loader.py  # FR-015 expectations
tests/contract/qa_agent/test_ambiguity_check.py   # NEW: ask → no agent; failure → agent;
                                                  #   log record; check off
tests/contract/qa_agent/test_path_equality.py     # NEW: SC-010 over all 50 questions
tests/contract/qa_agent/test_standalone_unchanged.py  # docstring: now "first-turn" semantics
tests/contract/testset_runner/test_old_records_load.py # NEW or extended: SC-008
tests/fixtures/qa_agent/frozen_check_v3.json      # NEW: frozen instruction/schema strings
```

**Structure Decision**: This is the existing single-project layout. The check gets two
modules in `qa_agent`, the package that owns answering. They are split along Engineering
Principle 1: a pure rule module and a thin pydantic-ai module. Everything else lands in
modules that already own the concern.

## Complexity Tracking

No violations. Nothing to justify.
