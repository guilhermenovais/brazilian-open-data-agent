"""Contract tests for briefings.validate (011 contracts/validator.md, FR-005, SC-003).

Each violation test takes a valid base briefing (tests/fixtures/briefings/briefings), changes
**one** thing, validates against the matching fixture dataset, and checks exactly one
violation of that kind with its location and expected/actual values.
"""

from pathlib import Path
from typing import get_args

import pytest
import yaml

from briefings.schema import Briefing
from briefings.validator import ValidationReport, ViolationKind, validate

FIXTURES = Path(__file__).parent.parent.parent / "fixtures" / "briefings"
DATASETS = FIXTURES / "datasets"


def _base(name: str = "mini") -> dict:
    return yaml.safe_load((FIXTURES / "briefings" / f"{name}.yaml").read_text(encoding="utf-8"))


def _validate(data: dict, dataset: str = "mini") -> ValidationReport:
    return validate(Briefing.model_validate(data), DATASETS / dataset)


def _only(report: ValidationReport, kind: str):
    assert [v.kind for v in report.violations] == [kind], report.violations
    return report.violations[0]


def _geral_field(data: dict, name: str) -> dict:
    return next(f for f in data["datasets"][0]["fields"] if f["name"] == name)


# -- one test per violation kind --------------------------------------------------------


def test_missing_source() -> None:
    data = _base()
    data["datasets"][2]["source"] = "dimensoes/ausente.csv"
    violation = _only(_validate(data), "missing_source")
    assert violation.location == "datasets[2](unidades).source"
    assert violation.actual == "dimensoes/ausente.csv"
    assert violation.expected is None


def test_unreadable_source() -> None:
    data = _base()
    data["datasets"][2]["csv"] = {"encoding": "ascii"}
    violation = _only(_validate(data), "unreadable_source")
    assert violation.location == "datasets[2](unidades).source"
    assert isinstance(violation.actual, str) and "UnicodeDecodeError" in violation.actual


@pytest.mark.parametrize(
    ("mutate", "location", "name"),
    [
        (lambda d: d["datasets"][1].update(same_as="ausente"), "datasets[1](fatos).same_as", "ausente"),
        (lambda d: d["relationships"][0].update({"from": "ausente"}), "relationships[0](fatos__unidades).from", "ausente"),
        (lambda d: d["relationships"][0].update(to="ausente"), "relationships[0](fatos__unidades).to", "ausente"),
    ],
    ids=["same_as", "relationship_from", "relationship_to"],
)
def test_unknown_dataset(mutate, location: str, name: str) -> None:
    data = _base()
    mutate(data)
    violation = _only(_validate(data), "unknown_dataset")
    assert violation.location == location
    assert violation.actual == name


@pytest.mark.parametrize(
    ("mutate", "location"),
    [
        (lambda d: d["datasets"][0]["fields"][1].update(name="nome_unidad"), "datasets[0](geral).fields[1](nome_unidad)"),
        (lambda d: d["datasets"][2].update(primary_key=["id_unidad"]), "datasets[2](unidades).primary_key[0](id_unidad)"),
        (lambda d: d["relationships"][0].update(from_columns=["fk_unidad"]), "relationships[0](fatos__unidades).from_columns[0](fk_unidad)"),
        (lambda d: d["relationships"][0].update(to_columns=["id_unidad"]), "relationships[0](fatos__unidades).to_columns[0](id_unidad)"),
    ],
    ids=["field", "primary_key", "from_columns", "to_columns"],
)
def test_unknown_column(mutate, location: str) -> None:
    data = _base()
    mutate(data)
    violation = _only(_validate(data), "unknown_column")
    assert violation.location == location
    assert violation.actual == location.rsplit("(", 1)[1].rstrip(")")


@pytest.mark.parametrize(
    ("mutate", "location"),
    [
        (lambda d: d["question_terms"][0].update(field="valor_gasto"), "question_terms[0].field"),
        (lambda d: d["coverage"]["period"].update(field="exercicio"), "coverage.period.field"),
    ],
    ids=["question_term", "period"],
)
def test_unknown_field(mutate, location: str) -> None:
    data = _base()
    mutate(data)
    violation = _only(_validate(data), "unknown_field")
    assert violation.location == location


