# Contract: Briefing generation command

**Covers**: FR-017–FR-029, US3 scenarios 1–10, SC-004, SC-007, SC-008. **Model**: [data-model.md §3–5, §8](../data-model.md#3-dataset-profile-briefingsprofilepy).

## Commands

```text
python -m briefing_generator.cli generate <dataset_key>
    [--model NAME] [--base-url URL] [--api-key KEY]       # else BRIEFING_GEN_* env vars
    [--prompt-version generate_v1] [--seed N] [--temperature T]
    [--max-output-retries N] [--output-root data/briefings_generated]
    [--datasets-root data/datasets] [--force]

python -m briefing_generator.cli profile <dataset_key> [--datasets-root …]
    # prints the profile JSON and its fingerprint; no model call (debug + SC-007 check)
```

`--api-key` follows the existing CLIs (flag or env). It is never written to the log, the
provenance or any output.

## Exit codes and outputs

| Situation | Exit | Files | Log `validation_result` |
|---|---|---|---|
| Valid briefing, target absent | 0 | `<out>/<key>.yaml` written | `ok` |
| Valid briefing, target exists unreviewed (or `--force`) | 0 | replaced; unified diff printed to stdout | `ok` |
| Target exists with `reviewed_by` set, no `--force` | 3 | none; no model call | `skipped_reviewed` |
| Violations after merge | 1 | `<out>/<key>.failed.yaml` written; target untouched; violations printed | `violations` |
| Output retries exhausted | 1 | none | `model_output_invalid` |
| Endpoint unreachable | 1 | none | `model_unreachable` |
| Unknown dataset key / unreadable data | 2 | none | `error` |

On every outcome the command prints the dropped items (`dropped <kind> at <location>: <reason>`)
and a summary line: calls, retries, tokens, duration, profile fingerprint, output fingerprint.
One `GenerationLogEntry` is appended in all cases (FR-029).

## Pipeline guarantees

1. **Profiled fields come from code** (US3-1, SC-008). In the written briefing, every `PROFILED`
   path equals the profile's value. The semantic output models have no `PROFILED` path (schema
   test), and the merge test feeds a scripted output and checks every profiled path.
2. **Drops, not failures** (US3-2). A semantic item that references a missing column, dataset,
   relationship, anomaly or stored value, or a non-numeric/non-temporal field, is dropped and
   listed. The rest is kept.
3. **Retries** (US3-3). An output failing the semantic model's validation is retried with the
   error fed back, up to `max_output_retries` per call. Each retry is counted per call and in
   total.
4. **Never usable when invalid** (US3-4, FR-026). See the table above.
5. **Reviewed files are protected** (US3-5) and **replacements are diffed** (US3-6).
6. **Hints are labelled** (US3-7). Metadata files appear in the prompt inside a block titled as
   source text that may be wrong (wording fixed in `generate_v1.md`), never merged into the
   profile.
7. **Splitting** (US3-8). One dataset-level call plus one call per data file, and field groups
   when a file's slice exceeds `max_profile_chars_per_call`. Each call receives only its slice
   (tested by capturing prompts with `FunctionModel`).
8. **Empty semantics** (edge case). An empty or near-empty model output still yields a briefing
   assembled from the profile. Missing required semantic fields (`title`, `description`,
   `grain`) make it fail validation of the semantic model, so it is retried. If it is still
   empty, the result is `model_output_invalid`.
9. **Ambiguity over guessing** (US3-10). The prompt asks for it, and the result is checked in
   the US4 review (it is model behavior, not something code can guarantee).
10. **Determinism of everything but the model**. The same data and settings give the same profile
    fingerprint (SC-007). With a scripted model, the same output gives byte-identical YAML apart
    from `provenance.profiled_at`.

## Prompt file

`src/briefing_generator/prompts/generate_v1.md`, in Portuguese. It has two sections, delimited by
`<!-- dataset -->` and `<!-- file -->`, each with a `{profile}` placeholder (plus `{hints}`, and
`{samples}` for files). A new wording is a new file (`generate_v2.md`), never an edit
(Engineering Principle 8). Versions are discovered from file names as in `qa_agent.prompt_loader`.

## Test map (all offline, FR-032)

| Area | Test module |
|---|---|
| Profiler: dialect/encoding, PK, FK (surrogate-id fixture), value list ≤/> threshold, `same_as`, ordering relations, fingerprint stability | `tests/unit/briefings/test_profile.py` |
| Merge: profiled values preserved, drops listed, quality fact + note, synonym conflict drop | `tests/unit/briefings/test_merge.py` |
| Model step: retry path, call split and slices, usage counting | `tests/contract/briefing_generator/test_generate.py` (FunctionModel) |
| Write policy, diff, failed draft, log entry on every outcome | `tests/contract/briefing_generator/test_write_policy.py` |
| Classification invariants | `tests/unit/briefings/test_schema_classification.py` |
