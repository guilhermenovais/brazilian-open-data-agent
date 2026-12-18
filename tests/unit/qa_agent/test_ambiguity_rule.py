"""Unit tests for the ambiguity check's measure rule and its templated replies
(specs/012-measure-ambiguity-check/contracts/ambiguity-check.md, "Rule" and "Replies";
spec.md US1-US3, US6; tasks T012, T023, T026, T030, T031).

The rule is pure: it takes the message, the measure call's reading and, optionally, the
reference resolutions. The history is never an input (US3). These tests use the real
`orcamentos-aeb-csv` sidecar and the `words_pt_v1` resource.
"""

from collections.abc import Callable
from typing import Any
from pathlib import Path

import pandas as pd
import pytest

import qa_agent.ambiguity as ambiguity
from data_access.dataset import Dataset
from data_access.text_matching import MatchRules, TextMatchingConfig
from qa_agent.models import MeasureReading, ReferenceResolution
from testset_runner.matcher import contains_amount

REPO_ROOT = Path(__file__).resolve().parents[3]

VOCABULARY = ambiguity.FileCheckVocabularySource(REPO_ROOT / "data" / "briefings").get(
    "orcamentos-aeb-csv"
)
WORDS = ambiguity.load_words("pt_v1")

ASK_MEASURE_REPLY = (
    "Sua pergunta pode se referir a valores diferentes: valor autorizado (dotação), "
    "valor empenhado, valor liquidado ou valor pago. Qual deles você quer saber?"
)


def reading(terms: list[str], *, contexto_suficiente: bool = True) -> MeasureReading:
    return MeasureReading(
        termos_de_medida=terms,
        assunto_na_mensagem=True,
        contexto_suficiente=contexto_suficiente,
        medida="ambigua",
    )


def decide(message: str, terms: list[str], *, contexto_suficiente: bool = True) -> str:
    return ambiguity.decide(
        message, reading(terms, contexto_suficiente=contexto_suficiente), None, VOCABULARY
    )


# --- counted_measure_words (FR-004) ------------------------------------------------------


def test_counted_words_are_case_and_accent_insensitive_and_normalized() -> None:
    assert ambiguity.counted_measure_words("qual o orcamento", ["Orçamento"]) == ["orcamento"]


def test_counted_words_drop_items_not_in_the_message() -> None:
    message = "Quanto foi pago pela AEB em 2012?"
    assert ambiguity.counted_measure_words(message, ["orçamento", "pago"]) == ["pago"]


@pytest.mark.parametrize("empty", ["", "  ", "?!"])
def test_counted_words_drop_items_empty_after_normalization(empty: str) -> None:
    assert ambiguity.counted_measure_words("qual o orçamento?", [empty, "orçamento"]) == [
        "orcamento"
    ]


# --- decide, US1 (FR-003) ----------------------------------------------------------------


def test_insufficient_context_asks_subject_even_with_ambiguous_words() -> None:
    message = "Qual foi o valor do orçamento?"
    assert (
        decide(message, ["valor do orçamento"], contexto_suficiente=False) == "ask_subject"
    )


def test_only_ambiguous_words_ask_measure() -> None:
    message = "Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?"
    assert decide(message, ["valor do orçamento"]) == "ask_measure"


def test_ambiguous_word_with_a_specific_one_answers() -> None:
    message = "Quanto do orçamento da AEB foi pago em 2012?"
    assert decide(message, ["orçamento", "pago"]) == "answer"


def test_specific_word_answers() -> None:
    assert decide("Quanto foi pago pela AEB em 2012?", ["pago"]) == "answer"


def test_no_measure_words_answers() -> None:
    assert decide("Quantas ações tiveram execução em 2010?", []) == "answer"


@pytest.mark.parametrize(
    ("message", "terms"),
    [
        ("Qual o orçamento de uma ação em 2010?", ["orçamento"]),
        ("Quanto foi pago para aquela ação do satélite?", ["pago"]),
        ("Quantas ações tiveram execução em 2010?", []),
        ("Quanto do orçamento de algum programa foi pago?", ["orçamento", "pago"]),
    ],
)
def test_without_references_never_asks_entity(message: str, terms: list[str]) -> None:
    assert decide(message, terms) != "ask_entity"


# --- build_reply (contracts/ambiguity-check.md, "Replies") -------------------------------


def test_ask_measure_reply_lists_the_measure_names() -> None:
    assert ambiguity.build_reply("ask_measure", None, VOCABULARY, WORDS) == ASK_MEASURE_REPLY


