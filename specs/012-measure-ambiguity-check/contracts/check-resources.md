# Contract: Check Resources

There are three files, each with a fixed owner. The schemas and the full contents for
this dataset are in [data-model.md](../data-model.md#resource-files).

| File | Owner | Selected by | A change is |
|---|---|---|---|
| `data/briefings/<key>.ambiguity.json` | the dataset (Principle V) | the selected `dataset_key` | an edit, like the briefing |
| `src/qa_agent/ambiguity_resources/words_<name>.json` | the language | `AmbiguityCheckConfig.words` (`pt_v1`) | a new file |
| `src/qa_agent/ambiguity_resources/check_prompts_<name>.json` | the check mechanism | `AmbiguityCheckConfig.prompts` (`v1`) | a new file |

## Loading

- `FileCheckVocabularySource(briefings_root).get(key) -> CheckVocabulary` raises
  `CheckVocabularyNotFoundError(key)` if the file is missing. A validation error
  propagates as is. Inside `run_check`, both become `check_failed`.
- `load_words(name)` and `load_check_prompts(name)` are `functools.cache`d and read
  through `importlib.resources`, like `load_stopwords`. `AmbiguityCheckConfig` validates
  the names on construction, so an unknown name fails at startup, not mid-run.
- `pyproject.toml` package-data adds `qa_agent = ["prompts/*.md",
  "ambiguity_resources/*.json"]`.

## Rendering

`render_check_calls(prompts, vocabulary, briefing) -> (MeasureCall, ReferenceCall)`. Each
call holds its system text, its tool name and description, and its output model built
with `pydantic.create_model` from the rendered field descriptions.

- Slot syntax is a literal `{name}`. Substitution is plain string replacement of each slot
  that `vocabulary.prompt_slots` provides, plus `measure_section`. Any `{identifier}`
  left after substitution is an error: `check_failed` at run time, and a unit test
  failure for the shipped files.
- `measure_section` is cut from the briefing with the frozen regex, parameterized by the
  heading:

  ```text
  ## <heading>\n(.*?)(?=\n## )
  ```

  It uses DOTALL and keeps the first match. No match is an error.

## Byte-parity with the frozen prototype (the evidence gate)

`tests/fixtures/qa_agent/frozen_check_v3.json` holds, copied from `evidence/frozen_rule_v2.py`
and computed against the current briefing:
- `SYS1` and `SYS2`;
- the tool names and descriptions;
- `MeasureReading.model_json_schema()` and `ReferenceReading.model_json_schema()`;
- `AMBIG`, `NOUNS`, `DEMONST` and `INDEF`;
- `FIELDS`.

`tests/unit/qa_agent/test_ambiguity_resources.py` asserts, for `prompts=v1`, `words=pt_v1`
and the real `orcamentos-aeb-csv` sidecar and briefing:
1. Both rendered system texts equal `SYS1` and `SYS2`.
2. Each rendered output model's `model_json_schema()` equals the frozen schema:
   properties, descriptions, types, `required` and the `medida` enum.
3. The normalized ambiguous wordings equal `AMBIG`. The normalized noun union equals
   `NOUNS`. The words equal `DEMONST` and `INDEF`. The entity field names equal `FIELDS`.

If the briefing's measure section is edited, test 1 fails. That is intended: the evidence
was gathered with that section. Refresh the fixture deliberately, and record the reason
in the feature's results.

## Rules the shipped files must satisfy (unit tests)

- Every slot used in `check_prompts_v1.json` is provided by the `orcamentos-aeb-csv`
  sidecar.
- No reply template in `words_pt_v1.json` contains a digit.
- The reply templates use only `{measures}` (ask_measure) and `{labels}` (ask_entity).
- The generic files contain no dataset fact: no column name from any fixture dataset and
  no "AEB"/"MCTIC". This test is a guard, not a proof.
