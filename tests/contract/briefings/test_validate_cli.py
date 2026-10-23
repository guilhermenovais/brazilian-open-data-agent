"""`python -m briefings.cli validate` output and exit codes (011 contracts/validator.md)."""

import subprocess
import sys
from pathlib import Path

import yaml

from briefings.cli import main

FIXTURES = Path(__file__).parent.parent.parent / "fixtures" / "briefings"
DATASETS = str(FIXTURES / "datasets")


def _copy_mini(tmp_path: Path, mutate=None) -> Path:
    data = yaml.safe_load((FIXTURES / "briefings" / "mini.yaml").read_text(encoding="utf-8"))
    if mutate is not None:
        mutate(data)
    path = tmp_path / "mini.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def test_clean_file_prints_zero_violations_and_exits_0(capsys) -> None:
    code = main(["validate", str(FIXTURES / "briefings" / "mini.yaml"), "--datasets-root", DATASETS])
    assert code == 0
    assert capsys.readouterr().out == "0 violations\n"


def test_violations_print_one_line_each_and_exit_1(tmp_path: Path, capsys) -> None:
    def mutate(data: dict) -> None:
        data["datasets"][0]["row_count"] = 19
        data["coverage"]["entities"] = ["Agência Gama"]

    code = main(["validate", str(_copy_mini(tmp_path, mutate)), "--datasets-root", DATASETS])
    assert code == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "entity_not_stored at coverage.entities[0](Agência Gama): entity 'Agência Gama' is not "
        "a stored value of any field (expected —, actual 'Agência Gama')",
        "row_count_mismatch at datasets[0](geral).row_count: row_count is 19 but the file has "
        "20 data rows (expected 20, actual 19)",
        "2 violations",
    ]


def test_schema_error_prints_file_and_path_and_exits_2(tmp_path: Path, capsys) -> None:
    path = _copy_mini(tmp_path, lambda d: d["datasets"][0].pop("source"))
    code = main(["validate", str(path), "--datasets-root", DATASETS])
    assert code == 2
    err = capsys.readouterr().err
    assert str(path) in err
    assert "datasets[0].source" in err


def test_runs_as_a_module() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "briefings.cli", "validate", str(FIXTURES / "briefings" / "mini.yaml"),
         "--datasets-root", DATASETS],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "0 violations"
