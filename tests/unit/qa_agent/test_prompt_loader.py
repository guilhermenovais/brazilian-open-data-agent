"""Unit tests for prompt_loader: versioned prompt files, briefing injection, fingerprint."""

import hashlib
import re
from pathlib import Path

import pytest

from qa_agent import prompt_loader

_PROMPTS_DIR = Path(prompt_loader.__file__).parent / "prompts"
_SYSTEM_V1_SHA256 = "75070ec7e4cb3ccb05f0933e67f7872b63504e2f1e89f86a07b1a9ac1d38eb98"


def test_render_includes_briefing_text_verbatim() -> None:
    briefing = "Este é um resumo de teste de um dataset fictício."
    rendered = prompt_loader.render(briefing, version="v1")
    assert briefing in rendered


def test_render_includes_fixed_portuguese_instructions() -> None:
    rendered = prompt_loader.render("qualquer briefing", version="v1")
    assert "português" in rendered.lower()
    assert "nunca" in rendered.lower()


# --- 008 ------------------------------------------------------------------------------


def test_008_system_v1_sha256_is_pinned() -> None:
    """FR-005: system_v1.md is never edited; a new behavior needs a new versioned file."""
    digest = hashlib.sha256((_PROMPTS_DIR / "system_v1.md").read_bytes()).hexdigest()
    assert digest == _SYSTEM_V1_SHA256


def test_008_us1_v2_renders_briefing_verbatim() -> None:
    briefing = "Briefing de teste com acentuação: dotação, orçamento."
    assert briefing in prompt_loader.render(briefing, "v2")


def test_008_v2_has_single_briefing_placeholder() -> None:
    raw = (_PROMPTS_DIR / "system_v2.md").read_text()
    assert raw.count("{briefing}") == 1
    without_placeholder = raw.replace("{briefing}", "")
    assert "{" not in without_placeholder
    assert "}" not in without_placeholder


def test_008_us1_v2_mentions_needs_clarification_and_outcome_field() -> None:
    raw = (_PROMPTS_DIR / "system_v2.md").read_text()
    assert "needs_clarification" in raw
    assert "outcome" in raw


def _numbered_rules(text: str) -> dict[int, str]:
    """Each top-level numbered rule ("N. ...") with its indented continuation lines."""
    rules: dict[int, list[str]] = {}
    current: int | None = None
    for line in text.splitlines():
        head = line.split(".", 1)[0]
        if head.isdigit() and line.startswith(head + ". "):
            current = int(head)
            rules[current] = [line]
        elif current is not None and line.startswith("   "):
            rules[current].append(line)
        else:
            current = None
    return {n: "\n".join(lines) for n, lines in rules.items()}


def test_008_us2_v2_lists_all_four_outcome_values() -> None:
    raw = (_PROMPTS_DIR / "system_v2.md").read_text()
    for value in ("full", "partial", "none", "needs_clarification"):
        assert f'"{value}"' in raw


def test_008_us2_v2_carries_over_v1_rules_1_2_3_6_7() -> None:
    """FR-006: only rules 4, 5 and 8 change; the others are carried over word for word."""
    v1 = _numbered_rules((_PROMPTS_DIR / "system_v1.md").read_text())
    v2 = _numbered_rules((_PROMPTS_DIR / "system_v2.md").read_text())
    assert sorted(v2) == list(range(1, 9))
    for n in (1, 2, 3, 6, 7):
        assert v2[n] == v1[n]
    for n in (4, 5, 8):
        assert v2[n] != v1[n]


# --- 008 US4: version discovery, validation, fingerprint --------------------------------

from qa_agent.exceptions import UnknownPromptVersionError  # noqa: E402


def test_008_us4_available_versions() -> None:
    assert prompt_loader.available_versions() == ["v1", "v2", "v3", "v4"]


def test_012_default_is_v4() -> None:
    assert prompt_loader.DEFAULT_PROMPT_VERSION == "v4"
    briefing = "b"
    assert prompt_loader.render(briefing) == prompt_loader.render(briefing, "v4")


def test_012_no_separate_conversation_default() -> None:
    assert not hasattr(prompt_loader, "DEFAULT_CONVERSATION_PROMPT_VERSION")


@pytest.mark.parametrize("version", ["v1", "v2", "v3", "v4"])
def test_012_every_version_still_loads(version: str) -> None:
    briefing = "Briefing de teste."
    template = (_PROMPTS_DIR / f"system_{version}.md").read_text()
    assert prompt_loader.render(briefing, version) == template.format(briefing=briefing)