def test_ask_subject_reply_is_the_template_verbatim() -> None:
    assert (
        ambiguity.build_reply("ask_subject", None, VOCABULARY, WORDS)
        == WORDS.replies.ask_subject
    )


@pytest.mark.parametrize("decision", ["ask_measure", "ask_subject"])
def test_replies_state_no_amount(decision: str) -> None:
    reply = ambiguity.build_reply(decision, None, VOCABULARY, WORDS)
    assert not contains_amount(reply)
    assert not any(char.isdigit() for char in reply)


# --- US2: the reply to a clarification (FR-004) ------------------------------------------


def test_word_copied_from_history_is_not_counted() -> None:
    message = "o valor pago"
    terms = ["orçamento", "valor pago"]
    assert ambiguity.counted_measure_words(message, terms) == ["valor pago"]
    assert decide(message, terms) == "answer"


def test_only_copied_ambiguous_word_counts_nothing_and_answers() -> None:
    message = "o valor pago"
    assert ambiguity.counted_measure_words(message, ["orçamento"]) == []
    assert decide(message, ["orçamento"]) == "answer"


def test_new_complete_question_after_clarification_is_decided_on_its_own_words() -> None:
    assert decide("Quanto foi empenhado em 2010?", ["empenhado"]) == "answer"


# --- US3: follow-ups (FR-003, FR-004) ----------------------------------------------------


def test_follow_up_with_inherited_measure_answers() -> None:
    assert decide("e em 2013?", []) == "answer"


def test_follow_up_with_ambiguous_word_asks_measure() -> None:
    # The history said "pago", but decide takes no history: only this message counts.
    assert decide("e o orçamento de 2013?", ["orçamento"]) == "ask_measure"


@pytest.mark.parametrize(
    ("message", "terms"),
    [
        ("e em 2016?", []),
        ("e o empenhado?", ["empenhado"]),
    ],
)
def test_follow_up_as_first_message_asks_subject(message: str, terms: list[str]) -> None:
    assert decide(message, terms, contexto_suficiente=False) == "ask_subject"


# --- US6: reference resolution (FR-016, FR-017; task T030) -------------------------------

RULES = MatchRules.from_config(TextMatchingConfig())


@pytest.fixture(scope="module")
def names() -> pd.DataFrame:
    assert VOCABULARY.names_source is not None
    return Dataset(REPO_ROOT / "data" / "datasets" / "orcamentos-aeb-csv").read(
        VOCABULARY.names_source
    )


def resolve(
    reference: str, message: str, rows: Callable[[], pd.DataFrame]
) -> ReferenceResolution:
    return ambiguity.resolve_reference(
        reference, message, rows=rows, vocabulary=VOCABULARY, words=WORDS, rules=RULES
    )


def test_indefinite_reference_names_the_field_of_its_noun(names: pd.DataFrame) -> None:
    resolution = resolve("uma ação", "Quero saber quanto foi gasto em uma ação.", lambda: names)
    assert resolution.kind == "indefinite"
    assert resolution.fields == ["nome_acao"]


def test_fragment_matches_several_names(names: pd.DataFrame) -> None:
    resolution = resolve("aquela do satélite", "aquela do satélite", lambda: names)
    assert resolution.kind == "matches"
    assert resolution.match_count is not None and resolution.match_count > 1
    assert resolution.several


def test_interrogative_reference_matches_nothing_and_never_asks(names: pd.DataFrame) -> None:
    # Frozen behavior: "qual" is not a stopword and the frozen v2 `resolve` has no
    # interrogative list, so "qual ação" is a 0-match `matches`, not `bare`. Either way it
    # must not ask (spec.md edge case: "qual ação" is the user's question, not a vague
    # reference), which holds because it is neither `several` nor `identified`.
    resolution = resolve("qual ação", "Qual ação teve o maior valor pago em 2010?", lambda: names)
    assert resolution.kind == "matches"
    assert resolution.match_count == 0
    assert not resolution.several
    assert not resolution.identified


def test_demonstrative_with_only_a_noun_is_bare(names: pd.DataFrame) -> None:
    resolution = resolve("nesse programa", "Quanto foi pago nesse programa?", lambda: names)
    assert resolution.kind == "bare"


def test_names_are_counted_in_the_message_years_only(names: pd.DataFrame) -> None:
    reference = "pensões para servidores civis"
    with_year = resolve(reference, f"Quanto foi pago em {reference} em 2001?", lambda: names)
    assert with_year.kind == "matches"
    assert with_year.match_count == 1
    assert with_year.identified
    without_year = resolve(reference, f"Quanto foi pago em {reference}?", lambda: names)
    assert without_year.kind == "matches"
    assert without_year.match_count is not None and without_year.match_count > 1


