"""validate: checks a loaded briefing against its dataset (011 FR-005, contracts/validator.md).

Never raises for content problems. Every source CSV is read once, with the briefing's own
`csv` settings, and every check runs; each problem becomes one typed `Violation`, so a
briefing with N independent errors gets N violations in one report (SC-003). Violations
follow the briefing's traversal order: coverage, datasets (and their fields), relationships,
question terms.

Rules the spec leaves open (research.md R5):

- References resolve against the **CSV header**, not the briefing's `fields`: a `same_as`
  dataset has no `fields`, yet its relationship columns are checked.
- `question_terms[].field` and `coverage.period.field` are bare field names. They resolve to
  every dataset that declares the field and whose CSV has the column; a `same_as` dataset
  declares its target's fields. A name no dataset declares is `unknown_field`.
- "Numeric" is `tables.is_numeric_column` (the query tools' parser).
- `value_synonyms` keys must equal a stored value exactly: no case or accent folding.
  Synonym conflicts *are* compared after `text_matching.normalize`.
- `row_count`, `distinct_count` and `primary_key` are optional and checked only when present.
"""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import pandas as pd
from pydantic import BaseModel

from briefings.schema import Briefing, DatasetEntry, Datatype, Field
from briefings.tables import (
    SourceReadError,
    column_values,
    distinct_non_missing,
    is_numeric_column,
    non_missing,
    parse_date,
    parse_timestamp,
    read_source,
)
from data_access.text_matching import normalize

ViolationKind = Literal[
    "missing_source",
    "unreadable_source",
    "unknown_dataset",
    "unknown_column",
    "unknown_field",
    "value_not_stored",
    "non_numeric_measure",
    "row_count_mismatch",
    "distinct_count_mismatch",
    "period_mismatch",
    "synonym_conflict",
    "entity_not_stored",
]


class Violation(BaseModel):
    """One way the briefing disagrees with its data.

    `expected` is what the data holds (e.g. `438`); `actual` is what the briefing states.
    """

    kind: ViolationKind
    location: str
    """Names list indexes and item names, e.g.
    `datasets[0](tb_geral).fields[2](nome_unidade).value_synonyms["MCT"]`."""
    message: str
    expected: str | int | None = None
    actual: str | int | None = None


class ValidationReport(BaseModel):
    dataset_key: str
    violations: list[Violation]

    @property
    def ok(self) -> bool:
        return len(self.violations) == 0


def dataset_location(index: int, dataset: DatasetEntry) -> str:
    return f"datasets[{index}]({dataset.name})"


def field_location(dataset_index: int, dataset: DatasetEntry, field_index: int, field: Field) -> str:
    return f"{dataset_location(dataset_index, dataset)}.fields[{field_index}]({field.name})"


def key_location(base: str, key: str) -> str:
    return f'{base}["{key}"]'


@dataclass
class _Resolution:
    """One place a bare field name resolves to: a dataset whose CSV has that column."""

    dataset: str
    datatype: Datatype
    column: list[str]


