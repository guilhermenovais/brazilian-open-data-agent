"""merge: a profile plus the model's semantics → a briefing (011 FR-025, research.md R11).

1. **Profiled skeleton**, from the profile only: datasets (`source`, `csv`, `row_count`,
   `primary_key` when there is exactly one candidate, `same_as`), fields (`datatype`,
   `distinct_count`), relationships `<from>__<to>`, and `period` min/max/granularity of the
   chosen time field. No profiled value can come from the model: the semantic models have
   no field for one (SC-008).
2. **Semantic overlay**. Every item referring to something that does not exist is dropped
   and listed as a `DroppedItem`, never a failure: an unknown dataset, column, relationship
   or anomaly, a `value_synonyms` key or entity that is not a stored value, a question term
   whose field is unknown or not numeric, a period field that is not temporal. A synonym
   that collides (after `text_matching.normalize`) with one already given to another field
   is dropped too; the first one in the validator's traversal order wins.
3. **Quality statements** are `"<fact> <note>"`: the fact sentence is the profile's (code
   made, with the numbers), the note is the model's interpretation. One statement per
   distinct fact (a `same_as` pair has the same anomalies under two ids).
4. **Validate** the result against the data. A non-empty report means a failed draft.

Deterministic; its only I/O is reading the dataset's CSVs to check stored values, through
the same `tables` helpers the validator uses.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Literal

import pandas as pd
from pydantic import BaseModel

from briefings.profile import DatasetProfile, FileProfile, FkCandidate, granularity_of
from briefings.schema import (
    AIContext,
    Ambiguity,
    Briefing,
    Coverage,
    DatasetEntry,
    Field,
    Period,
    Provenance,
    QuestionTerm,
    Relationship,
)
from briefings.semantic import DatasetLevelSemantics, FieldSemantics, FileSemantics
from briefings.tables import (
    column_values,
    distinct_non_missing,
    is_numeric_column,
    parse_date,
    parse_timestamp,
    read_source,
)
from briefings.validator import ValidationReport, validate
from data_access.text_matching import normalize

DropKind = Literal[
    "unknown_column",
    "value_not_stored",
    "non_numeric_measure",
    "unknown_field",
    "not_temporal",
    "entity_not_stored",
    "unknown_anomaly",
    "synonym_conflict",
    "unknown_dataset",
    "unknown_relationship",
    "duplicate_primary",
    "same_as_field",
]


class DroppedItem(BaseModel):
    """A semantic item the merge left out, and why."""

    kind: DropKind
    location: str
    """Where the item was in the model's output, e.g.
    `files[2](tb_geral).fields[3](nome_unidade).value_synonyms["AEB"]`."""
    reason: str


class MergeResult(BaseModel):
    briefing: Briefing
    dropped: list[DroppedItem]
    report: ValidationReport


class _Data:
    """Stored values of the dataset's files, read once per file on demand."""

    def __init__(self, profile: DatasetProfile, root: Path) -> None:
        self._profile = profile
        self._root = root
        self._frames: dict[str, pd.DataFrame] = {}

    def column(self, file: str, column: str) -> list[str]:
        if file not in self._frames:
            entry = self._profile.file(file)
            assert entry is not None
            self._frames[file] = read_source(self._root, entry.source, entry.csv)
        return column_values(self._frames[file], column)

    def stored(self, file: str, column: str) -> set[str]:
        return distinct_non_missing(self.column(file, column))

    def all_stored(self) -> set[str]:
        values: set[str] = set()
        for file in self._profile.files:
            for column in file.columns:
                values |= self.stored(file.name, column.name)
        return values


