"""profile_dataset: what code can know about a CSV dataset, without a model (011 FR-018, R6, R7).

Every rule is mechanical and every threshold is a `ProfilerSettings` field (Principle V,
Engineering Principle 7); nothing here knows about any particular dataset:

- **Files**: every `*.csv` under the root, sorted by POSIX relative path. Files matching
  `metadata_globs` become `MetadataHint`s (source text that may be wrong, FR-019), not data.
- **Encoding / dialect**: strict UTF-8 (BOM stripped), else Latin-1; `csv.Sniffer` over the
  first 64 KiB for delimiter and quote, else `,` and `"`.
- **Types** (Ossie names): Integer (`-?[1-9]\\d*|0`, so leading zeros make a String), Decimal
  (every value parses with `data_access.numeric`, at least one is not whole), Boolean, Date
  (ISO or `DD/MM/YYYY`), Timestamp (ISO with a time), else String. Never Float.
- **Keys**: single columns, non-missing and unique, with at least two distinct values and
  no fractional values (a Decimal column is an amount, not an identifier).
- **Foreign keys** (R7): a non-key column whose values are a subset of another file's key,
  keeping the parent with the highest coverage `distinct(c) / rows(parent)`; ties by shared
  name tokens, then path order. Partly matching columns are reported as orphan anomalies.
- **`same_as`** (R7): a normalized file and a denormalized file holding the same rows; the
  denormalized one (more text columns) is the target, and FKs from it are dropped.
- **Anomalies**: zero/negative counts and `left ≥ right` relations of measure columns
  (numeric, not a key, FK or temporal column), reported when failing in at most
  `ordering_max_fail_ratio` of rows, with exact counts; fact sentences in Portuguese.
- **Fingerprint**: SHA-256 of the canonical JSON of the profile *and its settings*, so the
  same data and settings always give the same fingerprint (SC-007).
"""

import csv
import fnmatch
import hashlib
import json
import re
from collections import Counter
from datetime import date, datetime
from itertools import permutations
from pathlib import Path

import pandas as pd
from pydantic import BaseModel, Field

from briefings.schema import CsvSettings, Datatype, Granularity
from briefings.tables import (
    SourceReadError,
    column_values,
    is_missing,
    non_missing,
    parse_date,
    parse_timestamp,
    read_source,
)
from data_access.numeric import parse_locale_number
from data_access.text_matching import TextMatchingConfig, normalize

_SNIFF_BYTES = 64 * 1024
_INTEGER = re.compile(r"-?[1-9]\d*|0")
_YEAR_RANGE = (1800, 2200)
_IDENTIFIER_UNSAFE = re.compile(r"[^A-Za-z0-9_]")


class ProfileError(Exception):
    """The dataset cannot be profiled: no such directory, or a data file that cannot be read."""


class ProfilerSettings(BaseModel):
    value_list_threshold: int = Field(default=TextMatchingConfig().value_list_threshold, ge=0)
    """A column's full value list is kept when `distinct_count <= value_list_threshold`."""
    top_values: int = Field(default=10, ge=0)
    sample_rows: int = Field(default=5, ge=0)
    ordering_max_fail_ratio: float = Field(default=0.05, ge=0, le=1)
    metadata_globs: list[str] = ["metadados/*", "metadata/*"]
    max_hint_chars: int = Field(default=8000, ge=0)
    orphan_min_overlap_ratio: float = Field(default=0.5, ge=0, le=1)
    """A column with orphan values is reported when at least this share of its distinct
    values are keys of one other file (below that, the overlap is taken as chance)."""


class ColumnProfile(BaseModel):
    name: str
    datatype: Datatype
    null_count: int
    distinct_count: int
    min: str | None = None
    """Numeric and date columns only, as stored."""
    max: str | None = None
    values: list[str] | None = None
    """Every distinct value, sorted, when `distinct_count <= value_list_threshold`."""
    top_values: list[str] | None = None
    """Otherwise the most frequent values (count desc, value asc)."""
    zero_count: int | None = None
    negative_count: int | None = None
    temporal: bool = False


class OrderingRelation(BaseModel):
    file: str
    left: str
    right: str
    """`left ≥ right` holds in `comparable_rows - failing_rows` rows."""
    failing_rows: int
    comparable_rows: int