class _Validation:
    def __init__(self, briefing: Briefing, dataset_root: Path) -> None:
        self.briefing = briefing
        self.root = Path(dataset_root)
        self.violations: list[Violation] = []
        self.frames: dict[str, pd.DataFrame] = {}
        self.by_name = {d.name: d for d in briefing.datasets}
        self._synonym_owner: dict[str, str] = {}

    def add(self, kind: ViolationKind, location: str, message: str,
            expected: str | int | None = None, actual: str | int | None = None) -> None:
        self.violations.append(Violation(kind=kind, location=location, message=message,
                                         expected=expected, actual=actual))

    # -- reading ---------------------------------------------------------------------

    def read_sources(self) -> dict[str, str]:
        """Reads every existing source once. Returns `{dataset name: read problem}` for the
        sources that are missing (`"missing"`) or unreadable (the parser's message)."""
        problems: dict[str, str] = {}
        for dataset in self.briefing.datasets:
            if not (self.root / dataset.source).is_file():
                problems[dataset.name] = "missing"
                continue
            try:
                self.frames[dataset.name] = read_source(self.root, dataset.source, dataset.csv)
            except SourceReadError as exc:
                problems[dataset.name] = exc.reason
        return problems

    def declared_fields(self, dataset: DatasetEntry) -> list[Field]:
        """The fields a dataset declares: its own, or its `same_as` target's."""
        if dataset.same_as is not None and not dataset.fields:
            target = self.by_name.get(dataset.same_as)
            return target.fields if target is not None else []
        return dataset.fields

    def resolve(self, name: str) -> tuple[bool, list[_Resolution]]:
        """Whether any dataset declares `name`, and where it can be checked against data."""
        declared = False
        found: list[_Resolution] = []
        for dataset in self.briefing.datasets:
            for field in self.declared_fields(dataset):
                if field.name != name:
                    continue
                declared = True
                frame = self.frames.get(dataset.name)
                if frame is not None and name in frame.columns:
                    found.append(_Resolution(dataset.name, field.datatype, column_values(frame, name)))
        return declared, found

    # -- checks, in traversal order --------------------------------------------------

    def check_coverage(self) -> None:
        period = self.briefing.coverage.period
        if period is not None:
            declared, found = self.resolve(period.field)
            if not declared:
                self.add("unknown_field", "coverage.period.field",
                         f"period field {period.field!r} is declared by no dataset",
                         actual=period.field)
            elif found:
                self._check_period_bound("min", period.min, found)
                self._check_period_bound("max", period.max, found)

        stored = self._all_stored_values()
        for k, entity in enumerate(self.briefing.coverage.entities):
            if entity not in stored:
                self.add("entity_not_stored", f"coverage.entities[{k}]({entity})",
                         f"entity {entity!r} is not a stored value of any field", actual=entity)

    def _check_period_bound(self, bound: Literal["min", "max"], stated: int | str,
                            found: list[_Resolution]) -> None:
        values = [
            parsed
            for resolution in found
            for raw in non_missing(resolution.column)
            if (parsed := _period_value(raw, resolution.datatype)) is not None
        ]
        if not values:
            return
        data_value = min(values) if bound == "min" else max(values)  # type: ignore[type-var]
        stated_value = _period_value(str(stated), found[0].datatype)
        if stated_value != data_value:
            self.add("period_mismatch", f"coverage.period.{bound}",
                     f"period {bound} is {stated!r} but the data's {bound} is {_show(data_value)!r}",
                     expected=_show(data_value), actual=stated)

    def _all_stored_values(self) -> set[str]:
        values: set[str] = set()
        for frame in self.frames.values():
            for column in frame.columns:
                values |= distinct_non_missing(column_values(frame, column))
        return values

    def check_datasets(self, problems: dict[str, str]) -> None:
        for i, dataset in enumerate(self.briefing.datasets):
            location = dataset_location(i, dataset)
            problem = problems.get(dataset.name)
            if problem == "missing":
                self.add("missing_source", f"{location}.source",
                         f"source {dataset.source!r} does not exist", actual=dataset.source)
            elif problem is not None:
                self.add("unreadable_source", f"{location}.source",
                         f"source {dataset.source!r} cannot be read with its csv settings",
                         actual=problem)

            if dataset.same_as is not None and dataset.same_as not in self.by_name:
                self.add("unknown_dataset", f"{location}.same_as",
                         f"`same_as` names no dataset: {dataset.same_as!r}", actual=dataset.same_as)

            frame = self.frames.get(dataset.name)
            if frame is None:
                for j, field in enumerate(dataset.fields):
                    self._check_synonyms(field_location(i, dataset, j, field), field)
                continue

            if dataset.row_count is not None and dataset.row_count != len(frame):
                self.add("row_count_mismatch", f"{location}.row_count",
                         f"row_count is {dataset.row_count} but the file has {len(frame)} data rows",
                         expected=len(frame), actual=dataset.row_count)
            for k, column in enumerate(dataset.primary_key or []):
                if column not in frame.columns:
                    self.add("unknown_column", f"{location}.primary_key[{k}]({column})",
                             f"primary key column {column!r} is not in {dataset.source!r}",
                             actual=column)
            for j, field in enumerate(dataset.fields):
                self._check_field(field_location(i, dataset, j, field), dataset, field, frame)

    def _check_field(self, location: str, dataset: DatasetEntry, field: Field,
                     frame: pd.DataFrame) -> None:
        if field.name not in frame.columns:
            self.add("unknown_column", location,
                     f"field {field.name!r} is not a column of {dataset.source!r}",
                     actual=field.name)
            self._check_synonyms(location, field)
            return
        stored = distinct_non_missing(column_values(frame, field.name))
        if field.distinct_count is not None and field.distinct_count != len(stored):
            self.add("distinct_count_mismatch", f"{location}.distinct_count",
                     f"distinct_count is {field.distinct_count} but the column has "
                     f"{len(stored)} distinct non-missing values",
                     expected=len(stored), actual=field.distinct_count)
        for key in field.value_synonyms:
            if key not in stored:
                self.add("value_not_stored", key_location(f"{location}.value_synonyms", key),
                         f"{key!r} is not a stored value of {field.name!r}", actual=key)
        self._check_synonyms(location, field)

    def _check_synonyms(self, location: str, field: Field) -> None:
        if field.ai_context is not None:
            for k, synonym in enumerate(field.ai_context.synonyms):
                self._claim(synonym, field.name, f"{location}.ai_context.synonyms[{k}]")
        for key, terms in field.value_synonyms.items():
            for k, term in enumerate(terms):
                self._claim(term, field.name,
                            f"{key_location(f'{location}.value_synonyms', key)}[{k}]")

    def _claim(self, synonym: str, field_name: str, location: str) -> None:
        """Maps a normalized synonym to a field; a second field for it is a conflict."""
        normalized = normalize(synonym)
        owner = self._synonym_owner.setdefault(normalized, field_name)
        if owner != field_name:
            self.add("synonym_conflict", location,
                     f"synonym {synonym!r} maps to both {owner!r} and {field_name!r}",
                     expected=f"{owner}, {field_name}", actual=synonym)

    def check_relationships(self) -> None:
        for i, relationship in enumerate(self.briefing.relationships):
            location = f"relationships[{i}]({relationship.name})"
            for end, name, columns, key in (
                ("from", relationship.from_, relationship.from_columns, "from_columns"),
                ("to", relationship.to, relationship.to_columns, "to_columns"),
            ):
                if name not in self.by_name:
                    self.add("unknown_dataset", f"{location}.{end}",
                             f"relationship {end!r} names no dataset: {name!r}", actual=name)
                    continue
                frame = self.frames.get(name)
                if frame is None:
                    continue
                for k, column in enumerate(columns):
                    if column not in frame.columns:
                        self.add("unknown_column", f"{location}.{key}[{k}]({column})",
                                 f"column {column!r} is not in {self.by_name[name].source!r}",
                                 actual=column)

    def check_question_terms(self) -> None:
        for i, term in enumerate(self.briefing.question_terms):
            location = f"question_terms[{i}]"
            declared, found = self.resolve(term.field)
            if not declared:
                self.add("unknown_field", f"{location}.field",
                         f"field {term.field!r} is declared by no dataset", actual=term.field)
            else:
                not_numeric = [r.dataset for r in found if not is_numeric_column(r.column)]
                if not_numeric:
                    self.add("non_numeric_measure", f"{location}.field",
                             f"measure field {term.field!r} is not numeric in {not_numeric}",
                             actual=term.field)
            for k, synonym in enumerate(term.terms):
                self._claim(synonym, term.field, f"{location}.terms[{k}]")


def validate(briefing: Briefing, dataset_root: Path) -> ValidationReport:
    """Every violation of `briefing` against the CSV files under `dataset_root`."""
    run = _Validation(briefing, dataset_root)
    problems = run.read_sources()
    run.check_coverage()
    run.check_datasets(problems)
    run.check_relationships()
    run.check_question_terms()
    return ValidationReport(dataset_key=briefing.name, violations=run.violations)


def _period_value(raw: str, datatype: Datatype) -> int | float | date | datetime | str | None:
    """A period bound or data value, parsed by the field's datatype, so year-like integers
    compare as integers and date text as dates."""
    if datatype == "Integer":
        try:
            return int(raw)
        except ValueError:
            return None
    if datatype in ("Decimal", "Float"):
        try:
            return float(raw)
        except ValueError:
            return None
    if datatype == "Date":
        return parse_date(raw)
    if datatype == "Timestamp":
        return parse_timestamp(raw)
    return _first_parse(raw)


def _first_parse(raw: str) -> int | date | str:
    try:
        return int(raw)
    except ValueError:
        pass
    return parse_date(raw) or raw


def _show(value: object) -> str | int:
    if isinstance(value, int):
        return value
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)