class _Merge:
    def __init__(self, profile: DatasetProfile, root: Path) -> None:
        self.profile = profile
        self.data = _Data(profile, root)
        self.dropped: list[DroppedItem] = []
        self.same_as = {s.file: s.target for s in profile.same_as_candidates}

    def drop(self, kind: DropKind, location: str, reason: str) -> None:
        self.dropped.append(DroppedItem(kind=kind, location=location, reason=reason))

    # -- skeleton -------------------------------------------------------------------

    def datasets(self, roles: Mapping[str, str]) -> list[DatasetEntry]:
        known = {f.name for f in self.profile.files}
        for name in roles:
            if name not in known:
                self.drop("unknown_dataset", f'dataset.roles["{name}"]', f"no file named {name!r}")
        primary = next((f.name for f in self.profile.files if roles.get(f.name) == "primary"), None)
        for f in self.profile.files:
            if roles.get(f.name) == "primary" and f.name != primary:
                self.drop("duplicate_primary", f'dataset.roles["{f.name}"]',
                          f"{primary!r} is already the primary dataset")
        return [self._entry(f, "primary" if f.name == primary else "secondary") for f in self.profile.files]

    def _entry(self, file: FileProfile, role: Literal["primary", "secondary"]) -> DatasetEntry:
        same_as = self.same_as.get(file.name)
        return DatasetEntry(
            name=file.name,
            source=file.source,
            role=role,
            csv=file.csv,
            row_count=file.row_count,
            primary_key=file.primary_key_candidates if len(file.primary_key_candidates) == 1 else None,
            same_as=same_as,
            fields=[] if same_as else [
                Field(name=c.name, datatype=c.datatype, distinct_count=c.distinct_count) for c in file.columns
            ],
        )

    def relationships(self, notes: dict[str, str]) -> list[Relationship]:
        relationships: list[Relationship] = []
        names: set[str] = set()
        for name, fk in planned_relationships(self.profile):
            names.add(name)
            relationships.append(Relationship(
                name=name, from_=fk.from_file, to=fk.to_file,
                from_columns=[fk.from_column], to_columns=[fk.to_column],
                ai_context=AIContext(instructions=notes[name]) if notes.get(name) else None,
            ))
        for name in notes:
            if name not in names:
                self.drop("unknown_relationship", f'dataset.relationship_notes["{name}"]',
                          f"no relationship named {name!r}")
        return relationships

    def period(self, field: str | None) -> Period | None:
        if field is None:
            return None
        columns = [(f, c) for f, c in self.profile.temporal_columns() if c.name == field]
        if not columns:
            self.drop("not_temporal", "dataset.period_field", f"{field!r} is not a temporal column")
            return None
        first = columns[0][1]
        bounds = [(c.min, c.max) for _, c in columns if c.min is not None and c.max is not None]
        if not bounds:
            self.drop("not_temporal", "dataset.period_field", f"{field!r} has no values")
            return None
        values = [_bound(v, first.datatype) for pair in bounds for v in pair]
        low, high = min(values), max(values)
        shown = (lambda v: v) if first.datatype == "Integer" else (lambda v: v.isoformat())
        return Period(field=field, min=shown(low), max=shown(high), granularity=granularity_of(first))

    # -- semantic overlay -------------------------------------------------------------

    def overlay_files(self, datasets: list[DatasetEntry], files: list[FileSemantics]) -> None:
        by_name = {d.name: d for d in datasets}
        for i, semantics in enumerate(files):
            location = f"files[{i}]({semantics.dataset})"
            dataset = by_name.get(semantics.dataset)
            if dataset is None:
                self.drop("unknown_dataset", location, f"no file named {semantics.dataset!r}")
                continue
            dataset.description = dataset.description or semantics.description
            if semantics.ai_context and dataset.ai_context is None:
                dataset.ai_context = AIContext(instructions=semantics.ai_context)
            fields = {f.name: f for f in dataset.fields}
            for j, field_semantics in enumerate(semantics.fields):
                field_location = f"{location}.fields[{j}]({field_semantics.name})"
                if dataset.same_as is not None:
                    self.drop("same_as_field", field_location,
                              f"{dataset.name!r} has `same_as: {dataset.same_as}`; its fields are described there")
                    continue
                field = fields.get(field_semantics.name)
                if field is None:
                    self.drop("unknown_column", field_location,
                              f"{field_semantics.name!r} is not a column of {dataset.source!r}")
                    continue
                self._overlay_field(field_location, dataset.name, field, field_semantics)

    def _overlay_field(self, location: str, file: str, field: Field, semantics: FieldSemantics) -> None:
        field.description = field.description or semantics.description
        field.unit = field.unit or semantics.unit
        context = field.ai_context or AIContext()
        context.instructions = context.instructions or semantics.instructions
        context.synonyms = _unique(context.synonyms + semantics.synonyms)
        context.examples = _unique(context.examples + semantics.examples)
        field.ai_context = context if (context.instructions or context.synonyms or context.examples) else None
        stored = self.data.stored(file, field.name) if semantics.value_synonyms else set()
        for key, terms in semantics.value_synonyms.items():
            if key not in stored:
                self.drop("value_not_stored", f'{location}.value_synonyms["{key}"]',
                          f"{key!r} is not a stored value of {field.name!r}")
                continue
            field.value_synonyms[key] = _unique(field.value_synonyms.get(key, []) + terms)

    def entities(self, entities: list[str]) -> list[str]:
        stored = self.data.all_stored() if entities else set()
        kept: list[str] = []
        for k, entity in enumerate(entities):
            if entity in stored:
                kept.append(entity)
            else:
                self.drop("entity_not_stored", f"dataset.entities[{k}]({entity})",
                          f"{entity!r} is not a stored value of any column")
        return _unique(kept)

    def question_terms(self, datasets: list[DatasetEntry], terms: list[QuestionTerm]) -> list[QuestionTerm]:
        kept: list[QuestionTerm] = []
        for k, term in enumerate(terms):
            location = f"dataset.question_terms[{k}].field"
            resolutions = self._resolutions(datasets, term.field)
            if resolutions is None:
                self.drop("unknown_field", location, f"no file declares a field {term.field!r}")
            elif not all(is_numeric_column(self.data.column(file, term.field)) for file in resolutions):
                self.drop("non_numeric_measure", location, f"{term.field!r} is not numeric")
            else:
                kept.append(term)
        return kept

    def _resolutions(self, datasets: list[DatasetEntry], name: str) -> list[str] | None:
        """Files that declare `name` and have the column (as the validator resolves it), or
        `None` when no file declares it."""
        by_name = {d.name: d for d in datasets}
        declared = False
        found: list[str] = []
        for dataset in datasets:
            fields = by_name[dataset.same_as].fields if dataset.same_as else dataset.fields
            if any(f.name == name for f in fields):
                declared = True
                file = self.profile.file(dataset.name)
                if file is not None and file.column(name) is not None:
                    found.append(dataset.name)
        return found if declared else None

    def quality(self, notes: list[tuple[str, str]]) -> list[str]:
        known = {a.id for a in self.profile.anomalies}
        by_id: dict[str, list[str]] = {}
        for k, (anomaly_id, note) in enumerate(notes):
            if anomaly_id not in known:
                self.drop("unknown_anomaly", f"dataset.quality_notes[{k}]({anomaly_id})",
                          f"no anomaly with id {anomaly_id!r}")
                continue
            by_id.setdefault(anomaly_id, []).append(note.strip())
        # One statement per distinct fact: a `same_as` pair has the same anomalies under two
        # ids, and a note given to either belongs to the fact.
        notes_by_fact: dict[str, list[str]] = {}
        for anomaly in self.profile.anomalies:
            notes_by_fact.setdefault(anomaly.fact, []).extend(by_id.get(anomaly.id, []))
        return [" ".join([fact, *_unique(n)]) for fact, n in notes_by_fact.items()]

    def resolve_synonym_conflicts(self, briefing: Briefing) -> None:
        """Drops every synonym already given to another field, in the validator's order."""
        owner: dict[str, str] = {}

        def keep(term: str, field: str, location: str) -> bool:
            first = owner.setdefault(normalize(term), field)
            if first != field:
                self.drop("synonym_conflict", location, f"{term!r} is already a synonym of {first!r}")
                return False
            return True

        for i, dataset in enumerate(briefing.datasets):
            for j, field in enumerate(dataset.fields):
                base = f"datasets[{i}]({dataset.name}).fields[{j}]({field.name})"
                if field.ai_context is not None:
                    field.ai_context.synonyms = [
                        s for k, s in enumerate(field.ai_context.synonyms)
                        if keep(s, field.name, f"{base}.ai_context.synonyms[{k}]")
                    ]
                for key, words in list(field.value_synonyms.items()):
                    kept = [t for k, t in enumerate(words) if keep(t, field.name, f'{base}.value_synonyms["{key}"][{k}]')]
                    if kept:
                        field.value_synonyms[key] = kept
                    else:
                        del field.value_synonyms[key]
        terms: list[QuestionTerm] = []
        for i, term in enumerate(briefing.question_terms):
            words = [w for k, w in enumerate(term.terms) if keep(w, term.field, f"question_terms[{i}].terms[{k}]")]
            if words:
                terms.append(QuestionTerm(terms=words, field=term.field))
        briefing.question_terms = terms