class FileProfile(BaseModel):
    name: str
    source: str
    csv: CsvSettings
    has_header: bool
    row_count: int
    primary_key_candidates: list[str]
    columns: list[ColumnProfile]
    samples: list[dict[str, str]]
    ordering_relations: list[OrderingRelation] = []

    def column(self, name: str) -> ColumnProfile | None:
        return next((c for c in self.columns if c.name == name), None)


class FkCandidate(BaseModel):
    from_file: str
    from_column: str
    to_file: str
    to_column: str
    coverage: float
    orphans: int = 0


class OrphanColumn(BaseModel):
    """A column most of whose values are keys of another file, but not all (an anomaly)."""

    file: str
    column: str
    to_file: str
    to_column: str
    orphan_rows: int


class SameAsCandidate(BaseModel):
    file: str
    """The normalized file; it gets `same_as: <target>` in the briefing."""
    target: str
    """The denormalized file holding the same rows with names instead of keys."""
    alignment_column: str


class Anomaly(BaseModel):
    id: str
    """Stable, e.g. `tb_geral.pago.zero`, `tb_geral.empenhado_ge_liquidado`."""
    fact: str
    """A Portuguese sentence rendered by code, e.g. `pago = 0 em 36 registros.`"""


class MetadataHint(BaseModel):
    source: str
    text: str
    label: str = "hint"


class DatasetProfile(BaseModel):
    dataset_key: str
    settings: ProfilerSettings
    files: list[FileProfile]
    fk_candidates: list[FkCandidate]
    same_as_candidates: list[SameAsCandidate]
    orphan_columns: list[OrphanColumn] = []
    anomalies: list[Anomaly] = []
    metadata_hints: list[MetadataHint]
    fingerprint: str = ""
    """SHA-256 of everything above; excluded from its own hash."""

    def file(self, name: str) -> FileProfile | None:
        return next((f for f in self.files if f.name == name), None)

    def temporal_columns(self) -> list[tuple[str, ColumnProfile]]:
        return [(f.name, c) for f in self.files for c in f.columns if c.temporal]


def profile_dataset(root: Path, settings: ProfilerSettings = ProfilerSettings()) -> DatasetProfile:
    """Profiles every CSV under `root`. Raises `ProfileError` when `root` is not a directory
    or a data file cannot be read."""
    root = Path(root)
    if not root.is_dir():
        raise ProfileError(f"dataset directory not found: {root}")
    paths = sorted((p for p in root.rglob("*.csv") if p.is_file()), key=lambda p: p.relative_to(root).as_posix())
    data_paths: list[Path] = []
    hints: list[MetadataHint] = []
    for path in paths:
        rel = path.relative_to(root).as_posix()
        if any(fnmatch.fnmatch(rel, glob) for glob in settings.metadata_globs):
            hints.append(MetadataHint(source=rel, text=_decode(path.read_bytes())[0][: settings.max_hint_chars]))
        else:
            data_paths.append(path)

    names = _dataset_names([p.relative_to(root).as_posix() for p in data_paths])
    frames: dict[str, pd.DataFrame] = {}
    files: list[FileProfile] = []
    for path, name in zip(data_paths, names):
        rel = path.relative_to(root).as_posix()
        csv_settings, has_header = _sniff(path)
        try:
            frame = read_source(root, rel, csv_settings)
        except SourceReadError as exc:
            raise ProfileError(str(exc)) from exc
        frames[name] = frame
        files.append(_profile_file(name, rel, csv_settings, has_header, frame, settings))

    fks, orphans = _foreign_keys(files, frames, settings)
    same_as = _same_as(files, frames, fks)
    targets = {s.target for s in same_as}
    kept_fks = [fk for fk in fks if fk.from_file not in targets]
    fk_columns = {(fk.from_file, fk.from_column) for fk in fks} | {(o.file, o.column) for o in orphans}
    for file in files:
        file.ordering_relations = _ordering(file, frames[file.name], fk_columns, settings)

    profile = DatasetProfile(
        dataset_key=root.name,
        settings=settings,
        files=files,
        fk_candidates=kept_fks,
        same_as_candidates=same_as,
        orphan_columns=orphans,
        metadata_hints=hints,
    )
    profile.anomalies = _anomalies(profile, fk_columns)
    profile.fingerprint = profile_fingerprint(profile)
    return profile


