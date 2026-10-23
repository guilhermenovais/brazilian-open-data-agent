# Quickstart: validating 011 Structured Briefings

**Plan**: [plan.md](./plan.md) · **Contracts**: [validator](./contracts/validator.md),
[sources & rendering](./contracts/briefing-sources-and-rendering.md),
[generator](./contracts/generator-cli.md)

## Prerequisites

```bash
uv sync --extra dev                    # pyyaml is now a direct dependency
# live steps only: Qwen/Qwen3-8B-AWQ, thinking off, with the xgrammar no-whitespace flag
# (research.md R9). The script serves it under the name `qwen3-8b-nothink`.
~/llm/run_qwen3_8b_nothink.sh --structured-outputs-config '{"backend": "xgrammar", "disable_any_whitespace": true}'
curl -s http://localhost:8000/v1/models   # expect "id":"qwen3-8b-nothink", "root":"Qwen/Qwen3-8B-AWQ"
export QA_AGENT_MODEL=qwen3-8b-nothink QA_AGENT_BASE_URL=http://localhost:8000/v1 QA_AGENT_API_KEY=EMPTY
export BRIEFING_GEN_MODEL_NAME=$QA_AGENT_MODEL BRIEFING_GEN_BASE_URL=$QA_AGENT_BASE_URL BRIEFING_GEN_API_KEY=EMPTY
```

## 1. Offline checks (CI)

```bash
uv run pytest            # all suites; no network
uv run pyright
```

Expected: green. The new suites cover every violation kind, the profiler, the merge, the
scripted generator, the golden renderings and the loader conflict (FR-032).

## 2. US1: the manual structured briefing is valid

```bash
uv run python -m briefings.cli validate data/briefings/orcamentos-aeb-csv.yaml
```

Expected: `0 violations`, exit 0 (SC-001). Then review `conversion-facts.md`: every Markdown
fact has a YAML location.

Negative check: in a copy, change `row_count: 438` to `437` and add the key `"AEB"` to
`value_synonyms`. Expect two violations in one report (`row_count_mismatch` with expected 438 /
actual 437, and `value_not_stored`) and exit 1.

## 3. US2: three briefing configurations, both test sets

Run each configuration once per test set (FR-014/FR-015), with the same model and the default
prompt versions:

```bash
for cfg in "markdown data/briefings_markdown yaml" \
           "structured data/briefings yaml" \
           "structured data/briefings markdown"; do
  set -- $cfg
  uv run python -m testset_runner.cli run --testset data/testsets/orcamentos-aeb-csv.json \
      --briefing-source $1 --briefing-root $2 --briefing-renderer $3
  uv run python -m testset_runner.cli run-conversations \
      --testset data/testsets/conversations/orcamentos-aeb-csv-conversations.json \
      --briefing-source $1 --briefing-root $2 --briefing-renderer $3
done
uv run python -m testset_runner.cli compare <markdown_run> <structured_yaml_run>
uv run python specs/011-structured-briefings/analyze_runs.py   # sizes (chars + /tokenize tokens), rates, config
```

Expected:
- each run report prints its `Briefing: source=… renderer=… root=…` line;
- `compare` prints `Briefing configuration differs: yes`;
- the Markdown run's briefing fingerprint equals the pre-feature fingerprint of
  `orcamentos-aeb-csv.md`.

Record the results in `results.md` and apply FR-016: margins of 2 questions on the standalone set
and 1 scored turn on the conversation set, stated as assumed.

Conflict check: `cp data/briefings_markdown/orcamentos-aeb-csv.md data/briefings/`, then ask one
question with `--briefing-root data/briefings`. Expect a `BriefingConflictError` failure. Remove
the copy afterwards.

## 4. US3: generate a briefing

```bash
uv run python -m briefing_generator.cli profile orcamentos-aeb-csv | tail -1   # fingerprint; run twice → same (SC-007)
uv run python -m briefing_generator.cli generate orcamentos-aeb-csv --seed 1
uv run python -m briefings.cli validate data/briefings_generated/orcamentos-aeb-csv.yaml
tail -1 data/logs/briefing_generations.jsonl
```

Expected: exit 0, `data/briefings_generated/orcamentos-aeb-csv.yaml` written with no manual edit
and 0 violations (SC-004). The relationships are the 4 FKs of `tb_orcamentos`, and
`tb_orcamentos.same_as: tb_geral`. The log line has calls, retries, tokens, dropped items and
both fingerprints.

Protection check: set `reviewed_by: someone` in the generated file and rerun. Expect exit 3, no
model call, and the file unchanged. With `--force`, it is replaced and a diff is printed.

## 5. US4: measure the generator

```bash
for s in 1 2 3; do
  uv run python -m briefing_generator.cli generate orcamentos-aeb-csv --seed $s \
      --output-root specs/011-structured-briefings/generated/seed$s
done
uv run python -m testset_runner.cli run --testset data/testsets/orcamentos-aeb-csv.json \
    --briefing-source structured --briefing-root specs/011-structured-briefings/generated/seed1 \
    --briefing-renderer <FR-016 winner>
uv run python -m testset_runner.cli run-conversations --testset … (same flags)
uv run python specs/011-structured-briefings/analyze_runs.py --generated
```

Expected:
- `results.md` reports the variation across seeds (terms present in 3/3, 2/3 and 1/3 runs);
- the accuracy gap against the manual briefing on the same renderer stays at or below 10 pp
  (SC-005), or the shortfall is explained;
- the VALID-style field review is filled in (FR-031).

Seed 1 is used for the accuracy run by rule, before scoring (research.md R10).
