"""merge: profiled values from code, semantics from the model, unsupported items dropped
(011 FR-025, research.md R11, SC-008). Tests are named after the US3 scenarios."""

from pathlib import Path

import pytest

from briefings.merge import merge
from briefings.profile import DatasetProfile, profile_dataset
from briefings.schema import PROFILED, Ambiguity, Briefing, Provenance, QuestionTerm, field_origins
from briefings.semantic import DatasetLevelSemantics, FieldSemantics, FileSemantics, QualityNote
from briefings.serialize import to_yaml

MINI = Path(__file__).parent.parent.parent / "fixtures" / "briefings" / "datasets" / "mini"
PROVENANCE = Provenance(generated_by="scripted")


@pytest.fixture(scope="module")
def profile() -> DatasetProfile:
    return profile_dataset(MINI)


def _dataset(**changes) -> DatasetLevelSemantics:
    base = dict(
        title="Fatos mini", description="Valores por unidade e ano.", grain="um fato por unidade e ano",
        period_field="ano", roles={"geral": "primary"}, entities=["Agência Alfa"],
        question_terms=[QuestionTerm(terms=["pago", "gasto"], field="valor_pago")],
    )
    return DatasetLevelSemantics(**{**base, **changes})


def _files(*fields: FieldSemantics, dataset: str = "geral") -> list[FileSemantics]:
    return [FileSemantics(dataset=dataset, description="Tabela geral.", fields=list(fields))]


def _merge(profile, dataset=None, files=None):
    return merge(profile, dataset or _dataset(), files if files is not None else _files(), MINI, PROVENANCE)


def _values_at(briefing: Briefing, generic_path: str) -> list:
    """Every value at a generic path like `datasets[].fields[].distinct_count`."""
    nodes: list = [briefing.model_dump(by_alias=True)]
    for part in generic_path.split("."):
        key, is_list = part.removesuffix("[]"), part.endswith("[]")
        nodes = [n.get(key) for n in nodes if isinstance(n, dict)]
        if is_list:
            nodes = [item for n in nodes for item in (n or [])]
    return nodes


def test_profiled_values_come_from_the_profile_only(profile: DatasetProfile) -> None:
    lying = FieldSemantics(
        name="valor_pago", description="Coluna com 999 valores distintos e 12345 linhas, tipo Text.",
        synonyms=["pagamento"],
    )
    result = _merge(profile, files=_files(lying))
    honest = _merge(profile, files=_files(FieldSemantics(name="valor_pago")))
    for path, origin in field_origins(Briefing).items():
        if origin is PROFILED:
            assert _values_at(result.briefing, path) == _values_at(honest.briefing, path), path
    geral = result.briefing.datasets[1]
    assert geral.row_count == 20
    pago = next(f for f in geral.fields if f.name == "valor_pago")
    assert (pago.datatype, pago.distinct_count) == ("Decimal", 18)
    assert result.briefing.coverage.period is not None
    assert (result.briefing.coverage.period.min, result.briefing.coverage.period.max) == (2010, 2014)


def test_unsupported_items_are_dropped_and_listed(profile: DatasetProfile) -> None:
    dataset = _dataset(
        period_field="codigo",
        entities=["Agência Alfa", "Agência Gama"],
        roles={"geral": "primary", "inexistente": "secondary"},
        relationship_notes={"fatos__unidades": "Use para nomes.", "fatos__nada": "x"},
        question_terms=[
            QuestionTerm(terms=["pago"], field="valor_pago"),
            QuestionTerm(terms=["x"], field="valor_gasto"),
            QuestionTerm(terms=["unidade"], field="nome_unidade"),
        ],
        quality_notes=[QualityNote(anomaly_id="geral.nada.zero", note="n")],
    )
    files = _files(
        FieldSemantics(name="nome_unidade", value_synonyms={"Agência Alfa": ["AA"], "AEB": ["agência espacial"]}),
        FieldSemantics(name="coluna_inventada", description="x"),
    )
    result = _merge(profile, dataset, files)
    kinds = {d.kind: d.location for d in result.dropped}
    assert kinds == {
        "not_temporal": "dataset.period_field",
        "entity_not_stored": "dataset.entities[1](Agência Gama)",
        "unknown_dataset": 'dataset.roles["inexistente"]',
        "unknown_relationship": 'dataset.relationship_notes["fatos__nada"]',
        "unknown_field": "dataset.question_terms[1].field",
        "non_numeric_measure": "dataset.question_terms[2].field",
        "unknown_anomaly": "dataset.quality_notes[0](geral.nada.zero)",
        "value_not_stored": 'files[0](geral).fields[0](nome_unidade).value_synonyms["AEB"]',
        "unknown_column": "files[0](geral).fields[1](coluna_inventada)",
    }
    briefing = result.briefing
    assert briefing.coverage.entities == ["Agência Alfa"]
    assert [t.field for t in briefing.question_terms] == ["valor_pago"]
    assert briefing.relationships[0].ai_context is not None
    nome = next(f for f in briefing.datasets[1].fields if f.name == "nome_unidade")
    assert nome.value_synonyms == {"Agência Alfa": ["AA"]}
    assert result.report.ok, result.report.violations