def test_value_not_stored() -> None:
    data = _base()
    _geral_field(data, "nome_unidade")["value_synonyms"]["AEB"] = ["agência espacial"]
    violation = _only(_validate(data), "value_not_stored")
    assert violation.location == 'datasets[0](geral).fields[1](nome_unidade).value_synonyms["AEB"]'
    assert violation.actual == "AEB"


@pytest.mark.parametrize("key", ["agência alfa", "Agencia Alfa"])
def test_value_synonym_key_differing_only_in_case_or_accents_is_not_stored(key: str) -> None:
    data = _base()
    field = _geral_field(data, "nome_unidade")
    field["value_synonyms"] = {key: ["AA"]}
    violation = _only(_validate(data), "value_not_stored")
    assert violation.actual == key


def test_non_numeric_measure() -> None:
    data = _base()
    data["question_terms"][0]["field"] = "nome_unidade"
    violation = _only(_validate(data), "non_numeric_measure")
    assert violation.location == "question_terms[0].field"
    assert violation.actual == "nome_unidade"


def test_row_count_mismatch() -> None:
    data = _base()
    data["datasets"][0]["row_count"] = 19
    violation = _only(_validate(data), "row_count_mismatch")
    assert violation.location == "datasets[0](geral).row_count"
    assert (violation.expected, violation.actual) == (20, 19)


def test_distinct_count_mismatch() -> None:
    data = _base()
    _geral_field(data, "valor_pago")["distinct_count"] = 20
    violation = _only(_validate(data), "distinct_count_mismatch")
    assert violation.location == "datasets[0](geral).fields[5](valor_pago).distinct_count"
    assert (violation.expected, violation.actual) == (18, 20)


@pytest.mark.parametrize(("bound", "stated", "data_value"), [("min", 2009, 2010), ("max", 2015, 2014)])
def test_period_mismatch(bound: str, stated: int, data_value: int) -> None:
    data = _base()
    data["coverage"]["period"][bound] = stated
    violation = _only(_validate(data), "period_mismatch")
    assert violation.location == f"coverage.period.{bound}"
    assert (violation.expected, violation.actual) == (data_value, stated)


def test_synonym_conflict_between_two_fields() -> None:
    data = _base()
    _geral_field(data, "valor_empenhado")["ai_context"]["synonyms"].append("pagamento")
    violation = _only(_validate(data), "synonym_conflict")
    # valor_empenhado (fields[4]) claims it first; valor_pago's own synonym is the collision.
    assert violation.location == "datasets[0](geral).fields[5](valor_pago).ai_context.synonyms[0]"
    assert "valor_empenhado" in violation.message and "valor_pago" in violation.message
    assert violation.actual == "pagamento"


def test_synonym_conflict_after_normalization() -> None:
    data = _base()
    _geral_field(data, "valor_pago")["ai_context"]["synonyms"].append("Orçamento")
    _geral_field(data, "valor_empenhado")["ai_context"]["synonyms"].append("orcamento")
    violation = _only(_validate(data), "synonym_conflict")
    assert "valor_pago" in violation.message and "valor_empenhado" in violation.message


def test_synonym_conflict_with_a_question_term() -> None:
    data = _base()
    _geral_field(data, "valor_empenhado")["ai_context"]["synonyms"].append("Gasto")
    violation = _only(_validate(data), "synonym_conflict")
    assert violation.location == "question_terms[0].terms[1]"


def test_entity_not_stored() -> None:
    data = _base()
    data["coverage"]["entities"] = ["Agência Gama"]
    violation = _only(_validate(data), "entity_not_stored")
    assert violation.location == "coverage.entities[0](Agência Gama)"
    assert violation.actual == "Agência Gama"


def test_every_violation_kind_has_a_test() -> None:
    tested = {name.removeprefix("test_") for name in globals() if name.startswith("test_")}
    for kind in get_args(ViolationKind):
        assert any(t.startswith(kind) for t in tested), kind


# -- guarantees -------------------------------------------------------------------------


def _many_errors() -> dict:
    data = _base()
    data["coverage"]["entities"] = ["Agência Gama"]
    data["datasets"][0]["row_count"] = 19
    _geral_field(data, "nome_unidade")["value_synonyms"]["AEB"] = ["x"]
    data["relationships"][0]["to"] = "ausente"
    data["question_terms"][0]["field"] = "nome_unidade"
    return data