def profile_fingerprint(profile: DatasetProfile) -> str:
    content = profile.model_dump(mode="json", exclude={"fingerprint"})
    text = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def measure_columns(file: FileProfile, fk_columns: set[tuple[str, str]]) -> list[ColumnProfile]:
    """Numeric columns that hold amounts: not a key, an FK or a time column."""
    return [
        c for c in file.columns
        if c.datatype in ("Integer", "Decimal")
        and c.name not in file.primary_key_candidates
        and (file.name, c.name) not in fk_columns
        and not c.temporal
        and c.distinct_count > 0
    ]


def granularity_of(column: ColumnProfile) -> Granularity:
    return {"Date": "day", "Timestamp": "timestamp"}.get(column.datatype, "year")  # type: ignore[return-value]


# -- files and columns -----------------------------------------------------------------


def _decode(raw: bytes) -> tuple[str, str]:
    try:
        return raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"


def _sniff(path: Path) -> tuple[CsvSettings, bool]:
    """Encoding from a strict decode of the whole file; dialect from its first 64 KiB."""
    text, encoding = _decode(path.read_bytes())
    sample = text[:_SNIFF_BYTES]
    if len(text) > _SNIFF_BYTES and "\n" in sample:
        sample = sample[: sample.rindex("\n")]  # sniff whole lines only
    sniffer = csv.Sniffer()
    try:
        dialect = sniffer.sniff(sample, delimiters=",;\t|")
        delimiter, quote = dialect.delimiter, dialect.quotechar or '"'
    except csv.Error:
        delimiter, quote = ",", '"'
    try:
        has_header = sniffer.has_header(sample)
    except csv.Error:
        has_header = True
    return CsvSettings(delimiter=delimiter, quote=quote, encoding=encoding), has_header


def _dataset_names(sources: list[str]) -> list[str]:
    stems = [Path(s).stem for s in sources]
    counts = Counter(stems)
    raw = [s.rsplit(".", 1)[0].replace("/", "__") if counts[stem] > 1 else stem for s, stem in zip(sources, stems)]
    return [_identifier(name) for name in raw]


def _identifier(name: str) -> str:
    """A schema-valid dataset name (`[A-Za-z_][A-Za-z0-9_]*`)."""
    safe = _IDENTIFIER_UNSAFE.sub("_", name)
    return f"_{safe}" if not safe or safe[0].isdigit() else safe


def _profile_file(name: str, source: str, csv_settings: CsvSettings, has_header: bool,
                  frame: pd.DataFrame, settings: ProfilerSettings) -> FileProfile:
    columns = [_profile_column(str(c), column_values(frame, str(c)), settings) for c in frame.columns]
    rows = len(frame)
    keys = [
        c.name for c in columns
        if c.null_count == 0 and c.distinct_count == rows and c.distinct_count >= 2
        and c.datatype != "Decimal"
    ]
    samples = [
        {str(k): str(v) for k, v in record.items()}
        for record in frame.head(settings.sample_rows).to_dict(orient="records")
    ]
    return FileProfile(
        name=name, source=source, csv=csv_settings, has_header=has_header, row_count=rows,
        primary_key_candidates=keys, columns=columns, samples=samples,
    )


def _profile_column(name: str, cells: list[str], settings: ProfilerSettings) -> ColumnProfile:
    values = non_missing(cells)
    datatype = _infer_type(values)
    counts = Counter(values)
    profile = ColumnProfile(
        name=name, datatype=datatype, null_count=len(cells) - len(values), distinct_count=len(counts),
    )
    key = _sort_key(datatype)
    if len(counts) <= settings.value_list_threshold:
        profile.values = sorted(counts, key=key)
    else:
        profile.top_values = [v for v, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))][: settings.top_values]
    if datatype in ("Integer", "Decimal", "Date", "Timestamp") and counts:
        ordered = sorted(counts, key=key)
        profile.min, profile.max = ordered[0], ordered[-1]
    if datatype in ("Integer", "Decimal"):
        numbers = [_number(v) for v in values]
        profile.zero_count = sum(1 for n in numbers if n == 0)
        profile.negative_count = sum(1 for n in numbers if n < 0)
    profile.temporal = datatype in ("Date", "Timestamp") or (
        datatype == "Integer" and bool(values) and all(_YEAR_RANGE[0] <= int(v) <= _YEAR_RANGE[1] for v in values)
    )
    return profile