def planned_relationships(profile: DatasetProfile) -> list[tuple[str, FkCandidate]]:
    """The relationships a generated briefing gets, by name: `<from>__<to>`, plus
    `__<column>` when one file has two FKs to the same parent. The generator shows the model
    these names, so its `relationship_notes` can refer to them."""
    planned: list[tuple[str, FkCandidate]] = []
    names: set[str] = set()
    for fk in profile.fk_candidates:
        name = f"{fk.from_file}__{fk.to_file}"
        if name in names:
            name = f"{name}__{fk.from_column}"
        names.add(name)
        planned.append((name, fk))
    return planned


def merge(
    profile: DatasetProfile,
    dataset_semantics: DatasetLevelSemantics,
    file_semantics: list[FileSemantics],
    dataset_root: Path,
    provenance: Provenance,
) -> MergeResult:
    """The briefing, what was dropped from the model's output, and its validation report.

    Never fails on the model's content (unsupported items are dropped). Raises
    `tables.SourceReadError` only if a profiled file can no longer be read.
    """
    run = _Merge(profile, Path(dataset_root))
    datasets = run.datasets(dataset_semantics.roles)
    relationships = run.relationships(dataset_semantics.relationship_notes)
    period = run.period(dataset_semantics.period_field)
    run.overlay_files(datasets, file_semantics)
    entities = run.entities(dataset_semantics.entities)
    question_terms = run.question_terms(datasets, dataset_semantics.question_terms)
    quality = run.quality([(n.anomaly_id, n.note) for n in dataset_semantics.quality_notes])

    briefing = Briefing(
        version="1",
        name=profile.dataset_key,
        title=dataset_semantics.title,
        description=dataset_semantics.description,
        ai_context=dataset_semantics.ai_context,
        coverage=Coverage(
            grain=dataset_semantics.grain,
            period=period,
            entities=entities,
            answers=_unique(dataset_semantics.answers),
            cannot_answer=_unique(dataset_semantics.cannot_answer),
        ),
        datasets=datasets,
        relationships=relationships,
        question_terms=question_terms,
        ambiguities=[Ambiguity(terms=a.terms, note=a.note) for a in dataset_semantics.ambiguities],
        quality=quality,
        provenance=provenance,
    )
    run.resolve_synonym_conflicts(briefing)
    briefing = Briefing.model_validate(briefing.model_dump(by_alias=True))
    return MergeResult(briefing=briefing, dropped=run.dropped, report=validate(briefing, Path(dataset_root)))


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _bound(value: str, datatype: str):
    """A temporal column's min/max text as a comparable value: a year as `int`, else the
    parsed date or timestamp (written back in ISO form, which the validator reads)."""
    if datatype == "Integer":
        return int(value)
    parsed = parse_date(value) if datatype == "Date" else parse_timestamp(value)
    assert parsed is not None
    return parsed