def test_all_violations_reported_at_once() -> None:
    kinds = {v.kind for v in _validate(_many_errors()).violations}
    assert {"entity_not_stored", "row_count_mismatch", "value_not_stored", "unknown_dataset",
            "non_numeric_measure"} <= kinds


def test_violations_follow_briefing_traversal_order() -> None:
    kinds = [v.kind for v in _validate(_many_errors()).violations]
    assert kinds == [
        "entity_not_stored", "row_count_mismatch", "value_not_stored", "unknown_dataset",
        "non_numeric_measure",
    ]
    assert kinds == [v.kind for v in _validate(_many_errors()).violations]


def test_every_violation_location_names_indexes_and_names() -> None:
    for violation in _validate(_many_errors()).violations:
        if violation.location.startswith(("datasets", "relationships")):
            assert "[" in violation.location and "(" in violation.location, violation.location


def test_same_as_dataset_without_fields_is_valid_and_its_relationship_columns_are_checked_against_its_csv_header() -> None:
    data = _base()
    assert "fields" not in data["datasets"][1]
    assert _validate(data).ok
    data["relationships"][0]["from_columns"] = ["nome_unidade"]  # a geral column, not a fatos one
    violation = _only(_validate(data), "unknown_column")
    assert violation.location.startswith("relationships[0]")


def test_question_term_resolves_through_same_as_target_fields() -> None:
    data = _base()
    data["datasets"][0]["source"] = "geral/ausente.csv"
    data["coverage"]["period"]["min"] = 2009
    data["question_terms"][0]["field"] = "codigo"
    # geral cannot be read, yet `ano` and `codigo` are still checked through fatos, which
    # declares geral's fields by `same_as` and has those columns.
    kinds = [v.kind for v in _validate(data).violations]
    assert kinds == ["period_mismatch", "missing_source"]
    data["question_terms"][0]["field"] = "fk_unidade"  # a fatos column no dataset declares
    assert "unknown_field" in [v.kind for v in _validate(data).violations]


def test_single_file_dataset_without_relationships_is_valid() -> None:
    assert _validate(_base("single_file"), "single_file").ok


def test_semicolon_latin1_dataset_validates_cleanly_when_declared() -> None:
    data = _base("semicolon_latin1")
    assert _validate(data, "semicolon_latin1").ok
    del data["datasets"][0]["csv"]
    kinds = {v.kind for v in _validate(data, "semicolon_latin1").violations}
    assert kinds & {"unreadable_source", "unknown_column"}


def test_optional_profiled_fields_are_checked_only_when_present() -> None:
    data = _base()
    for dataset in data["datasets"]:
        dataset.pop("row_count", None)
        dataset.pop("primary_key", None)
        for field in dataset.get("fields", []):
            field.pop("distinct_count", None)
    assert _validate(data).ok


def test_period_compares_year_like_integers_as_integers_and_iso_date_text_as_dates(tmp_path: Path) -> None:
    data = _base()
    data["coverage"]["period"]["min"] = "2010"
    assert _validate(data).ok

    (tmp_path / "datas.csv").write_text("dia,valor\n05/01/2020,1\n2020-01-31,2\n", encoding="utf-8")
    dated = {
        "version": "1", "name": "datas", "title": "t", "description": "d",
        "coverage": {"grain": "g", "period": {"field": "dia", "min": "2020-01-05", "max": "31/01/2020", "granularity": "day"}},
        "datasets": [{"name": "datas", "source": "datas.csv", "role": "primary",
                      "fields": [{"name": "dia", "datatype": "Date"}, {"name": "valor", "datatype": "Integer"}]}],
        "provenance": {"generated_by": "manual"},
    }
    assert validate(Briefing.model_validate(dated), tmp_path).ok
    dated["coverage"]["period"]["min"] = "2020-01-06"
    violation = _only(validate(Briefing.model_validate(dated), tmp_path), "period_mismatch")
    assert violation.expected == "2020-01-05"


@pytest.mark.parametrize("name", ["mini", "semicolon_latin1", "single_file"])
def test_valid_base_briefings_have_zero_violations(name: str) -> None:
    report = _validate(_base(name), name)
    assert report.ok, report.violations
    assert report.dataset_key == name
