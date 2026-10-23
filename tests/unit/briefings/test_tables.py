"""Source reading and column helpers shared by the validator and the profiler."""

from pathlib import Path

import pandas as pd
import pytest

from briefings.schema import CsvSettings
from briefings.tables import (
    SourceReadError,
    distinct_non_missing,
    is_missing,
    is_numeric_column,
    non_missing,
    read_source,
)

DATASETS = Path(__file__).parent.parent.parent / "fixtures" / "briefings" / "datasets"


def test_reads_semicolon_latin1_with_declared_settings() -> None:
    frame = read_source(DATASETS / "semicolon_latin1", "dados.csv", CsvSettings(delimiter=";", encoding="latin-1"))
    assert list(frame.columns) == ["programa", "ano", "valor"]
    assert list(frame["programa"].unique()) == ["Educação", "Saúde", "Ciência"]
    assert frame["valor"].tolist()[0] == "10,5"


def test_every_cell_is_a_string_with_no_na_conversion(tmp_path: Path) -> None:
    (tmp_path / "t.csv").write_text("a,b\n,NA\n1,x\n", encoding="utf-8")
    frame = read_source(tmp_path, "t.csv", None)
    assert frame["a"].tolist() == ["", "1"]
    assert frame["b"].tolist() == ["NA", "x"]


def test_utf8_bom_is_stripped(tmp_path: Path) -> None:
    (tmp_path / "t.csv").write_bytes("﻿a,b\n1,2\n".encode("utf-8"))
    assert list(read_source(tmp_path, "t.csv", None).columns) == ["a", "b"]


def test_wrong_encoding_raises_the_typed_error() -> None:
    with pytest.raises(SourceReadError) as info:
        read_source(DATASETS / "semicolon_latin1", "dados.csv", CsvSettings(delimiter=";"))
    assert info.value.source == "dados.csv"
    assert "UnicodeDecodeError" in info.value.reason


def test_missing_file_raises_the_typed_error(tmp_path: Path) -> None:
    with pytest.raises(SourceReadError):
        read_source(tmp_path, "absent.csv", None)


@pytest.mark.parametrize(("value", "missing"), [("", True), ("   ", True), ("\t", True), ("0", False), ("NA", False)])
def test_is_missing(value: str, missing: bool) -> None:
    assert is_missing(value) is missing


def test_non_missing_and_distinct() -> None:
    series = pd.Series(["a", "", "b", " ", "a"])
    assert non_missing(series) == ["a", "b", "a"]
    assert distinct_non_missing(series) == {"a", "b"}


@pytest.mark.parametrize(
    ("values", "numeric"),
    [
        (["1", "2,5", "", "1.234,56"], True),
        (["1", "x"], False),
        (["", " "], False),
        (["001", "12"], True),
    ],
)
def test_is_numeric_column(values: list[str], numeric: bool) -> None:
    assert is_numeric_column(pd.Series(values)) is numeric
