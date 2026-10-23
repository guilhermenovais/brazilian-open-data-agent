"""The manual AEB briefing is structured, valid and keeps its MCT/MCTI facts (011 SC-001,
contracts/validator.md Guarantee 9). Runs against the real dataset, in CI."""

from pathlib import Path

from briefings.loader import load_briefing
from briefings.validator import validate

REPO_ROOT = Path(__file__).parent.parent.parent.parent
BRIEFING = REPO_ROOT / "data" / "briefings" / "orcamentos-aeb-csv.yaml"
DATASET = REPO_ROOT / "data" / "datasets" / "orcamentos-aeb-csv"
MCTIC = "Ministério da Ciência, Tecnologia, Inovações e Comunicações"


def test_aeb_briefing_validates_with_zero_violations() -> None:
    report = validate(load_briefing(BRIEFING), DATASET)
    assert report.ok, report.violations


def test_mctic_keeps_mct_and_mcti_as_value_synonyms() -> None:
    briefing = load_briefing(BRIEFING)
    synonyms = [
        field.value_synonyms[MCTIC]
        for dataset in briefing.datasets
        for field in dataset.fields
        if MCTIC in field.value_synonyms
    ]
    assert synonyms
    assert {"MCT", "MCTI"} <= set(synonyms[0])


def test_an_ambiguity_mentions_mcti() -> None:
    briefing = load_briefing(BRIEFING)
    assert any("MCTI" in a.terms or "MCTI" in a.note for a in briefing.ambiguities)


def test_normalized_fact_table_is_same_as_the_flat_table() -> None:
    briefing = load_briefing(BRIEFING)
    by_name = {d.name: d for d in briefing.datasets}
    assert by_name["tb_orcamentos"].same_as == "tb_geral"


def test_provenance_is_manual_and_reviewed() -> None:
    provenance = load_briefing(BRIEFING).provenance
    assert provenance.generated_by == "manual"
    assert provenance.reviewed_by
