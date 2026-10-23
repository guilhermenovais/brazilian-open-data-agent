"""load_briefing: YAML and schema errors name the file and every path (011 FR-006,
contracts/validator.md Guarantee 8)."""

from datetime import date, datetime
from pathlib import Path

import pytest
import yaml

from briefings.loader import BriefingSchemaError, UnknownSchemaVersionError, load_briefing
from briefings.schema import AIContext

FIXTURES = Path(__file__).parent.parent.parent / "fixtures" / "briefings" / "briefings"


def _mini() -> dict:
    return yaml.safe_load((FIXTURES / "mini.yaml").read_text(encoding="utf-8"))


def _write(tmp_path: Path, data: dict | str, name: str = "mini") -> Path:
    path = tmp_path / f"{name}.yaml"
    text = data if isinstance(data, str) else yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    path.write_text(text, encoding="utf-8")
    return path


def _paths(exc: BriefingSchemaError) -> list[str]:
    return [path for path, _ in exc.errors]


def test_valid_fixture_loads() -> None:
    briefing = load_briefing(FIXTURES / "mini.yaml")
    assert briefing.name == "mini"
    assert briefing.datasets[1].same_as == "geral"


def test_yaml_syntax_error_names_file_and_line_col(tmp_path: Path) -> None:
    path = _write(tmp_path, "version: '1'\nname: [mini\n")
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(path)
    assert info.value.file == path
    assert str(path) in str(info.value)
    [(position, message)] = info.value.errors
    line, col = position.split(":")
    assert line.isdigit() and col.isdigit()
    assert "YAML" in message


def test_missing_required_key_has_its_path(tmp_path: Path) -> None:
    data = _mini()
    del data["datasets"][0]["source"]
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, data))
    assert "datasets[0].source" in _paths(info.value)


def test_wrong_type_has_its_path(tmp_path: Path) -> None:
    data = _mini()
    data["datasets"][0]["fields"][3]["datatype"] = "Text"
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, data))
    assert "datasets[0].fields[3].datatype" in _paths(info.value)
    assert "datasets[0].fields[3].datatype" in str(info.value)


def test_several_schema_errors_are_listed_together(tmp_path: Path) -> None:
    data = _mini()
    del data["datasets"][0]["source"]
    data["datasets"][0]["fields"][3]["datatype"] = "Text"
    del data["title"]
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, data))
    paths = _paths(info.value)
    assert {"datasets[0].source", "datasets[0].fields[3].datatype", "title"} <= set(paths)


def test_unknown_top_level_key_fails(tmp_path: Path) -> None:
    data = _mini()
    data["metrics"] = []
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, data))
    assert "metrics" in _paths(info.value)


def test_unknown_version_is_checked_before_full_validation(tmp_path: Path) -> None:
    path = _write(tmp_path, {"version": "2", "name": "mini"})
    with pytest.raises(UnknownSchemaVersionError) as info:
        load_briefing(path)
    assert info.value.version == "2"
    assert info.value.known == ["1"]
    assert "'2'" in str(info.value)


@pytest.mark.parametrize("raw_key", ["001", "2026-09-18"])
def test_unquoted_number_or_date_as_value_synonym_key_is_a_schema_error(tmp_path: Path, raw_key: str) -> None:
    text = (FIXTURES / "mini.yaml").read_text(encoding="utf-8").replace("      Agência Alfa:\n", f"      {raw_key}:\n")
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, text))
    assert any(p.startswith("datasets[0].fields[1].value_synonyms") for p in _paths(info.value))


def test_quoted_number_as_value_synonym_key_loads(tmp_path: Path) -> None:
    text = (FIXTURES / "mini.yaml").read_text(encoding="utf-8").replace("      Agência Alfa:\n", "      '001':\n")
    briefing = load_briefing(_write(tmp_path, text))
    assert "001" in briefing.datasets[0].fields[1].value_synonyms


@pytest.mark.parametrize("raw_entity", ["001", "2026-09-18"])
def test_unquoted_number_or_date_as_entity_is_a_schema_error(tmp_path: Path, raw_entity: str) -> None:
    text = (FIXTURES / "mini.yaml").read_text(encoding="utf-8").replace("  - Agência Alfa\n", f"  - {raw_entity}\n")
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, text))
    assert "coverage.entities[0]" in _paths(info.value)


def test_plain_string_ai_context_loads_as_instructions(tmp_path: Path) -> None:
    data = _mini()
    data["ai_context"] = "texto"
    briefing = load_briefing(_write(tmp_path, data))
    assert briefing.ai_context == AIContext(instructions="texto")


def test_name_must_equal_file_stem(tmp_path: Path) -> None:
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, _mini(), name="outro"))
    assert _paths(info.value) == ["name"]


def test_two_primary_datasets_fail(tmp_path: Path) -> None:
    data = _mini()
    data["datasets"][2]["role"] = "primary"
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, data))
    assert "datasets" in _paths(info.value)


def test_same_as_pointing_to_itself_fails(tmp_path: Path) -> None:
    data = _mini()
    data["datasets"][1]["same_as"] = "fatos"
    with pytest.raises(BriefingSchemaError):
        load_briefing(_write(tmp_path, data))


def test_same_as_pointing_to_an_entry_with_same_as_fails(tmp_path: Path) -> None:
    data = _mini()
    data["datasets"][2]["same_as"] = "fatos"
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, data))
    assert "datasets" in _paths(info.value)


def test_empty_fields_without_same_as_fails(tmp_path: Path) -> None:
    data = _mini()
    data["datasets"][2]["fields"] = []
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, data))
    assert "datasets[2]" in _paths(info.value)


@pytest.mark.parametrize(
    ("mutate", "path"),
    [
        (lambda d: d["datasets"][2].update(name="geral"), "datasets"),
        (lambda d: d["datasets"][2].update(source="geral/geral.csv"), "datasets"),
        (lambda d: d["datasets"][0]["fields"][1].update(name="id_fato"), "datasets[0].fields"),
        (lambda d: d["relationships"].append(dict(d["relationships"][0])), "relationships"),
    ],
    ids=["dataset_name", "dataset_source", "field_name", "relationship_name"],
)
def test_duplicates_fail(tmp_path: Path, mutate, path: str) -> None:
    data = _mini()
    mutate(data)
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, data))
    assert path in _paths(info.value)


def test_relationship_column_lists_must_have_the_same_length(tmp_path: Path) -> None:
    data = _mini()
    data["relationships"][0]["to_columns"] = ["id_unidade", "nome_unidade"]
    with pytest.raises(BriefingSchemaError) as info:
        load_briefing(_write(tmp_path, data))
    assert "relationships[0]" in _paths(info.value)


@pytest.mark.parametrize("value", [date(2026, 9, 18), datetime(2026, 9, 18, 12, 30)])
def test_profiled_at_accepts_date_and_datetime(tmp_path: Path, value: date) -> None:
    data = _mini()
    data["provenance"]["profiled_at"] = value
    briefing = load_briefing(_write(tmp_path, data))
    assert briefing.provenance.profiled_at == value
