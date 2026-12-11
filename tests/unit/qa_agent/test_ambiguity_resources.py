"""Unit tests for the ambiguity check's resources (specs/012-measure-ambiguity-check/
contracts/check-resources.md and data-model.md): loaders, config and vocabulary validation,
the rules the shipped files must satisfy, and byte-parity of the rendered check calls with
the frozen prototype (`tests/fixtures/qa_agent/frozen_check_v3.json`).
"""

import csv
import json
import re
from pathlib import Path

import pydantic
import pytest

from data_access.text_matching import normalize
from qa_agent import ambiguity
from qa_agent.ambiguity import (
    AmbiguityCheckConfig,
    CheckVocabulary,
    CheckVocabularyNotFoundError,
    FileCheckVocabularySource,
    load_check_prompts,
    load_words,
)

_ROOT = Path(__file__).resolve().parents[3]
_BRIEFINGS = _ROOT / "data" / "briefings"
_KEY = "orcamentos-aeb-csv"
_BRIEFING_TEXT = (_BRIEFINGS / f"{_KEY}.md").read_text(encoding="utf-8")
_SIDECAR = json.loads(
    (_BRIEFINGS / f"{_KEY}.ambiguity.json").read_text(encoding="utf-8")
)
_RESOURCES = Path(ambiguity.__file__).parent / "ambiguity_resources"
_GENERIC_FILES = [_RESOURCES / "words_pt_v1.json", _RESOURCES / "check_prompts_v1.json"]
_FROZEN = json.loads(
    (_ROOT / "tests" / "fixtures" / "qa_agent" / "frozen_check_v3.json").read_text(
        encoding="utf-8"
    )
)
_SLOT = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_HEADING = _SIDECAR["measure_section_heading"]


def _vocabulary(**overrides: object) -> CheckVocabulary:
    return CheckVocabulary.model_validate({**_SIDECAR, **overrides})


def _real_calls() -> tuple:
    return ambiguity.render_check_calls(
        load_check_prompts("v1"),
        FileCheckVocabularySource(_BRIEFINGS).get(_KEY),
        _BRIEFING_TEXT,
    )


def _dataset_columns() -> set[str]:
    columns: set[str] = set()
    for path in (_ROOT / "data" / "datasets" / _KEY).rglob("*.csv"):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            header = handle.readline()
        dialect = csv.Sniffer().sniff(header, delimiters=",;")
        cells = next(csv.reader([header], dialect))
        columns |= {c.strip() for c in cells if re.fullmatch(r"\w+", c.strip())}
    return columns