def test_whole_name_is_exact(names: pd.DataFrame) -> None:
    reference = "Desenvolvimento de Satélites"
    assert reference in set(names["nome_acao"].dropna().astype(str))
    # The name exists only in 2000, so the counted rows (that year) contain it.
    resolution = resolve(reference, f"Quanto foi pago em {reference} em 2000?", lambda: names)
    assert resolution.kind == "exact"
    assert resolution.identified


def test_reference_to_no_name_matches_zero(names: pd.DataFrame) -> None:
    message = "Quanto foi gasto com a ação de turismo espacial?"
    resolution = resolve("a ação de turismo espacial", message, lambda: names)
    assert resolution.kind == "matches"
    assert resolution.match_count == 0


def test_reference_not_in_the_message_is_not_literal(names: pd.DataFrame) -> None:
    resolution = resolve("aquela do satélite", "e em 2013?", lambda: names)
    assert resolution.kind == "not_literal"


def test_unhyphenated_word_matches_hyphenated_names(names: pd.DataFrame) -> None:
    # FR-017 (join_hyphens): "infraestrutura" also counts "Infra-Estrutura"/"Infra-estrutura".
    resolution = resolve("infraestrutura", "Quanto foi pago em infraestrutura?", lambda: names)
    counted = {
        str(value)
        for field in ("nome_acao", "nome_programa")
        for value in names[field].dropna()
        if RULES.contains(str(value), "infraestrutura")
    }
    assert resolution.kind == "matches"
    assert resolution.match_count == len(counted)
    assert any("-" in name for name in counted)


@pytest.mark.parametrize(
    ("reference", "message", "kind"),
    [
        ("aquela do satélite", "e em 2013?", "not_literal"),
        ("nesse programa", "Quanto foi pago nesse programa?", "bare"),
        ("uma ação", "Quero saber quanto foi gasto em uma ação.", "indefinite"),
    ],
)
def test_names_are_not_read_without_content_words(reference: str, message: str, kind: str) -> None:
    calls: list[None] = []

    def rows() -> pd.DataFrame:
        calls.append(None)
        raise AssertionError("the names source must not be read")

    assert resolve(reference, message, rows).kind == kind
    assert calls == []


def test_message_years_finds_only_1900_to_2099() -> None:
    message = "de 1899, 1900, 2001 e 2099 a 2100, código 12345 e 20015"
    assert ambiguity.message_years(message) == ["1900", "2001", "2099"]


# --- US6: the entity rule and its reply (FR-003 rule 3; task T031) -----------------------


def ref(kind: str, *, count: int | None = None, fields: list[str] | None = None) -> ReferenceResolution:
    return ReferenceResolution(
        reference=f"ref {kind}", kind=kind, match_count=count, fields=fields or []  # type: ignore[arg-type]
    )


INDEFINITE = ReferenceResolution(reference="uma ação", kind="indefinite", fields=["nome_acao"])
SEVERAL = ref("matches", count=37, fields=["nome_acao"])
ENTITY_MESSAGE = "Quanto foi pago em uma ação do satélite em 2010?"


def decide_refs(references: list[ReferenceResolution], terms: list[str] | None = None) -> str:
    message = ENTITY_MESSAGE if terms is None else "Qual o orçamento de uma ação em 2010?"
    return ambiguity.decide(message, reading(terms or ["pago"]), references, VOCABULARY)


def test_indefinite_reference_asks_entity() -> None:
    assert decide_refs([INDEFINITE]) == "ask_entity"


def test_several_matches_without_an_identified_reference_ask_entity() -> None:
    assert decide_refs([SEVERAL]) == "ask_entity"


@pytest.mark.parametrize("identified", [ref("exact"), ref("matches", count=1, fields=["nome_acao"])])
def test_fragment_guard_answers_when_another_reference_is_identified(
    identified: ReferenceResolution,
) -> None:
    assert decide_refs([SEVERAL, identified]) == "answer"


@pytest.mark.parametrize("kind", ["bare", "not_literal"])
def test_bare_and_not_literal_never_fire(kind: str) -> None:
    assert decide_refs([ref(kind)]) == "answer"


@pytest.mark.parametrize("kind", ["bare", "not_literal"])
def test_bare_and_not_literal_never_count_as_identified(kind: str) -> None:
    assert decide_refs([SEVERAL, ref(kind)]) == "ask_entity"


def test_zero_matches_never_fire() -> None:
    assert decide_refs([ref("matches", count=0)]) == "answer"


