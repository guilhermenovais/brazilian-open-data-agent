"""The structured briefing schema (011 data-model.md §1, research.md R2, R3).

Key names follow Apache Ossie (`name`, `description`, `ai_context`, `datasets`, `fields`,
`relationships`); `coverage`, `question_terms`, `ambiguities`, `quality`, `same_as`,
`value_synonyms` and `provenance` are this project's extensions. The declaration order of
each model is the canonical key order of the YAML file (`briefings.serialize.to_yaml`).

Every leaf field carries exactly one origin marker in its `Annotated` metadata (FR-004):

- `PROFILED`: computed from the data by code (counts, types, file names, keys). The
  validator compares these with the data; the generator takes them from the profile only.
- `SEMANTIC`: meaning and vocabulary (descriptions, synonyms, roles, which field a
  question term asks for). The generator takes these from the model, after the merge has
  checked every reference.
- `META`: written by whoever wrote the file (`version`, `provenance`), neither data nor
  meaning.

`field_origins(Briefing)` walks the models and returns that classification by generic path
(`datasets[].fields[].distinct_count`). It raises if a leaf has no marker, so a new field
cannot be added unclassified.

Fields holding stored values (`value_synonyms` keys, `coverage.entities`) are `StrictStr`:
an unquoted `001` or `2026-09-18` in YAML loads as a number or a date and is a schema
error, never silently coerced (research.md R3).
"""

import types
from datetime import date, datetime
from typing import Annotated, Any, Literal, Union, get_args, get_origin

import pydantic
from pydantic import BaseModel, ConfigDict, StrictStr, field_validator, model_validator


