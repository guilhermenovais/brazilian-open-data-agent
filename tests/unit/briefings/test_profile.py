"""profile_dataset: deterministic profiling rules (011 FR-018, research.md R6, R7, SC-007)."""

import shutil
from pathlib import Path

import pytest

from briefings.profile import ProfileError, ProfilerSettings, profile_dataset

DATASETS = Path(__file__).parent.parent.parent / "fixtures" / "briefings" / "datasets"


def _profile(name: str, **settings):
    return profile_dataset(DATASETS / name, ProfilerSettings(**settings))


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# -- part 1: dialect, files and columns -------------------------------------------------


def test_semicolon_latin1_dialect_and_encoding() -> None:
    [file] = _profile("semicolon_latin1").files
    assert (file.csv.delimiter, file.csv.quote, file.csv.encoding) == (";", '"', "latin-1")
    assert file.column("programa").values == ["Ciência", "Educação", "Saúde"]  # type: ignore[union-attr]


def test_mini_files_are_comma_quote_utf8() -> None:
    for file in _profile("mini").files:
        assert (file.csv.delimiter, file.csv.quote, file.csv.encoding) == (",", '"', "utf-8")


def test_metadata_file_is_a_hint_not_a_file_profile() -> None:
    profile = _profile("mini")
    assert "metadados/metadados.csv" not in [f.source for f in profile.files]
    [hint] = profile.metadata_hints
    assert hint.source == "metadados/metadados.csv"
    assert hint.label == "hint"
    assert hint.text.startswith("id_fato;Identificador do fato")
    assert len(_profile("mini", max_hint_chars=10).metadata_hints[0].text) == 10


def test_files_are_sorted_by_path_and_named_by_stem() -> None:
    profile = _profile("mini")
    assert [f.source for f in profile.files] == ["dimensoes/unidades.csv", "geral/geral.csv", "normalizados/fatos.csv"]
    assert [f.name for f in profile.files] == ["unidades", "geral", "fatos"]


def test_colliding_stems_use_the_relative_path(tmp_path: Path) -> None:
    _write(tmp_path, "a/dados.csv", "x\n1\n2\n")
    _write(tmp_path, "b/dados.csv", "y\n1\n2\n")
    assert [f.name for f in profile_dataset(tmp_path).files] == ["a__dados", "b__dados"]


def test_column_types() -> None:
    fatos = _profile("mini").file("fatos")
    assert fatos is not None
    types = {c.name: c.datatype for c in fatos.columns}
    assert types == {
        "id_fato": "Integer", "fk_unidade": "Integer", "ano": "Integer",
        "codigo": "String", "valor_empenhado": "Decimal", "valor_pago": "Decimal",
    }


@pytest.mark.parametrize(
    ("values", "datatype"),
    [
        (["true", "False", "TRUE"], "Boolean"),
        (["2020-01-31", "05/02/2020"], "Date"),
        (["2020-01-31T10:00:00", "2020-02-01 08:30"], "Timestamp"),
        (["1", "2.5"], "Decimal"),
        (["1.5", "abc"], "String"),
        (["007", "8"], "String"),
    ],
)
def test_small_inline_type_cases(tmp_path: Path, values: list[str], datatype: str) -> None:
    _write(tmp_path, "t.csv", "c\n" + "\n".join(values) + "\n")
    [file] = profile_dataset(tmp_path).files
    assert file.columns[0].datatype == datatype


def test_float_is_never_inferred(tmp_path: Path) -> None:
    _write(tmp_path, "t.csv", "c\n1.5e3\n2.25\n")
    assert profile_dataset(tmp_path).files[0].columns[0].datatype != "Float"


def test_per_column_counts_and_ranges() -> None:
    fatos = _profile("mini").file("fatos")
    assert fatos is not None
    ano = fatos.column("ano")
    pago = fatos.column("valor_pago")
    codigo = fatos.column("codigo")
    assert ano is not None and pago is not None and codigo is not None
    assert (ano.null_count, ano.distinct_count, ano.min, ano.max) == (0, 5, "2010", "2014")
    assert (pago.distinct_count, pago.min, pago.max) == (18, "0", "6500")
    assert (codigo.min, codigo.max) == (None, None)


def test_value_list_below_and_above_threshold() -> None:
    fatos = _profile("mini", value_list_threshold=3, top_values=2).file("fatos")
    assert fatos is not None
    codigo, pago = fatos.column("codigo"), fatos.column("valor_pago")
    assert codigo is not None and pago is not None
    assert (codigo.values, codigo.top_values) == (["001", "012", "020"], None)
    assert pago.values is None
    assert pago.top_values == ["0", "1000"]  # count desc (2 each), then value asc


def test_all_empty_and_constant_columns_get_no_range_and_are_not_keys() -> None:
    [file] = _profile("single_file").files
    observacao, fonte = file.column("observacao"), file.column("fonte")
    assert observacao is not None and fonte is not None
    assert (observacao.null_count, observacao.distinct_count, observacao.min) == (8, 0, None)
    assert (fonte.distinct_count, fonte.min) == (1, None)
    assert "observacao" not in file.primary_key_candidates and "fonte" not in file.primary_key_candidates


