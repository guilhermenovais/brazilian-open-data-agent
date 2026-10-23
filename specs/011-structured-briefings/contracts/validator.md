# Contract: Briefing validator and loader

**Covers**: FR-005, FR-006, US1 scenarios 1–9, SC-001, SC-003. **Model**: [data-model.md §2](../data-model.md#2-validation-briefingsvalidatorpy).

## API (`briefings`)

```python
load_briefing(path: Path) -> Briefing
    # raises BriefingSchemaError(file, [(path, message), ...])  — YAML syntax or schema errors
    # raises UnknownSchemaVersionError(file, version, known)

validate(briefing: Briefing, dataset_root: Path) -> ValidationReport
    # never raises for content problems; all violations collected (SC-003)
```

Maintainer CLI: `python -m briefings.cli validate <briefing.yaml> [--datasets-root data/datasets]`.
It prints one line per violation (`<kind> at <location>: <message> (expected …, actual …)`).
Exit code 0 when the report is empty, 1 on violations, 2 on a load error.

## Violation kinds (one fixture test each, `tests/contract/briefings/test_validator.py`)

| Kind | FR-005 rule | Triggered when | `expected` / `actual` |
|---|---|---|---|
| `missing_source` | every `source` exists | `datasets[i].source` file absent | — / source |
| `unreadable_source` | (needed to check the others) | file exists but fails to parse with its `csv` settings | — / parser error |
| `unknown_dataset` | `same_as` target, relationship `from`/`to` exist | name not among `datasets[].name` | — / name |
| `unknown_column` | field, `primary_key`, relationship columns exist | column not in the CSV header | — / column |
| `unknown_field` | `question_terms.field` (and `period.field`) exists | bare name declared by no dataset | — / name |
| `value_not_stored` | `value_synonyms` keys are stored values | key ≠ any stored value (exact) | — / key |
| `non_numeric_measure` | `question_terms.field` is numeric | some resolution has a value that does not parse with `data_access.numeric` | — / field |
| `row_count_mismatch` | `row_count` matches | stated ≠ data rows | data / stated |
| `distinct_count_mismatch` | `distinct_count` matches | stated ≠ distinct non-missing values | data / stated |
| `period_mismatch` | `coverage.period` matches | `min` or `max` ≠ parsed data min/max | data / stated |
| `synonym_conflict` | no synonym on two fields | normalized synonym maps to two field names; message names both | both fields / synonym |
| `entity_not_stored` | (FR-005's "exists" rule applied to `coverage.entities`) | entity is no stored value of any field | — / entity |

## Guarantees

1. **All at once**: a briefing with N independent errors gives N violations in one report (a
   test with ≥ 4 different kinds in one file).
2. **Deterministic order**: violations follow briefing traversal order.
3. **Location**: every violation has a location that names list indexes *and* item names.
4. **Case/accents**: `value_synonyms` keys are not folded. A key differing only in case or
   accents → `value_not_stored`. Synonym conflicts *are* folded (`text_matching.normalize`).
5. **`same_as` datasets** with no `fields` are valid. Their relationship columns are checked
   against their CSV header. They declare their target's fields for `question_terms` /
   `period` resolution.
6. **Single-file datasets**: no relationships and no `same_as` is valid.
7. **CSV settings**: each source is read with its own `delimiter`/`quote`/`encoding`. A
   `;`/latin-1 fixture validates cleanly when declared correctly.
8. **Load errors** name the file and the path: YAML syntax → `line:col`, schema →
   `datasets[0].fields[3].datatype`. A wrong `version` → `UnknownSchemaVersionError` naming
   the version.
9. **The AEB briefing** `data/briefings/orcamentos-aeb-csv.yaml` validates against
   `data/datasets/orcamentos-aeb-csv` with 0 violations (contract test, runs in CI).

## Fixtures

`tests/fixtures/briefings/datasets/`:
- `mini/`: two files with an FK and a `same_as` pair; ints, decimals, a year column, a
  low-cardinality text column.
- `semicolon_latin1/`: a `;`-delimited Latin-1 file.
- `single_file/`: one CSV.

Each violation test copies a valid base briefing and changes **one** thing (arrange/act/assert,
test named after the kind).
