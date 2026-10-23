"""to_yaml: the canonical serialized form of a briefing (011 research.md R3)."""

from pathlib import Path

import yaml

from briefings.loader import load_briefing
from briefings.schema import Briefing
from briefings.serialize import to_yaml

FIXTURES = Path(__file__).parent.parent.parent / "fixtures" / "briefings" / "briefings"


def _mini() -> Briefing:
    return load_briefing(FIXTURES / "mini.yaml")


def _round_trip(briefing: Briefing, tmp_path: Path) -> Briefing:
    path = tmp_path / f"{briefing.name}.yaml"
    path.write_text(to_yaml(briefing), encoding="utf-8")
    return load_briefing(path)


def test_top_level_keys_follow_declaration_order() -> None:
    data = _mini().model_dump(by_alias=True)
    data.update(ai_context={"instructions": "x"}, ambiguities=[{"terms": ["a"], "note": "n"}])
    briefing = Briefing.model_validate(data)
    keys = list(yaml.safe_load(to_yaml(briefing)).keys())
    assert keys == [
        "version", "name", "title", "description", "ai_context", "coverage", "datasets",
        "relationships", "question_terms", "ambiguities", "quality", "provenance",
    ]


def test_from_is_written_as_from() -> None:
    text = to_yaml(_mini())
    assert "  from: fatos\n" in text
    assert "from_:" not in text


def test_unicode_is_kept_as_is() -> None:
    text = to_yaml(_mini())
    assert "Agência Alfa" in text
    assert "\\x" not in text and "\\u" not in text


def test_number_like_strings_are_quoted_and_round_trip(tmp_path: Path) -> None:
    briefing = _mini()
    field = briefing.datasets[0].fields[1]
    field.value_synonyms = {"001": ["um"], "2012": ["ano"]}
    text = to_yaml(briefing)
    assert "'001':" in text and "'2012':" in text
    assert _round_trip(briefing, tmp_path) == briefing


def test_none_fields_are_omitted_except_reviewed_by() -> None:
    text = to_yaml(_mini())
    assert text.count("null") == 1
    assert text.endswith("  reviewed_by: null\n")


def test_long_strings_are_not_wrapped() -> None:
    briefing = _mini()
    briefing.description = " ".join(["palavra"] * 200)
    line = next(line for line in to_yaml(briefing).splitlines() if line.startswith("description:"))
    assert line.endswith("palavra")
    assert len(line) > 1000


def test_include_provenance_false_drops_provenance() -> None:
    assert "provenance" in yaml.safe_load(to_yaml(_mini()))
    assert "provenance" not in yaml.safe_load(to_yaml(_mini(), include_provenance=False))


def test_two_calls_are_byte_identical() -> None:
    assert to_yaml(_mini()) == to_yaml(_mini())


def test_fixture_files_are_in_canonical_form() -> None:
    for path in FIXTURES.glob("*.yaml"):
        assert to_yaml(load_briefing(path)) == path.read_text(encoding="utf-8"), path.name