def test_indefinite_fires_next_to_an_identified_reference() -> None:
    assert decide_refs([INDEFINITE, ref("exact")]) == "ask_entity"


def test_measure_rule_wins_over_entity_rule() -> None:
    assert decide_refs([INDEFINITE], terms=["orçamento"]) == "ask_measure"


def entity_reply(references: list[ReferenceResolution]) -> str:
    return ambiguity.build_reply("ask_entity", references, VOCABULARY, WORDS)


def test_ask_entity_reply_for_an_indefinite_action() -> None:
    assert entity_reply([INDEFINITE]) == (
        "Não ficou claro a qual ação você se refere. Pode informar o nome?"
    )


def test_ask_entity_reply_lists_both_labels_when_both_fields_are_involved() -> None:
    both = ref("matches", count=5, fields=["nome_acao", "nome_programa"])
    assert entity_reply([both]) == (
        "Não ficou claro a qual ação ou programa você se refere. Pode informar o nome?"
    )


def test_ask_entity_reply_falls_back_to_every_label_without_a_field() -> None:
    no_field = ReferenceResolution(reference="um", kind="indefinite", fields=[])
    assert entity_reply([no_field]) == (
        "Não ficou claro a qual ação ou programa você se refere. Pode informar o nome?"
    )


def test_ask_entity_reply_states_no_amount_and_no_name(names: pd.DataFrame) -> None:
    references = [INDEFINITE, SEVERAL, ref("matches", count=5, fields=["nome_acao", "nome_programa"])]
    reply = entity_reply(references)
    assert not any(char.isdigit() for char in reply)
    assert not contains_amount(reply)
    stored = {
        str(value).strip()
        for field in ("nome_acao", "nome_programa")
        for value in names[field].dropna()
    }
    assert not any(name and name in reply for name in stored)


# --- rule v4 -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "named"),
    [
        ("Qual foi o orçamento total (dotação) do ano de 2002?", ["dotacao"]),
        ("Quero saber sobre os gastos da AEB.", ["gasto"]),
        ("Quantas ações tiveram recursos empenhados em 2015?", ["empenhado"]),
        ("Qual o orçamento previsto para 2003?", ["orcamento previsto"]),
        ("Quem apagou o orçamento de 2005?", []),
        ("Qual foi o valor do orçamento da AEB em 2005?", []),
    ],
)
def test_measure_wordings_are_found_at_a_word_start(message: str, named: list[str]) -> None:
    assert ambiguity.named_measure_wordings(message, VOCABULARY) == named


def _reading(terms: list[str], medida: Any, sufficient: bool = True) -> MeasureReading:
    return MeasureReading(
        termos_de_medida=terms, assunto_na_mensagem=True, contexto_suficiente=sufficient, medida=medida
    )


@pytest.mark.parametrize(
    ("message", "reading", "v3", "v4"),
    [
        # #21: a named measure wins over the model's ambiguous reading.
        ("Qual foi o orçamento total (dotação) do ano de 2002?", _reading(["orçamento"], "ambigua"), "ask_measure", "answer"),
        # #28: no value asked.
        ("Quantos registros existem no orçamento de 2006?", _reading(["orçamento"], "nao_se_aplica"), "ask_measure", "answer"),
        # #49: still asked under both.
        ("Qual foi o valor do orçamento da AEB em 2005?", _reading(["valor do orçamento"], "ambigua"), "ask_measure", "ask_measure"),
    ],
)
def test_rule_v4_measure_step(message: str, reading: MeasureReading, v3: str, v4: str) -> None:
    assert ambiguity.decide(message, reading, None, VOCABULARY, "v3") == v3
    assert ambiguity.decide(message, reading, None, VOCABULARY, "v4") == v4


def test_rule_v4_subject_step_prefers_an_indefinite_reference() -> None:
    reading = _reading([], "nao_se_aplica", sufficient=False)
    indefinite = [ReferenceResolution(reference="uma ação", kind="indefinite", fields=["nome_acao"])]
    several = [ReferenceResolution(reference="satélite", kind="matches", match_count=5, fields=["nome_acao"])]
    message = "Quero saber quanto foi gasto em uma ação."
    assert ambiguity.decide(message, reading, indefinite, VOCABULARY, "v3") == "ask_subject"
    assert ambiguity.decide(message, reading, indefinite, VOCABULARY, "v4") == "ask_entity"
    assert ambiguity.decide(message, reading, several, VOCABULARY, "v4") == "ask_subject"
    assert ambiguity.decide(message, reading, None, VOCABULARY, "v4") == "ask_subject"