def test_synonym_collision_keeps_first_in_canonical_order_and_lists_the_drop(profile: DatasetProfile) -> None:
    files = _files(
        FieldSemantics(name="valor_empenhado", synonyms=["empenho", "Orçamento"]),
        FieldSemantics(name="valor_pago", synonyms=["orcamento", "pagamento"]),
    )
    result = _merge(profile, files=files)
    fields = {f.name: f for f in result.briefing.datasets[1].fields}
    assert fields["valor_empenhado"].ai_context.synonyms == ["empenho", "Orçamento"]  # type: ignore[union-attr]
    assert fields["valor_pago"].ai_context.synonyms == ["pagamento"]  # type: ignore[union-attr]
    [drop] = result.dropped
    assert drop.kind == "synonym_conflict"
    assert drop.location == "datasets[1](geral).fields[5](valor_pago).ai_context.synonyms[0]"
    assert result.report.ok


def test_quality_statement_is_code_fact_plus_model_note(profile: DatasetProfile) -> None:
    dataset = _dataset(quality_notes=[QualityNote(anomaly_id="fatos.valor_pago.zero", note="Ações sem pagamento no ano.")])
    quality = _merge(profile, dataset).briefing.quality
    assert quality[0] == "valor_pago = 0 em 2 registros. Ações sem pagamento no ano."
    # The same fact of the same_as pair (geral and fatos) is stated once.
    assert len(quality) == len({a.fact for a in profile.anomalies}) == 2
    assert quality[1] == "valor_empenhado ≥ valor_pago em 19 de 20 registros; valor_empenhado < valor_pago em 1 registro."


def test_primary_key_set_only_with_exactly_one_candidate(profile: DatasetProfile) -> None:
    by_name = {d.name: d for d in _merge(profile).briefing.datasets}
    assert by_name["geral"].primary_key == ["id_fato"]
    assert by_name["unidades"].primary_key is None  # id_unidade and nome_unidade are both unique


def test_relationship_names_are_from__to(profile: DatasetProfile) -> None:
    [relationship] = _merge(profile).briefing.relationships
    assert (relationship.name, relationship.from_, relationship.to) == ("fatos__unidades", "fatos", "unidades")
    assert (relationship.from_columns, relationship.to_columns) == (["fk_unidade"], ["id_unidade"])


def test_same_as_dataset_has_no_fields(profile: DatasetProfile) -> None:
    result = _merge(profile, files=_files(FieldSemantics(name="ano", description="x"), dataset="fatos"))
    fatos = next(d for d in result.briefing.datasets if d.name == "fatos")
    assert (fatos.same_as, fatos.fields) == ("geral", [])
    assert [d.kind for d in result.dropped] == ["same_as_field"]


def test_only_one_primary_role_is_kept(profile: DatasetProfile) -> None:
    result = _merge(profile, _dataset(roles={"unidades": "primary", "geral": "primary"}))
    roles = {d.name: d.role for d in result.briefing.datasets}
    assert roles == {"unidades": "primary", "geral": "secondary", "fatos": "secondary"}
    assert [d.kind for d in result.dropped] == ["duplicate_primary"]


def test_empty_semantics_still_yields_a_briefing_from_the_profile(profile: DatasetProfile) -> None:
    minimal = DatasetLevelSemantics(title="t", description="d", grain="g")
    result = merge(profile, minimal, [], MINI, PROVENANCE)
    assert [d.name for d in result.briefing.datasets] == ["unidades", "geral", "fatos"]
    assert result.briefing.coverage.period is None
    assert result.briefing.quality
    assert result.report.ok


def test_merged_briefing_of_valid_semantics_validates_clean(profile: DatasetProfile) -> None:
    files = _files(
        FieldSemantics(name="nome_unidade", description="Unidade.", synonyms=["órgão"],
                       value_synonyms={"Agência Alfa": ["AA"]}),
        FieldSemantics(name="valor_pago", unit="reais", synonyms=["pagamento"]),
    )
    dataset = _dataset(ambiguities=[Ambiguity(terms=["valor"], note="Pode ser empenhado ou pago.")])
    result = _merge(profile, dataset, files)
    assert result.report.ok, result.report.violations
    assert result.dropped == []


def test_same_output_gives_byte_identical_yaml(profile: DatasetProfile) -> None:
    assert to_yaml(_merge(profile).briefing) == to_yaml(_merge(profile).briefing)