def _infer_type(values: list[str]) -> Datatype:
    if not values:
        return "String"
    if all(_INTEGER.fullmatch(v.strip()) for v in values):
        return "Integer"
    parsed = [parse_locale_number(v) for v in values]
    if all(p is not None for p in parsed) and any(p is not None and not p.is_integer() for p in parsed):
        return "Decimal"
    if all(v.strip().casefold() in ("true", "false") for v in values):
        return "Boolean"
    if all(parse_date(v) is not None for v in values):
        return "Date"
    if all(parse_timestamp(v) is not None for v in values):
        return "Timestamp"
    return "String"


def _number(value: str) -> float:
    parsed = parse_locale_number(value)
    assert parsed is not None
    return parsed


def _sort_key(datatype: Datatype):
    if datatype in ("Integer", "Decimal"):
        return lambda v: (_number(v), v)
    if datatype == "Date":
        return lambda v: (parse_date(v) or date.min, v)
    if datatype == "Timestamp":
        return lambda v: (parse_timestamp(v) or datetime.min, v)
    return lambda v: v


# -- relations between files -----------------------------------------------------------


def _foreign_keys(files: list[FileProfile], frames: dict[str, pd.DataFrame],
                  settings: ProfilerSettings) -> tuple[list[FkCandidate], list[OrphanColumn]]:
    order = {f.name: i for i, f in enumerate(files)}
    keys = [
        (g, k, set(non_missing(column_values(frames[g.name], k))))
        for g in files for k in g.primary_key_candidates
    ]
    fks: list[FkCandidate] = []
    orphans: list[OrphanColumn] = []
    for f in files:
        for column in f.columns:
            if column.name in f.primary_key_candidates or column.distinct_count == 0:
                continue
            cells = non_missing(column_values(frames[f.name], column.name))
            distinct = set(cells)
            parents: list[tuple[float, int, int, FileProfile, str]] = []
            partial: list[tuple[int, float, int, FileProfile, str, set[str]]] = []
            for g, k, key_values in keys:
                if g.name == f.name:
                    continue
                shared_tokens = len(_tokens(column.name) & _tokens(k))
                if distinct <= key_values:
                    parents.append((len(distinct) / g.row_count, shared_tokens, -order[g.name], g, k))
                else:
                    matched = distinct & key_values
                    if len(matched) / len(distinct) >= settings.orphan_min_overlap_ratio:
                        partial.append((len(matched), len(matched) / g.row_count, -order[g.name], g, k,
                                        distinct - key_values))
            if parents:
                coverage, _, _, g, k = max(parents, key=lambda p: p[:3])
                fks.append(FkCandidate(from_file=f.name, from_column=column.name, to_file=g.name,
                                       to_column=k, coverage=round(coverage, 6)))
            elif partial:
                _, _, _, g, k, missing = max(partial, key=lambda p: p[:3])
                orphans.append(OrphanColumn(file=f.name, column=column.name, to_file=g.name, to_column=k,
                                            orphan_rows=sum(1 for v in cells if v in missing)))
    return fks, orphans


def _tokens(name: str) -> set[str]:
    return set(normalize(name).split())


def _same_as(files: list[FileProfile], frames: dict[str, pd.DataFrame],
             fks: list[FkCandidate]) -> list[SameAsCandidate]:
    """Pairs (normalized, denormalized) holding the same rows (research.md R7)."""
    found: list[SameAsCandidate] = []
    used: set[str] = set()
    for i, a in enumerate(files):
        for b in files[i + 1:]:
            if a.name in used or b.name in used or a.row_count != b.row_count or a.row_count == 0:
                continue
            directions = [
                (n, d, alignment)
                for n, d in ((a, b), (b, a))
                if (alignment := _covers(n, d, frames, fks)) is not None
            ]
            if not directions:
                continue
            if len(directions) == 2:
                # Both files rebuild each other through their keys: the denormalized one is
                # the one with more text columns (names where the other has keys).
                texts = [sum(c.datatype == "String" for c in d.columns) for _, d, _ in directions]
                if texts[0] == texts[1]:
                    continue
                directions = [directions[0] if texts[0] > texts[1] else directions[1]]
            normalized, denormalized, alignment = directions[0]
            found.append(SameAsCandidate(file=normalized.name, target=denormalized.name,
                                         alignment_column=alignment))
            used |= {normalized.name, denormalized.name}
    return found