def _slots_in(value: object) -> set[str]:
    if isinstance(value, str):
        return set(_SLOT.findall(value))
    if isinstance(value, dict):
        return set().union(*(_slots_in(v) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(_slots_in(v) for v in value))
    return set()


# --- loaders and config ---------------------------------------------------------------


def test_load_words_pt_v1() -> None:
    words = load_words("pt_v1")
    assert words.indefinite
    assert words.demonstrative
    assert words.list_joiner.join(["a", "b", "c"]) == "a, b ou c"


def test_load_check_prompts_v1() -> None:
    prompts = load_check_prompts("v1")
    assert prompts.measure.tool_name
    assert prompts.reference.tool_name


def test_config_defaults_are_valid() -> None:
    config = AmbiguityCheckConfig()
    assert config.enabled
    assert (config.prompts, config.words) == ("v1", "pt_v1")


def test_config_rejects_unknown_prompts() -> None:
    with pytest.raises(pydantic.ValidationError):
        AmbiguityCheckConfig(prompts="v9")


def test_config_rejects_unknown_words() -> None:
    with pytest.raises(pydantic.ValidationError):
        AmbiguityCheckConfig(words="xx")


def test_file_source_reads_real_sidecar() -> None:
    vocabulary = FileCheckVocabularySource(_BRIEFINGS).get(_KEY)
    assert vocabulary.measure_section_heading == _HEADING
    assert vocabulary == _vocabulary()


def test_file_source_missing_key_raises(tmp_path: Path) -> None:
    with pytest.raises(CheckVocabularyNotFoundError) as excinfo:
        FileCheckVocabularySource(tmp_path).get("nao-existe")
    assert excinfo.value.key == "nao-existe"


# --- vocabulary validation ------------------------------------------------------------


def test_vocabulary_forbids_extra_key() -> None:
    with pytest.raises(pydantic.ValidationError):
        _vocabulary(extra_key="x")


def test_vocabulary_ambiguous_wordings_need_two_measure_names() -> None:
    with pytest.raises(pydantic.ValidationError):
        _vocabulary(measure_names=["valor pago"])


def test_vocabulary_without_ambiguous_wordings_allows_fewer_measure_names() -> None:
    vocabulary = _vocabulary(ambiguous_wordings=[], measure_names=[])
    assert vocabulary.ambiguous_normalized == frozenset()


def test_vocabulary_entity_fields_need_names_source_and_period_field() -> None:
    with pytest.raises(pydantic.ValidationError):
        _vocabulary(names_source=None)
    with pytest.raises(pydantic.ValidationError):
        _vocabulary(period_field=None)


def test_vocabulary_without_entity_fields_needs_no_names_source() -> None:
    vocabulary = _vocabulary(entity_fields=[], names_source=None, period_field=None)
    assert vocabulary.nouns_normalized == frozenset()


def test_vocabulary_normalized_sets_are_derived() -> None:
    vocabulary = _vocabulary(
        ambiguous_wordings=["Orçamento", "Valor do Orçamento"],
        entity_fields=[{"field": "f", "label": "ação", "nouns": ["Ação", "Ações"]}],
    )
    assert vocabulary.ambiguous_normalized == {
        normalize("Orçamento"),
        normalize("Valor do Orçamento"),
    }
    assert vocabulary.nouns_normalized == {normalize("Ação"), normalize("Ações")}


# --- shipped-file rules ---------------------------------------------------------------


def test_reply_templates_contain_no_digit() -> None:
    replies = load_words("pt_v1").replies
    for template in (replies.ask_subject, replies.ask_measure, replies.ask_entity):
        assert not re.search(r"\d", template)


def test_reply_templates_use_only_their_slot() -> None:
    replies = load_words("pt_v1").replies
    assert _slots_in(replies.ask_measure) == {"measures"}
    assert _slots_in(replies.ask_entity) == {"labels"}
    assert _slots_in(replies.ask_subject) == set()
    for template in (replies.ask_subject, replies.ask_measure, replies.ask_entity):
        remainder = _SLOT.sub("", template)
        assert "{" not in remainder and "}" not in remainder


@pytest.mark.parametrize("path", _GENERIC_FILES, ids=lambda p: p.name)
def test_generic_file_names_no_agency(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert "AEB" not in text
    assert "MCTIC" not in text


@pytest.mark.parametrize("path", _GENERIC_FILES, ids=lambda p: p.name)
def test_generic_file_names_no_dataset_column(path: Path) -> None:
    columns = _dataset_columns()
    assert {"data_ano", "nome_acao", "pago"} <= columns
    text = path.read_text(encoding="utf-8")
    found = [
        c
        for c in columns
        if re.search(rf"(?<!\w){re.escape(c)}(?!\w)", text, re.IGNORECASE)
    ]
    assert found == []


def test_sidecar_provides_every_prompt_slot() -> None:
    raw = json.loads((_RESOURCES / "check_prompts_v1.json").read_text(encoding="utf-8"))
    used = _slots_in(raw) - {"measure_section"}
    assert used
    assert used <= set(_SIDECAR["prompt_slots"])


# --- rendering ------------------------------------------------------------------------


def test_cut_measure_section_takes_text_up_to_next_heading() -> None:
    briefing = "# T\n\n## Antes\nx\n\n## Alvo\nlinha 1\nlinha 2\n\n## Depois\ny\n"
    assert ambiguity.cut_measure_section(briefing, "Alvo") == "linha 1\nlinha 2\n"


def test_cut_measure_section_missing_heading_raises() -> None:
    briefing = "# T\n\n## Outro\ntexto\n\n## Fim\n"
    with pytest.raises(ambiguity.CheckRenderError):
        ambiguity.cut_measure_section(briefing, _HEADING)


def test_render_missing_heading_raises() -> None:
    briefing = "# T\n\n## Outro\ntexto\n\n## Fim\n"
    with pytest.raises(ambiguity.CheckRenderError):
        ambiguity.render_check_calls(load_check_prompts("v1"), _vocabulary(), briefing)


def test_render_leftover_slot_raises() -> None:
    slots = dict(_SIDECAR["prompt_slots"])
    del slots["domain_summary"]
    with pytest.raises(ambiguity.CheckRenderError):
        ambiguity.render_check_calls(
            load_check_prompts("v1"), _vocabulary(prompt_slots=slots), _BRIEFING_TEXT
        )


def test_render_keeps_literal_brace_in_slot_value() -> None:
    slots = {**_SIDECAR["prompt_slots"], "domain_summary": "chave { aberta"}
    _, reference = ambiguity.render_check_calls(
        load_check_prompts("v1"), _vocabulary(prompt_slots=slots), _BRIEFING_TEXT
    )
    assert "base de dados de chave { aberta. " in reference.system


def test_render_returns_check_calls() -> None:
    measure, reference = _real_calls()
    assert isinstance(measure, ambiguity.CheckCall)
    assert isinstance(reference, ambiguity.CheckCall)


# --- byte-parity with the frozen prototype: measure call (T013) -------------------------


def test_parity_measure_system() -> None:
    measure, _ = _real_calls()
    assert measure.system == _FROZEN["SYS1"]


def test_parity_measure_tool() -> None:
    measure, _ = _real_calls()
    assert measure.tool_name == _FROZEN["measure_tool_name"]
    assert measure.tool_description == _FROZEN["measure_tool_description"]


def test_parity_measure_schema() -> None:
    measure, _ = _real_calls()
    assert measure.output_model.model_json_schema() == _FROZEN["measure_schema"]


def test_parity_ambiguous_wordings() -> None:
    vocabulary = FileCheckVocabularySource(_BRIEFINGS).get(_KEY)
    assert vocabulary.ambiguous_normalized == set(_FROZEN["AMBIG"])


# --- byte-parity with the frozen prototype: reference call (T032) -----------------------


def test_parity_reference_system() -> None:
    _, reference = _real_calls()
    assert reference.system == _FROZEN["SYS2"]


def test_parity_reference_tool() -> None:
    _, reference = _real_calls()
    assert reference.tool_name == _FROZEN["reference_tool_name"]
    assert reference.tool_description == _FROZEN["reference_tool_description"]


def test_parity_reference_schema() -> None:
    _, reference = _real_calls()
    assert reference.output_model.model_json_schema() == _FROZEN["reference_schema"]


def test_parity_nouns() -> None:
    vocabulary = FileCheckVocabularySource(_BRIEFINGS).get(_KEY)
    assert vocabulary.nouns_normalized == set(_FROZEN["NOUNS"])


def test_parity_words() -> None:
    words = load_words("pt_v1")
    assert set(words.demonstrative) == set(_FROZEN["DEMONST"])
    assert set(words.indefinite) == set(_FROZEN["INDEF"])


def test_parity_entity_fields() -> None:
    vocabulary = FileCheckVocabularySource(_BRIEFINGS).get(_KEY)
    assert sorted(f.field for f in vocabulary.entity_fields) == _FROZEN["FIELDS"]