# Frozen inputs (012 FR-013): v1-v3 equal their committed content; v4 is pinned as written.
_PROMPT_SHA256 = {
    "v1": _SYSTEM_V1_SHA256,
    "v2": "9143c781fd5db7de3c6cacc18c65798e96f1996345f7ed9c976d298a26afc09e",
    "v3": "9789a1545c8e8e112e2d9bea0f8d2a4add9621ea95974f85e2cac509ce177239",
    "v4": "35742d632f5938da3c2c9d64911e25ea0090fba663ef738a1a35ab26a017b439",
}


@pytest.mark.parametrize("version", sorted(_PROMPT_SHA256))
def test_012_prompt_files_are_byte_identical(version: str) -> None:
    digest = hashlib.sha256((_PROMPTS_DIR / f"system_{version}.md").read_bytes()).hexdigest()
    assert digest == _PROMPT_SHA256[version]


def test_008_us4_3_check_version_rejects_unknown() -> None:
    with pytest.raises(UnknownPromptVersionError) as exc_info:
        prompt_loader.check_version("v9")
    exc = exc_info.value
    assert isinstance(exc, ValueError)
    assert exc.requested == "v9"
    assert exc.available == ["v1", "v2", "v3", "v4"]
    assert str(exc) == "unknown prompt version 'v9' (available: v1, v2, v3, v4)"


def test_008_us4_3_render_rejects_unknown() -> None:
    with pytest.raises(UnknownPromptVersionError):
        prompt_loader.render("b", "v9")


def test_008_us4_render_v1_equals_v1_template() -> None:
    briefing = "Briefing de teste."
    template = (_PROMPTS_DIR / "system_v1.md").read_text()
    assert prompt_loader.render(briefing, "v1") == template.format(briefing=briefing)


def test_008_us4_6_fingerprint() -> None:
    text = "Descrição da dotação orçamentária."
    assert prompt_loader.fingerprint(text) == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert prompt_loader.fingerprint(text) == prompt_loader.fingerprint(str(text))
    assert prompt_loader.fingerprint(text) != prompt_loader.fingerprint(text + " ")
    assert prompt_loader.fingerprint("dotação") != prompt_loader.fingerprint("dotacao")


# --- 008-chat-conversation-history: system_v3 (conversational path) ----------------------


def _normalized_rules(text: str) -> dict[int, str]:
    """Each top-level numbered rule, whitespace-normalized, keyed by its number."""
    rules: dict[int, str] = {}
    for match in re.finditer(r"^(\d+)\. (.*?)(?=^\d+\. |^\S|\Z)", text, re.MULTILINE | re.DOTALL):
        rules[int(match.group(1))] = " ".join(match.group(2).split())
    return rules


def test_render_v3_includes_the_briefing() -> None:
    briefing = "Resumo fictício para o teste da versão 3."
    assert briefing in prompt_loader.render(briefing, "v3")


def test_v3_keeps_every_v1_rule_except_the_reworded_rule_2() -> None:
    v1_rules = _normalized_rules(prompt_loader.render("B", "v1"))
    v3_rules = _normalized_rules(prompt_loader.render("B", "v3"))

    assert set(v1_rules) == set(range(1, 9))
    for number, rule in v1_rules.items():
        if number == 2:
            continue
        assert v3_rules[number] == rule
    assert "durante este mesmo atendimento" in v1_rules[2]
    assert "nesta mesma resposta, durante o turno atual" in v3_rules[2]


def test_v3_has_a_conversation_section() -> None:
    rendered = prompt_loader.render("B", "v3")
    assert "\nConversa:\n" in rendered
    assert "consultados novamente" in rendered
    assert "não herda assunto" in rendered


def test_v3_has_the_clarification_rule() -> None:
    rendered = " ".join(prompt_loader.render("B", "v3").split())
    assert "pediu ao usuário que esclarecesse" in rendered
    assert "combine-a com a pergunta original" in rendered
    assert "peça novamente apenas o que falta" in rendered


# --- 011: system_v4 (v3's conversation rules + v2's clarification rules) ---------------