class Origin:
    """Where a briefing field's value comes from. Compared by identity (three singletons)."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return self.name


PROFILED = Origin("PROFILED")
SEMANTIC = Origin("SEMANTIC")
META = Origin("META")

Datatype = Literal["String", "Integer", "Decimal", "Float", "Boolean", "Date", "Timestamp"]
Granularity = Literal["year", "month", "day", "timestamp"]
Role = Literal["primary", "secondary"]

_FORBID = ConfigDict(extra="forbid")


class AIContext(BaseModel):
    """Ossie `ai_context`. A plain string on load means `{instructions: <string>}`."""

    model_config = _FORBID

    instructions: Annotated[str | None, SEMANTIC] = None
    synonyms: Annotated[list[str], SEMANTIC] = []
    examples: Annotated[list[str], SEMANTIC] = []

    @model_validator(mode="before")
    @classmethod
    def _plain_string_is_instructions(cls, data: Any) -> Any:
        if isinstance(data, str):
            return {"instructions": data}
        return data


class CsvSettings(BaseModel):
    """How a source file is read. Absent in the YAML means these defaults."""

    model_config = _FORBID

    delimiter: Annotated[str, PROFILED, pydantic.Field(min_length=1, max_length=1)] = ","
    quote: Annotated[str, PROFILED, pydantic.Field(min_length=1, max_length=1)] = '"'
    encoding: Annotated[str, PROFILED] = "utf-8"


class Period(BaseModel):
    """The time span the data covers. The model picks `field`; code computes the rest."""

    model_config = _FORBID

    field: Annotated[str, SEMANTIC]
    min: Annotated[int | str, PROFILED]
    max: Annotated[int | str, PROFILED]
    granularity: Annotated[Granularity, PROFILED]


class Coverage(BaseModel):
    model_config = _FORBID

    grain: Annotated[str, SEMANTIC]
    period: Period | None = None
    entities: Annotated[list[StrictStr], SEMANTIC] = []
    answers: Annotated[list[str], SEMANTIC] = []
    cannot_answer: Annotated[list[str], SEMANTIC] = []


class Field(BaseModel):
    """Ossie `fields[]`: one column of a source file."""

    model_config = _FORBID

    name: Annotated[str, PROFILED]
    datatype: Annotated[Datatype, PROFILED]
    description: Annotated[str | None, SEMANTIC] = None
    unit: Annotated[str | None, SEMANTIC] = None
    distinct_count: Annotated[int | None, PROFILED, pydantic.Field(ge=0)] = None
    ai_context: AIContext | None = None
    value_synonyms: Annotated[dict[StrictStr, list[str]], SEMANTIC] = {}
    """Stored value → the words a citizen uses for it. Keys must be stored values, exactly."""


class DatasetEntry(BaseModel):
    """Ossie `datasets[]`: one source file of the dataset."""

    model_config = _FORBID

    name: Annotated[str, PROFILED, pydantic.Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")]
    source: Annotated[str, PROFILED, pydantic.Field(min_length=1)]
    """POSIX path relative to the dataset root."""
    role: Annotated[Role, SEMANTIC]
    csv: CsvSettings | None = None
    row_count: Annotated[int | None, PROFILED, pydantic.Field(ge=0)] = None
    primary_key: Annotated[list[str] | None, PROFILED] = None
    description: Annotated[str | None, SEMANTIC] = None
    ai_context: AIContext | None = None
    same_as: Annotated[str | None, PROFILED] = None
    """Names another entry holding the same information (the denormalized file), so its
    field dictionary is not repeated here."""
    fields: list[Field] = []

    @field_validator("source")
    @classmethod
    def _relative_posix(cls, value: str) -> str:
        if value.startswith("/") or "\\" in value or ".." in value.split("/"):
            raise ValueError("must be a POSIX path relative to the dataset root")
        return value

    @field_validator("fields")
    @classmethod
    def _unique_field_names(cls, fields: list[Field]) -> list[Field]:
        _reject_duplicates([f.name for f in fields], "field name")
        return fields

    @model_validator(mode="after")
    def _fields_only_empty_with_same_as(self) -> "DatasetEntry":
        if not self.fields and self.same_as is None:
            raise ValueError("`fields` may be empty only when `same_as` is set")
        return self


class Relationship(BaseModel):
    """Ossie `relationships[]`: `from` columns reference `to` columns."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    name: Annotated[str, PROFILED]
    from_: Annotated[str, PROFILED, pydantic.Field(alias="from")]
    to: Annotated[str, PROFILED]
    from_columns: Annotated[list[str], PROFILED, pydantic.Field(min_length=1)]
    to_columns: Annotated[list[str], PROFILED, pydantic.Field(min_length=1)]
    ai_context: AIContext | None = None

    @model_validator(mode="after")
    def _same_number_of_columns(self) -> "Relationship":
        if len(self.from_columns) != len(self.to_columns):
            raise ValueError("`from_columns` and `to_columns` must have the same length")
        return self


class QuestionTerm(BaseModel):
    """Words in a question that ask for one measure field."""

    model_config = _FORBID

    terms: Annotated[list[str], SEMANTIC, pydantic.Field(min_length=1)]
    field: Annotated[str, SEMANTIC]


class Ambiguity(BaseModel):
    """Words with more than one reading; the note says how to treat them."""

    model_config = _FORBID

    terms: Annotated[list[str], SEMANTIC, pydantic.Field(min_length=1)]
    note: Annotated[str, SEMANTIC]


class Provenance(BaseModel):
    """Who or what wrote the briefing, from which inputs (research.md R14)."""

    model_config = _FORBID

    generated_by: Annotated[str, META]
    """`"manual"` or the model name."""
    generator_version: Annotated[str | None, META] = None
    prompt_version: Annotated[str | None, META] = None
    generator_seed: Annotated[int | None, META] = None
    profile_fingerprint: Annotated[str | None, META] = None
    profiled_at: Annotated[datetime | date | None, META] = None
    reviewed_by: Annotated[str | None, META] = None
    """`None` until a person reviews the file. A reviewed file is never overwritten by the
    generator without `--force` (FR-028)."""


