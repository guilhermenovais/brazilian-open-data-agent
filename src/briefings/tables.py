"""Reading a source CSV and the column helpers shared by the validator and the profiler.

Cells are read as strings with no NA conversion, like `data_access`'s `CsvReader`:
`""` stays `""` and `"NA"` stays `"NA"`. A cell is *missing* when it is empty or
whitespace only. "Numeric" means what it means to the agent's query tools: every
non-missing value parses with `data_access.numeric.parse_locale_number` (research.md R5).
"""

import csv
import re
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path
from typing import cast

import pandas as pd

from briefings.schema import CsvSettings
from data_access.numeric import parse_locale_number


class SourceReadError(Exception):
    """A source file exists but cannot be parsed with the given CSV settings."""

    def __init__(self, source: str, reason: str) -> None:
        self.source = source
        self.reason = reason
        super().__init__(f"cannot read {source!r}: {reason}")


def read_source(dataset_root: Path, source: str, settings: CsvSettings | None) -> pd.DataFrame:
    """Every column as `str`. Raises `SourceReadError` for any decode or parse failure,
    and for a missing file."""
    settings = settings or CsvSettings()
    # `utf-8-sig` strips a BOM, so the first header name never starts with "\ufeff".
    is_utf8 = settings.encoding.lower().replace("_", "-") in ("utf-8", "utf8")
    encoding = "utf-8-sig" if is_utf8 else settings.encoding
    try:
        return pd.read_csv(
            Path(dataset_root) / source,
            dtype=str,
            keep_default_na=False,
            sep=settings.delimiter,
            quotechar=settings.quote,
            encoding=encoding,
        )
    except (OSError, UnicodeError, LookupError, ValueError, csv.Error) as exc:
        # pandas' ParserError and EmptyDataError are ValueError subclasses.
        raise SourceReadError(source, f"{type(exc).__name__}: {exc}") from exc


def is_missing(value: str) -> bool:
    return not value.strip()


def non_missing(series: Iterable[str]) -> list[str]:
    return [v for v in series if not is_missing(v)]


def distinct_non_missing(series: Iterable[str]) -> set[str]:
    return set(non_missing(series))


def is_numeric_column(series: Iterable[str]) -> bool:
    """True when there is at least one non-missing value and every one parses as a number."""
    values = non_missing(series)
    return bool(values) and all(parse_locale_number(v) is not None for v in values)


_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_BR_DATE = re.compile(r"\d{2}/\d{2}/\d{4}")


def parse_date(value: str) -> date | None:
    """An ISO `YYYY-MM-DD` or Brazilian `DD/MM/YYYY` date, else `None`."""
    value = value.strip()
    try:
        if _ISO_DATE.fullmatch(value):
            return date.fromisoformat(value)
        if _BR_DATE.fullmatch(value):
            day, month, year = value.split("/")
            return date(int(year), int(month), int(day))
    except ValueError:
        return None
    return None


def parse_timestamp(value: str) -> datetime | None:
    """An ISO datetime with a time part (`2020-01-31T10:00:00`, `2020-01-31 10:00`), else `None`."""
    value = value.strip()
    if len(value) <= 10:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def column_values(frame: pd.DataFrame, name: str) -> list[str]:
    """The cells of one column, in row order."""
    return cast(pd.Series, frame[name]).tolist()