def test_samples_are_the_first_five_rows() -> None:
    geral = _profile("mini").file("geral")
    assert geral is not None
    assert len(geral.samples) == 5
    assert geral.samples[0] == {
        "id_fato": "20", "nome_unidade": "Ministério Beta", "ano": "2014", "codigo": "012",
        "valor_empenhado": "2750.25", "valor_pago": "2700",
    }


def test_unknown_dataset_root_raises(tmp_path: Path) -> None:
    with pytest.raises(ProfileError):
        profile_dataset(tmp_path / "absent")


# -- part 2: keys, relations and anomalies ----------------------------------------------


def test_single_column_primary_key_candidates() -> None:
    profile = _profile("mini")
    assert profile.file("fatos").primary_key_candidates == ["id_fato"]  # type: ignore[union-attr]
    assert profile.file("unidades").primary_key_candidates == ["id_unidade", "nome_unidade"]  # type: ignore[union-attr]


def test_temporal_candidates() -> None:
    temporal = [(f, c.name) for f, c in _profile("mini").temporal_columns()]
    assert temporal == [("geral", "ano"), ("fatos", "ano")]


def test_fk_coverage_rule_picks_highest_coverage_parent_on_surrogate_ids() -> None:
    fks = [(fk.from_column, fk.to_file, fk.to_column, fk.coverage) for fk in _profile("surrogate_ids").fk_candidates]
    assert fks == [("fk_a", "a", "id_a", 1.0), ("fk_b", "b", "id_b", 1.0)]


def test_orphan_column_is_an_anomaly_not_an_fk() -> None:
    profile = _profile("surrogate_ids")
    assert "fk_c" not in [fk.from_column for fk in profile.fk_candidates]
    [orphan] = profile.orphan_columns
    assert (orphan.column, orphan.to_file, orphan.to_column, orphan.orphan_rows) == ("fk_c", "b", "id_b", 1)
    assert "fatos.fk_c.orphans" in [a.id for a in profile.anomalies]


def test_key_to_key_subset_is_not_an_fk() -> None:
    # unidades.id_unidade (1, 2) ⊆ fatos.id_fato (1..20), but it is unidades' own key.
    assert all(fk.from_file != "unidades" for fk in _profile("mini").fk_candidates)


def test_fk_tie_break_by_shared_name_tokens_then_path_order(tmp_path: Path) -> None:
    _write(tmp_path, "fato.csv", "id,fk_x,ref\n1,1,1\n2,2,2\n3,1,2\n")
    _write(tmp_path, "p.csv", "id_y\n1\n2\n")
    _write(tmp_path, "q.csv", "id_x\n1\n2\n")
    fks = {fk.from_column: fk.to_file for fk in profile_dataset(tmp_path).fk_candidates}
    assert fks == {"fk_x": "q", "ref": "p"}


def test_same_as_on_mini_and_relationships_from_the_target_are_not_emitted() -> None:
    profile = _profile("mini")
    [same_as] = profile.same_as_candidates
    assert (same_as.file, same_as.target, same_as.alignment_column) == ("fatos", "geral", "id_fato")
    assert [(fk.from_file, fk.from_column) for fk in profile.fk_candidates] == [("fatos", "fk_unidade")]


def test_ordering_relation_with_one_failing_row() -> None:
    fatos = _profile("mini").file("fatos")
    assert fatos is not None
    [relation] = fatos.ordering_relations
    assert (relation.left, relation.right, relation.failing_rows, relation.comparable_rows) == (
        "valor_empenhado", "valor_pago", 1, 20
    )


def test_pair_failing_more_than_the_ratio_is_not_reported() -> None:
    fatos = _profile("mini", ordering_max_fail_ratio=0.0).file("fatos")
    assert fatos is not None and fatos.ordering_relations == []


def test_zero_and_negative_counts() -> None:
    pago = _profile("mini").file("fatos").column("valor_pago")  # type: ignore[union-attr]
    assert pago is not None
    assert (pago.zero_count, pago.negative_count) == (2, 0)


def test_anomaly_ids_are_stable_and_facts_are_portuguese() -> None:
    anomalies = {a.id: a.fact for a in _profile("mini").anomalies}
    assert anomalies["fatos.valor_pago.zero"] == "valor_pago = 0 em 2 registros."
    assert anomalies["fatos.valor_empenhado_ge_valor_pago"] == (
        "valor_empenhado ≥ valor_pago em 19 de 20 registros; valor_empenhado < valor_pago em 1 registro."
    )
    assert "fatos.valor_pago.negative" not in anomalies
    assert not any(".ano." in a or ".id_fato." in a for a in anomalies)  # not measures


@pytest.mark.parametrize("name", ["mini", "semicolon_latin1", "single_file", "surrogate_ids"])
def test_profile_fingerprint_is_stable(name: str) -> None:
    first, second = _profile(name), _profile(name)
    assert first.fingerprint == second.fingerprint
    assert len(first.fingerprint) == 64


def test_fingerprint_changes_with_one_cell_or_one_setting(tmp_path: Path) -> None:
    shutil.copytree(DATASETS / "mini", tmp_path / "mini")
    base = profile_dataset(tmp_path / "mini").fingerprint
    assert profile_dataset(tmp_path / "mini", ProfilerSettings(sample_rows=4)).fingerprint != base
    path = tmp_path / "mini" / "normalizados" / "fatos.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("2750.25", "2750.26"), encoding="utf-8")
    assert profile_dataset(tmp_path / "mini").fingerprint != base