class Briefing(BaseModel):
    """A dataset briefing (schema version 1). `name` must equal the file stem."""

    model_config = _FORBID

    version: Annotated[Literal["1"], META]
    name: Annotated[str, PROFILED, pydantic.Field(min_length=1)]
    title: Annotated[str, SEMANTIC, pydantic.Field(min_length=1)]
    description: Annotated[str, SEMANTIC, pydantic.Field(min_length=1)]
    ai_context: AIContext | None = None
    coverage: Coverage
    datasets: Annotated[list[DatasetEntry], pydantic.Field(min_length=1)]
    relationships: list[Relationship] = []
    question_terms: list[QuestionTerm] = []
    ambiguities: list[Ambiguity] = []
    quality: Annotated[list[str], SEMANTIC] = []
    provenance: Provenance

    @field_validator("datasets")
    @classmethod
    def _dataset_rules(cls, datasets: list[DatasetEntry]) -> list[DatasetEntry]:
        _reject_duplicates([d.name for d in datasets], "dataset name")
        _reject_duplicates([d.source for d in datasets], "dataset source")
        primaries = [d.name for d in datasets if d.role == "primary"]
        if len(primaries) > 1:
            raise ValueError(f"at most one dataset may have role primary, found {primaries}")
        by_name = {d.name: d for d in datasets}
        for d in datasets:
            if d.same_as is None:
                continue
            if d.same_as == d.name:
                raise ValueError(f"dataset {d.name!r}: `same_as` points to itself")
            target = by_name.get(d.same_as)
            # An unknown target is a content error (`unknown_dataset`), reported by the
            # validator with every other violation, not a schema error.
            if target is not None and target.same_as is not None:
                raise ValueError(
                    f"dataset {d.name!r}: `same_as` target {d.same_as!r} itself has `same_as`"
                )
        return datasets

    @field_validator("relationships")
    @classmethod
    def _unique_relationship_names(cls, relationships: list[Relationship]) -> list[Relationship]:
        _reject_duplicates([r.name for r in relationships], "relationship name")
        return relationships


def _reject_duplicates(values: list[str], what: str) -> None:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            raise ValueError(f"duplicate {what} {value!r}")
        seen.add(value)


def field_origins(model: type[BaseModel]) -> dict[str, Origin]:
    """Every leaf path of `model` and its origin, e.g. `datasets[].fields[].distinct_count`.

    Leaves are scalars, `list[str]` and `dict[str, list[str]]`; nested models are walked,
    not classified. Aliases are used (`relationships[].from`). Raises `TypeError` for a
    leaf without exactly one origin marker.
    """
    origins: dict[str, Origin] = {}
    _walk(model, "", origins)
    return origins


def _walk(model: type[BaseModel], prefix: str, out: dict[str, Origin]) -> None:
    for attribute, info in model.model_fields.items():
        key = info.alias or attribute
        path = f"{prefix}{key}"
        nested, is_list = _nested_model(info.annotation)
        if nested is not None:
            _walk(nested, f"{path}[]." if is_list else f"{path}.", out)
            continue
        markers = [m for m in info.metadata if isinstance(m, Origin)]
        if len(markers) != 1:
            raise TypeError(f"{model.__name__}.{attribute} needs exactly one origin marker")
        out[path] = markers[0]


def _nested_model(annotation: Any) -> tuple[type[BaseModel] | None, bool]:
    """The model type inside `X`, `X | None` or `list[X]`, and whether it is a list."""
    args = [a for a in _union_members(annotation) if a is not type(None)]
    if len(args) != 1:
        return None, False
    inner = args[0]
    if get_origin(inner) is list:
        (item,) = get_args(inner)
        if isinstance(item, type) and issubclass(item, BaseModel):
            return item, True
        return None, False
    if isinstance(inner, type) and issubclass(inner, BaseModel):
        return inner, False
    return None, False


def _union_members(annotation: Any) -> tuple[Any, ...]:
    if get_origin(annotation) in (Union, types.UnionType):
        return get_args(annotation)
    return (annotation,)