def _covers(n: FileProfile, d: FileProfile, frames: dict[str, pd.DataFrame],
            fks: list[FkCandidate]) -> str | None:
    """The alignment column if, once rows are aligned on a key of `n`, every column of `d`
    equals a column of `n` joined with its FK parents, and every column of `n` that is not an
    FK equals a column of `d` (both files hold the same information); else `None`."""
    n_fks = [fk for fk in fks if fk.from_file == n.name]
    if not n_fks:
        return None
    n_frame, d_frame = frames[n.name], frames[d.name]
    for pk in n.primary_key_candidates:
        pk_values = column_values(n_frame, pk)
        for alignment in d.primary_key_candidates:
            d_keys = column_values(d_frame, alignment)
            if set(d_keys) != set(pk_values):
                continue
            row_of = {key: i for i, key in enumerate(pk_values)}
            order = [row_of[key] for key in d_keys]
            joined = _joined_columns(n, n_frame, n_fks, frames)
            aligned = {name: [values[i] for i in order] for name, values in joined.items()}
            d_columns = [column_values(d_frame, str(c)) for c in d_frame.columns]
            fk_columns = {fk.from_column for fk in n_fks}
            own = [aligned[f"{n.name}.{c}"] for c in n_frame.columns if str(c) not in fk_columns]
            if all(any(column == values for values in aligned.values()) for column in d_columns) and all(
                any(values == column for column in d_columns) for values in own
            ):
                return alignment
    return None


def _joined_columns(n: FileProfile, frame: pd.DataFrame, fks: list[FkCandidate],
                    frames: dict[str, pd.DataFrame]) -> dict[str, list[str]]:
    columns = {f"{n.name}.{c}": column_values(frame, str(c)) for c in frame.columns}
    for fk in fks:
        parent = frames[fk.to_file]
        index = {key: i for i, key in enumerate(column_values(parent, fk.to_column))}
        rows = [index.get(v) for v in column_values(frame, fk.from_column)]
        for c in parent.columns:
            values = column_values(parent, str(c))
            columns[f"{fk.to_file}.{c}"] = [values[r] if r is not None else "" for r in rows]
    return columns


# -- anomalies -------------------------------------------------------------------------


def _ordering(file: FileProfile, frame: pd.DataFrame, fk_columns: set[tuple[str, str]],
              settings: ProfilerSettings) -> list[OrderingRelation]:
    measures = measure_columns(file, fk_columns)
    numbers = {
        c.name: [None if is_missing(v) else parse_locale_number(v) for v in column_values(frame, c.name)]
        for c in measures
    }
    relations: list[OrderingRelation] = []
    for left, right in permutations([c.name for c in measures], 2):
        pairs = [(a, b) for a, b in zip(numbers[left], numbers[right]) if a is not None and b is not None]
        failing = sum(1 for a, b in pairs if a < b)
        if pairs and failing <= settings.ordering_max_fail_ratio * len(pairs):
            relations.append(OrderingRelation(file=file.name, left=left, right=right,
                                              failing_rows=failing, comparable_rows=len(pairs)))
    return relations


def _anomalies(profile: DatasetProfile, fk_columns: set[tuple[str, str]]) -> list[Anomaly]:
    anomalies: list[Anomaly] = []
    for file in profile.files:
        for column in measure_columns(file, fk_columns):
            if column.zero_count:
                anomalies.append(Anomaly(id=f"{file.name}.{column.name}.zero",
                                         fact=f"{column.name} = 0 em {_rows(column.zero_count)}."))
            if column.negative_count:
                anomalies.append(Anomaly(id=f"{file.name}.{column.name}.negative",
                                         fact=f"{column.name} < 0 em {_rows(column.negative_count)}."))
        for relation in file.ordering_relations:
            left, right = relation.left, relation.right
            if relation.failing_rows == 0:
                fact = f"{left} ≥ {right} em todos os {relation.comparable_rows} registros."
            else:
                holding = relation.comparable_rows - relation.failing_rows
                fact = (f"{left} ≥ {right} em {holding} de {relation.comparable_rows} registros; "
                        f"{left} < {right} em {_rows(relation.failing_rows)}.")
            anomalies.append(Anomaly(id=f"{file.name}.{left}_ge_{right}", fact=fact))
    for orphan in profile.orphan_columns:
        anomalies.append(Anomaly(
            id=f"{orphan.file}.{orphan.column}.orphans",
            fact=(f"{orphan.column} tem {_rows(orphan.orphan_rows)} com valores sem correspondência "
                  f"em {orphan.to_file}.{orphan.to_column}."),
        ))
    return anomalies


def _rows(n: int) -> str:
    return f"{n} registro" if n == 1 else f"{n} registros"