def _without_needs_clarification_item(rule: str) -> tuple[list[str], str]:
    """Splits a normalized outcome rule into its items; returns (other parts, the item)."""
    parts = re.split(r' (?=- ")', rule)
    item = next(part for part in parts if part.startswith('- "needs_clarification"'))
    return [part for part in parts if part is not item], item


def _conversation_intro(text: str) -> str:
    """The `Conversa:` section's intro sentence(s), between the heading and rule 9."""
    match = re.search(r"^Conversa:\n(.*?)^9\. ", text, re.MULTILINE | re.DOTALL)
    assert match is not None
    return " ".join(match.group(1).split())


def test_v4_keeps_v3_general_rules() -> None:
    v3_rules = _normalized_rules(prompt_loader.render("B", "v3"))
    v4_rules = _normalized_rules(prompt_loader.render("B", "v4"))
    for number in (1, 2, 3, 6, 7):
        assert v4_rules[number] == v3_rules[number]


def test_v4_has_v2_clarification_and_no_substitute_rules() -> None:
    v2_rules = _normalized_rules(prompt_loader.render("B", "v2"))
    v4_rules = _normalized_rules(prompt_loader.render("B", "v4"))
    for number in (4, 5):
        assert v4_rules[number] == v2_rules[number]


def test_v4_outcome_rule_widens_only_needs_clarification() -> None:
    v2_rest, v2_item = _without_needs_clarification_item(
        _normalized_rules(prompt_loader.render("B", "v2"))[8]
    )
    v4_rest, v4_item = _without_needs_clarification_item(
        _normalized_rules(prompt_loader.render("B", "v4"))[8]
    )
    assert v4_rest == v2_rest
    assert v4_item != v2_item
    for reference in ("regra 4", "regra 11", "regra 18"):
        assert reference in v4_item
    assert "nenhum valor" in v4_item


def test_v4_keeps_every_v3_conversation_rule() -> None:
    v3_text = prompt_loader.render("B", "v3")
    v4_text = prompt_loader.render("B", "v4")
    v3_rules = _normalized_rules(v3_text)
    v4_rules = _normalized_rules(v4_text)
    for number in range(9, 17):
        assert v4_rules[number] == v3_rules[number]
    assert _conversation_intro(v4_text) == _conversation_intro(v3_text)


def test_v4_drops_v3_pick_the_most_reasonable_reading_from_rule_4() -> None:
    v4_rule_4 = _normalized_rules(prompt_loader.render("B", "v4"))[4]
    assert "escolha a interpretação mais razoável" not in v4_rule_4


def test_v4_names_no_dataset_column_or_file() -> None:
    raw = (_PROMPTS_DIR / "system_v4.md").read_text()
    for name in ("orcamentos", "tb_geral", ".csv"):
        assert name not in raw.lower()
    assert "AEB" not in raw


def test_render_v4_fills_the_briefing_as_v3() -> None:
    briefing = "Resumo fictício para o teste da versão 4: dotação, orçamento."
    raw = (_PROMPTS_DIR / "system_v4.md").read_text()
    assert raw.count("{briefing}") == 1
    rendered = prompt_loader.render(briefing, "v4")
    assert rendered == raw.format(briefing=briefing)
    v3_rendered = prompt_loader.render(briefing, "v3")
    assert rendered.split(briefing)[1:] == v3_rendered.split(briefing)[1:]
    assert rendered.split(briefing)[0].endswith(
        "Descrição da base de dados selecionada para esta pergunta:\n\n"
    )


def test_v4_asks_when_a_message_cannot_be_completed() -> None:
    v4_rules = _normalized_rules(prompt_loader.render("B", "v4"))
    rule_18 = v4_rules[18]
    assert "depender de um contexto que a conversa não oferece" in rule_18
    assert "não adivinhe" in rule_18
    assert 'classifique o resultado como "needs_clarification"' in rule_18
    _, needs_clarification_item = _without_needs_clarification_item(v4_rules[8])
    assert "pedido de esclarecimento (regra 11)" in needs_clarification_item


def test_v4_applies_clarification_to_the_completed_question() -> None:
    rule_17 = _normalized_rules(prompt_loader.render("B", "v4"))[17]
    assert "Aplique a regra 4 à pergunta completa (regra 10)" in rule_17
    assert "herdar uma medida" in rule_17
    assert "não é ambígua" in rule_17
    assert "redação ambígua quanto à medida" in rule_17
    assert "é ambígua mesmo que uma medida tenha sido definida antes" in rule_17
