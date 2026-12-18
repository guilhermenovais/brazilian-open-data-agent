"""Contract tests for the ambiguity check wired into `answer_turn` (012
contracts/ambiguity-check.md).

The real `answer_turn`, `run_check` and `_answer_with_selection` run end to end. The only
substitution is the model: `qa_agent.agent_factory.build_model` is patched to return one
recording `FunctionModel`, shared by the two check calls and the agent. It tells them
apart by the request's single output tool: `classificar` is the measure call, `extrair`
the reference call, anything else the answering agent.
"""

import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import pytest
from pydantic_ai.messages import (
    SystemPromptPart,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

import qa_agent.agent_factory as agent_factory
from dataset_selector.briefing import FileBriefingSource
from dataset_selector.locator import LocalDatasetLocator
from dataset_selector.selector import StaticDatasetSelector
from dataset_selector.usage_log import JsonlSelectionLogger
from qa_agent.ambiguity import (
    AmbiguityCheckConfig,
    FileCheckVocabularySource,
    load_check_prompts,
    render_check_calls,
)
from qa_agent.capabilities import answer_turn
from qa_agent.conversation import ConversationContext, ConversationTurn
from qa_agent.models import QuestionAnsweringResult
from qa_agent.run_log import JsonlRunLogger
from qa_agent.settings import AgentSettings
from testset_runner.matcher import contains_amount

REPO_ROOT = Path(__file__).parent.parent.parent.parent
BRIEFINGS_ROOT = REPO_ROOT / "data" / "briefings"
DATASETS_ROOT = REPO_ROOT / "data" / "datasets"
DATASET_KEY = "orcamentos-aeb-csv"

MEASURE_TOOL = "classificar"
REFERENCE_TOOL = "extrair"
CHECK_TOOLS = {MEASURE_TOOL, REFERENCE_TOOL}

MEASURE_NAMES = ["valor autorizado (dotação)", "valor empenhado", "valor liquidado", "valor pago"]
AMBIGUOUS_ASK = "Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?"
SECRET = "sk-secret-test-0123456789"

Scripted = Callable[[list[ModelMessage], AgentInfo], ModelResponse]


def _final(answer: str = "Foram pagos R$ 10.", outcome: str = "full") -> ModelResponse:
    return ModelResponse(parts=[TextPart(json.dumps({"answer": answer, "outcome": outcome}))])


def _answer_directly(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    return _final()


def _one_tool_call_then_answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """One successful retrieval, so a reported `full` survives the outcome clamp."""
    if not any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
        return ModelResponse(parts=[ToolCallPart(tool_name="discover_data_sources", args={})])
    return _final()


def _measure(terms: list[str], *, sufficient: bool = True, medida: str = "indicada") -> dict:
    return {
        "termos_de_medida": terms,
        "assunto_na_mensagem": True,
        "contexto_suficiente": sufficient,
        "medida": medida,
    }


def _current_prompt(messages: list[ModelMessage]) -> str:
    """The latest user prompt: the current message, also on the agent's follow-up
    requests, whose last request holds only tool returns."""
    for message in reversed(messages):
        if isinstance(message, ModelRequest):
            prompts = [p.content for p in message.parts if isinstance(p, UserPromptPart)]
            if prompts:
                assert isinstance(prompts[-1], str)
                return prompts[-1]
    raise AssertionError("no user prompt in the request")


def _prior_texts(messages: list[ModelMessage]) -> list[str]:
    """The text of the history messages sent before the current request."""
    return [
        p.content
        for m in messages[:-1]
        for p in m.parts
        if isinstance(p, (UserPromptPart, TextPart))
    ]


@dataclass
class Request:
    kind: str  # "measure", "reference" or "agent"
    messages: list[ModelMessage]
    info: AgentInfo
    prompt: str = field(init=False)

    def __post_init__(self) -> None:
        self.prompt = _current_prompt(self.messages)


class Harness:
    """Runs the real `answer_turn` against one scripted model, recording every request."""

    def __init__(
        self,
        tmp_path: Path,
        monkeypatch,
        *,
        settings: AgentSettings | None = None,
        briefings_root: Path = BRIEFINGS_ROOT,
    ) -> None:
        # The defaults must not depend on the developer's shell.
        monkeypatch.delenv("QA_AGENT_CONVERSATION_PROMPT_VERSION", raising=False)
        monkeypatch.delenv("QA_AGENT_PROMPT_VERSION", raising=False)
        self.log_path = tmp_path / "runs.jsonl"
        self.requests: list[Request] = []
        # Scripted check readings, per current message; `None` key = default for any message.
        self.measure_readings: dict[str | None, dict] = {None: _measure([])}
        self.references: dict[str | None, list[str]] = {None: []}
        self.measure_error: Exception | None = None
        self.reference_error: Exception | None = None
        self.agent_script: Scripted = _answer_directly
        self.settings = settings or AgentSettings(model_name="test", instrument=False)
        self.vocabulary_source = FileCheckVocabularySource(briefings_root)
        self._selector = StaticDatasetSelector(
            briefing_source=FileBriefingSource(briefings_root),
            locator=LocalDatasetLocator(DATASETS_ROOT),
        )
        self._selection_logger = JsonlSelectionLogger(tmp_path / "selections.jsonl")

        def dispatch(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            tool = info.output_tools[0].name if info.output_tools else None
            if tool == MEASURE_TOOL:
                request = Request("measure", list(messages), info)
                self.requests.append(request)
                if self.measure_error is not None:
                    raise self.measure_error
                args = self.measure_readings.get(request.prompt, self.measure_readings[None])
                return ModelResponse(parts=[ToolCallPart(tool_name=MEASURE_TOOL, args=args)])
            if tool == REFERENCE_TOOL:
                request = Request("reference", list(messages), info)
                self.requests.append(request)
                if self.reference_error is not None:
                    raise self.reference_error
                mentions = self.references.get(request.prompt, self.references[None])
                return ModelResponse(
                    parts=[ToolCallPart(tool_name=REFERENCE_TOOL, args={"mencoes": mentions})]
                )
            self.requests.append(Request("agent", list(messages), info))
            return self.agent_script(messages, info)

        model = FunctionModel(dispatch)
        monkeypatch.setattr(agent_factory, "build_model", lambda settings: model)

    def turn(
        self, message: str, history: list[ConversationTurn], conversation_id: str = "chat-1"
    ) -> QuestionAnsweringResult:
        context = ConversationContext(
            conversation_id=conversation_id, turn_index=len(history) + 1, history=history
        )
        return answer_turn(
            message,
            context=context,
            selector=self._selector,
            selection_logger=self._selection_logger,
            run_logger=JsonlRunLogger(self.log_path),
            settings=self.settings,
            vocabulary_source=self.vocabulary_source,
        )

    def of_kind(self, kind: str) -> list[Request]:
        return [r for r in self.requests if r.kind == kind]

    def log_lines(self) -> list[dict]:
        return [json.loads(line) for line in self.log_path.read_text().splitlines()]


def _briefing() -> str:
    return (BRIEFINGS_ROOT / f"{DATASET_KEY}.md").read_text()


# --- US1 (T014) ----------------------------------------------------------------------


def test_an_ambiguous_measure_word_gets_the_templated_measure_question(
    tmp_path: Path, monkeypatch
) -> None:
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[AMBIGUOUS_ASK] = _measure(["valor do orçamento"], medida="ambigua")

    result = harness.turn(AMBIGUOUS_ASK, [])

    assert result.outcome == "needs_clarification"
    assert result.steps == []
    assert not result.errored
    assert result.briefing_fingerprint is not None
    for name in MEASURE_NAMES:
        assert name in result.answer
    assert not contains_amount(result.answer)
    assert harness.of_kind("agent") == [], "the agent must not run when the check asks"
    assert result.ambiguity is not None
    assert result.ambiguity.decision == "ask_measure"
    assert result.ambiguity.counted_measure_words == ["valor do orcamento"]

    (line,) = harness.log_lines()
    assert line["outcome"] == "needs_clarification"
    assert line["ambiguity"]["decision"] == "ask_measure"
    assert line["ambiguity"]["counted_measure_words"] == ["valor do orcamento"]
    assert line["prompt_version"] == "v4"


def test_an_indicating_measure_word_wins_and_the_agent_answers(tmp_path: Path, monkeypatch) -> None:
    message = "Quanto do orçamento da AEB foi pago em 2005?"
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[message] = _measure(["orçamento", "pago"])
    harness.agent_script = _one_tool_call_then_answer

    result = harness.turn(message, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "answer"
    assert result.ambiguity.counted_measure_words == ["orcamento", "pago"]
    assert harness.of_kind("agent"), "the agent must run on `answer`"
    assert result.answer == "Foram pagos R$ 10."
    assert result.outcome == "full"
    assert harness.log_lines()[0]["ambiguity"]["decision"] == "answer"


def test_a_measure_word_not_in_the_message_is_not_counted(tmp_path: Path, monkeypatch) -> None:
    """FR-004: a word the model copied from elsewhere doesn't count."""
    message = "o valor pago"
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[message] = _measure(["orçamento"])

    result = harness.turn(message, [])

    assert result.ambiguity is not None
    assert result.ambiguity.counted_measure_words == []
    assert result.ambiguity.decision == "answer"
    assert harness.of_kind("agent")


def test_insufficient_context_asks_for_the_subject(tmp_path: Path, monkeypatch) -> None:
    """Rule v4 runs the reference call on a subject ask; with no indefinite reference the
    subject question stands."""
    message = "e em 2013?"
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[message] = _measure([], sufficient=False, medida="nao_se_aplica")

    result = harness.turn(message, [])

    assert result.outcome == "needs_clarification"
    assert result.ambiguity is not None
    assert result.ambiguity.decision == "ask_subject"
    assert result.ambiguity.references == []
    assert len(harness.of_kind("reference")) == 1
    assert harness.of_kind("agent") == []
    assert not contains_amount(result.answer)
    assert harness.log_lines()[0]["ambiguity"]["decision"] == "ask_subject"


def test_the_measure_call_request_shape(tmp_path: Path, monkeypatch) -> None:
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[AMBIGUOUS_ASK] = _measure(["valor do orçamento"], medida="ambigua")
    vocabulary = FileCheckVocabularySource(BRIEFINGS_ROOT).get(DATASET_KEY)
    measure_call, _ = render_check_calls(load_check_prompts("v1"), vocabulary, _briefing())

    harness.turn(AMBIGUOUS_ASK, [])

    (request,) = harness.of_kind("measure")
    # The system text is sent verbatim as a system part, not as (stripped) instructions,
    # and the tool schema is exactly pydantic's, not strict: the frozen request (012
    # parity pre-check).
    assert request.info.instructions is None
    (only,) = request.messages
    assert isinstance(only, ModelRequest)
    system, user = only.parts
    assert isinstance(system, SystemPromptPart) and system.content == measure_call.system
    assert isinstance(user, UserPromptPart) and user.content == AMBIGUOUS_ASK
    assert request.info.function_tools == []
    (tool,) = request.info.output_tools
    assert tool.name == MEASURE_TOOL == measure_call.tool_name
    assert tool.description == measure_call.tool_description
    assert tool.parameters_json_schema == measure_call.output_model.model_json_schema()
    assert not tool.strict
    assert request.info.model_settings is not None
    assert request.info.model_settings.get("seed") == 0


def test_a_failing_measure_call_falls_through_to_the_agent(tmp_path: Path, monkeypatch) -> None:
    settings = AgentSettings(model_name="test", instrument=False, api_key=SECRET)
    harness = Harness(tmp_path, monkeypatch, settings=settings)
    harness.measure_error = RuntimeError(f"provider rejected key {SECRET}")
    harness.agent_script = _one_tool_call_then_answer

    result = harness.turn(AMBIGUOUS_ASK, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "check_failed"
    assert result.ambiguity.measure_reading is None
    failure = result.ambiguity.failure
    assert failure is not None
    assert failure.type == "RuntimeError"
    assert SECRET not in failure.message
    assert harness.of_kind("reference") == []
    assert harness.of_kind("agent"), "the agent must run when the check fails"
    assert result.answer == "Foram pagos R$ 10."
    assert result.outcome == "full"
    assert not result.errored
    (line,) = harness.log_lines()
    assert line["ambiguity"]["decision"] == "check_failed"
    assert SECRET not in json.dumps(line)


def test_a_missing_vocabulary_file_falls_through_to_the_agent(tmp_path: Path, monkeypatch) -> None:
    briefings = tmp_path / "briefings"
    briefings.mkdir()
    shutil.copy(BRIEFINGS_ROOT / f"{DATASET_KEY}.md", briefings / f"{DATASET_KEY}.md")
    harness = Harness(tmp_path, monkeypatch, briefings_root=briefings)
    harness.agent_script = _one_tool_call_then_answer

    result = harness.turn(AMBIGUOUS_ASK, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "check_failed"
    assert result.ambiguity.failure is not None
    assert harness.of_kind("measure") == []
    assert harness.of_kind("agent")
    assert result.answer == "Foram pagos R$ 10."
    assert result.outcome == "full"


def test_with_the_check_off_no_check_call_is_made(tmp_path: Path, monkeypatch) -> None:
    settings = AgentSettings(
        model_name="test",
        instrument=False,
        ambiguity_check=AmbiguityCheckConfig(enabled=False),
    )
    harness = Harness(tmp_path, monkeypatch, settings=settings)
    harness.measure_readings[None] = _measure(["valor do orçamento"], medida="ambigua")

    result = harness.turn(AMBIGUOUS_ASK, [])

    assert [r.kind for r in harness.requests] == ["agent"]
    assert all(
        tool.name not in CHECK_TOOLS for r in harness.requests for tool in r.info.output_tools
    )
    assert result.ambiguity is None
    assert result.answer == "Foram pagos R$ 10."
    (line,) = harness.log_lines()
    assert line["ambiguity"] is None


# --- US2 (T024) ----------------------------------------------------------------------


def test_a_reply_to_the_measure_question_is_answered_with_the_ask_as_history(
    tmp_path: Path, monkeypatch
) -> None:
    """clarification-03: t1 asks which measure, t2 "o valor pago" is answered."""
    reply = "o valor pago"
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[AMBIGUOUS_ASK] = _measure(["valor do orçamento"], medida="ambigua")
    harness.measure_readings[reply] = _measure(["orçamento", "valor pago"])
    harness.references[reply] = []
    harness.agent_script = _one_tool_call_then_answer

    first = harness.turn(AMBIGUOUS_ASK, [])
    assert first.ambiguity is not None and first.ambiguity.decision == "ask_measure"
    assert harness.of_kind("agent") == []

    history = [ConversationTurn(question=AMBIGUOUS_ASK, answer=first.answer)]
    second = harness.turn(reply, history)

    assert second.ambiguity is not None
    assert second.ambiguity.decision == "answer"
    assert second.answer == "Foram pagos R$ 10."
    assert second.outcome == "full"

    second_turn = [r for r in harness.requests if r.prompt == reply]
    measure = [r for r in second_turn if r.kind == "measure"]
    reference = [r for r in second_turn if r.kind == "reference"]
    agent = [r for r in second_turn if r.kind == "agent"]
    assert len(measure) == 1 and len(reference) == 1 and agent
    for request in (measure[0], reference[0], agent[0]):
        prior = request.messages[:-1]
        assert [type(m) for m in prior] == [ModelRequest, ModelResponse], request.kind
        assert _prior_texts(request.messages) == [AMBIGUOUS_ASK, first.answer], request.kind
        # The check calls carry their instructions as a leading system part; nothing else
        # but the earlier turns' text is ever sent.
        parts = [p for m in prior for p in m.parts]
        if request.kind != "agent":
            assert isinstance(parts[0], SystemPromptPart), request.kind
            parts = parts[1:]
        assert all(isinstance(p, (UserPromptPart, TextPart)) for p in parts), request.kind


# --- US3 (T027) ----------------------------------------------------------------------


def test_follow_ups_are_asked_about_only_when_their_own_wording_is_ambiguous(
    tmp_path: Path, monkeypatch
) -> None:
    t1, t2, t3 = "Quanto foi pago pela AEB em 2012?", "e em 2013?", "e o orçamento de 2013?"
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[t1] = _measure(["pago"])
    harness.measure_readings[t2] = _measure([], medida="herdada")
    harness.measure_readings[t3] = _measure(["orçamento"], medida="ambigua")

    history: list[ConversationTurn] = []
    decisions: list[str] = []
    results: list[QuestionAnsweringResult] = []
    for message in (t1, t2, t3):
        result = harness.turn(message, history)
        assert result.ambiguity is not None
        decisions.append(result.ambiguity.decision)
        results.append(result)
        history = [*history, ConversationTurn(question=message, answer=result.answer)]

    assert decisions == ["answer", "answer", "ask_measure"]
    assert [r.prompt for r in harness.of_kind("agent")] == [t1, t2]
    assert results[2].outcome == "needs_clarification"
    assert not contains_amount(results[2].answer)
    assert [line["ambiguity"]["decision"] for line in harness.log_lines()] == decisions


# --- US6 (T033) ----------------------------------------------------------------------

INDEFINITE_ASK = "Quero saber quanto foi gasto em uma ação."
SATELLITE_FOLLOW_UP = "aquela do satélite"
EXACT_SATELLITE_ACTION = "Desenvolvimento do Satélite Lattes"
NAMES_CSV = DATASETS_ROOT / DATASET_KEY / "dados_gerais" / "tb_geral.csv"


def _sidecar() -> dict:
    return json.loads((BRIEFINGS_ROOT / f"{DATASET_KEY}.ambiguity.json").read_text())


def _briefings_with(tmp_path: Path, sidecar: dict) -> Path:
    """A briefings root holding the real briefing and a modified sidecar."""
    briefings = tmp_path / "briefings"
    briefings.mkdir()
    shutil.copy(BRIEFINGS_ROOT / f"{DATASET_KEY}.md", briefings / f"{DATASET_KEY}.md")
    (briefings / f"{DATASET_KEY}.ambiguity.json").write_text(json.dumps(sidecar, ensure_ascii=False))
    return briefings


def _stored_names() -> set[str]:
    table = pd.read_csv(NAMES_CSV, sep=None, engine="python")
    names = set(table["nome_acao"].dropna()) | set(table["nome_programa"].dropna())
    return {str(n) for n in names if str(n).strip()}


def test_an_indefinite_reference_gets_the_templated_entity_question(
    tmp_path: Path, monkeypatch
) -> None:
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[INDEFINITE_ASK] = _measure([])
    harness.references[INDEFINITE_ASK] = ["uma ação"]

    result = harness.turn(INDEFINITE_ASK, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "ask_entity"
    assert result.outcome == "needs_clarification"
    assert result.steps == []
    assert not result.errored
    assert "ação" in result.answer
    assert not contains_amount(result.answer)
    assert harness.of_kind("agent") == [], "the agent must not run when the check asks"
    assert len(harness.of_kind("reference")) == 1
    (reference,) = result.ambiguity.references or []
    assert reference.kind == "indefinite"
    assert reference.fields == ["nome_acao"]

    (line,) = harness.log_lines()
    assert line["outcome"] == "needs_clarification"
    assert line["ambiguity"]["decision"] == "ask_entity"
    (logged,) = line["ambiguity"]["references"]
    assert logged["reference"] == "uma ação"
    assert logged["kind"] == "indefinite"
    assert logged["fields"] == ["nome_acao"]


def test_a_reference_matching_several_names_gets_the_entity_question(
    tmp_path: Path, monkeypatch
) -> None:
    """clarification-insufficient-01 t2: "aquela do satélite" after the entity ask."""
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[INDEFINITE_ASK] = _measure([])
    harness.references[INDEFINITE_ASK] = ["uma ação"]
    harness.measure_readings[SATELLITE_FOLLOW_UP] = _measure([], medida="herdada")
    harness.references[SATELLITE_FOLLOW_UP] = [SATELLITE_FOLLOW_UP]

    first = harness.turn(INDEFINITE_ASK, [])
    assert first.ambiguity is not None and first.ambiguity.decision == "ask_entity"
    history = [ConversationTurn(question=INDEFINITE_ASK, answer=first.answer)]

    second = harness.turn(SATELLITE_FOLLOW_UP, history)

    assert second.ambiguity is not None
    assert second.ambiguity.decision == "ask_entity"
    assert second.outcome == "needs_clarification"
    (reference,) = second.ambiguity.references or []
    assert reference.kind == "matches"
    assert reference.match_count is not None and reference.match_count > 1
    assert harness.of_kind("agent") == []
    for name in _stored_names():
        assert name not in second.answer, name
    assert not any(ch.isdigit() for ch in second.answer)
    (reference_request,) = [r for r in harness.of_kind("reference") if r.prompt == SATELLITE_FOLLOW_UP]
    assert _prior_texts(reference_request.messages) == [INDEFINITE_ASK, first.answer]
    assert [line["ambiguity"]["decision"] for line in harness.log_lines()] == ["ask_entity"] * 2


def test_an_exact_name_beside_a_fragment_lets_the_agent_answer(
    tmp_path: Path, monkeypatch
) -> None:
    """The fragment guard: "satélite" matches many names, but an exact one identifies it."""
    message = f"Quanto foi pago no satélite, a ação {EXACT_SATELLITE_ACTION}?"
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[message] = _measure(["pago"])
    harness.references[message] = ["satélite", EXACT_SATELLITE_ACTION]
    harness.agent_script = _one_tool_call_then_answer

    result = harness.turn(message, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "answer"
    fragment, exact = result.ambiguity.references or []
    assert fragment.several
    assert exact.kind == "exact"
    assert harness.of_kind("agent"), "the agent must run on `answer`"
    assert result.answer == "Foram pagos R$ 10."
    assert result.outcome == "full"


def test_an_indefinite_reference_turns_the_subject_question_into_the_entity_question(
    tmp_path: Path, monkeypatch
) -> None:
    """Rule v4: "uma ação" with insufficient context gets the more specific entity ask."""
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[INDEFINITE_ASK] = _measure([], sufficient=False, medida="nao_se_aplica")
    harness.references[INDEFINITE_ASK] = ["uma ação"]

    result = harness.turn(INDEFINITE_ASK, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "ask_entity"
    assert result.outcome == "needs_clarification"
    assert "ação" in result.answer
    (reference,) = result.ambiguity.references or []
    assert reference.kind == "indefinite"
    assert harness.of_kind("agent") == []


def _rule_v3() -> AgentSettings:
    return AgentSettings(
        model_name="test", instrument=False, ambiguity_check=AmbiguityCheckConfig(rule="v3")
    )


def test_rule_v3_makes_no_reference_call_when_the_subject_question_is_already_decided(
    tmp_path: Path, monkeypatch
) -> None:
    harness = Harness(tmp_path, monkeypatch, settings=_rule_v3())
    harness.measure_readings[INDEFINITE_ASK] = _measure([], sufficient=False, medida="nao_se_aplica")
    harness.references[INDEFINITE_ASK] = ["uma ação"]

    result = harness.turn(INDEFINITE_ASK, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "ask_subject"
    assert result.ambiguity.references is None
    assert harness.of_kind("reference") == []
    assert harness.of_kind("agent") == []


NAMED_IN_PARENTHESES = "Qual foi o orçamento total (dotação) do ano de 2002?"
COUNT_IN_THE_BUDGET = "Quantos registros de ações orçamentárias existem no orçamento de 2006?"


def test_a_measure_named_in_the_message_wins_over_an_ambiguous_reading(
    tmp_path: Path, monkeypatch
) -> None:
    """Standalone #21: the model copied only "orçamento", but "dotação" names the measure."""
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[NAMED_IN_PARENTHESES] = _measure(["orçamento"], medida="ambigua")
    harness.agent_script = _one_tool_call_then_answer

    result = harness.turn(NAMED_IN_PARENTHESES, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "answer"
    assert harness.of_kind("agent")


def test_no_measure_question_when_no_value_is_asked(tmp_path: Path, monkeypatch) -> None:
    """Standalone #28: a count; "orçamento" is copied but the model reads no value asked."""
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[COUNT_IN_THE_BUDGET] = _measure(["orçamento"], medida="nao_se_aplica")
    harness.agent_script = _one_tool_call_then_answer

    result = harness.turn(COUNT_IN_THE_BUDGET, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "answer"
    assert harness.of_kind("agent")


@pytest.mark.parametrize(
    ("message", "medida"),
    [(NAMED_IN_PARENTHESES, "ambigua"), (COUNT_IN_THE_BUDGET, "nao_se_aplica")],
)
def test_rule_v3_asks_the_measure_on_any_counted_ambiguous_word(
    tmp_path: Path, monkeypatch, message: str, medida: str
) -> None:
    harness = Harness(tmp_path, monkeypatch, settings=_rule_v3())
    harness.measure_readings[message] = _measure(["orçamento"], medida=medida)

    result = harness.turn(message, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "ask_measure"


def test_no_reference_call_when_the_measure_question_is_already_decided(
    tmp_path: Path, monkeypatch
) -> None:
    message = "Qual foi o valor do orçamento de uma ação em 2005?"
    harness = Harness(tmp_path, monkeypatch)
    harness.measure_readings[message] = _measure(["valor do orçamento"], medida="ambigua")
    harness.references[message] = ["uma ação"]

    result = harness.turn(message, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "ask_measure"
    assert result.ambiguity.references is None
    assert harness.of_kind("reference") == []
    assert harness.of_kind("agent") == []


def test_no_reference_call_when_the_vocabulary_has_no_entity_fields(
    tmp_path: Path, monkeypatch
) -> None:
    sidecar = _sidecar()
    sidecar["entity_fields"] = []
    del sidecar["names_source"]
    del sidecar["period_field"]
    harness = Harness(tmp_path, monkeypatch, briefings_root=_briefings_with(tmp_path, sidecar))
    harness.measure_readings[INDEFINITE_ASK] = _measure([])
    harness.references[INDEFINITE_ASK] = ["uma ação"]
    harness.agent_script = _one_tool_call_then_answer

    result = harness.turn(INDEFINITE_ASK, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "answer"
    assert result.ambiguity.references is None
    assert harness.of_kind("reference") == []
    assert harness.of_kind("agent")
    assert result.answer == "Foram pagos R$ 10."


def test_a_failing_reference_call_falls_through_to_the_agent(tmp_path: Path, monkeypatch) -> None:
    settings = AgentSettings(model_name="test", instrument=False, api_key=SECRET)
    harness = Harness(tmp_path, monkeypatch, settings=settings)
    harness.measure_readings[INDEFINITE_ASK] = _measure(["gasto"])
    harness.reference_error = RuntimeError(f"provider rejected key {SECRET}")
    harness.agent_script = _one_tool_call_then_answer

    result = harness.turn(INDEFINITE_ASK, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "check_failed"
    assert result.ambiguity.measure_reading is not None, "the measure reading is kept"
    assert result.ambiguity.measure_reading.termos_de_medida == ["gasto"]
    assert result.ambiguity.counted_measure_words == ["gasto"]
    failure = result.ambiguity.failure
    assert failure is not None
    assert failure.type == "RuntimeError"
    assert SECRET not in failure.message
    assert len(harness.of_kind("reference")) == 1
    assert harness.of_kind("agent"), "the agent must run when the check fails"
    assert result.answer == "Foram pagos R$ 10."
    assert result.outcome == "full"
    assert not result.errored
    (line,) = harness.log_lines()
    assert line["ambiguity"]["decision"] == "check_failed"
    assert line["ambiguity"]["measure_reading"]["termos_de_medida"] == ["gasto"]
    assert SECRET not in json.dumps(line)


def test_a_failing_names_read_falls_through_to_the_agent(tmp_path: Path, monkeypatch) -> None:
    sidecar = _sidecar()
    sidecar["names_source"] = "dados_gerais/nao_existe.csv"
    harness = Harness(tmp_path, monkeypatch, briefings_root=_briefings_with(tmp_path, sidecar))
    harness.measure_readings[SATELLITE_FOLLOW_UP] = _measure([])
    harness.references[SATELLITE_FOLLOW_UP] = [SATELLITE_FOLLOW_UP]
    harness.agent_script = _one_tool_call_then_answer

    result = harness.turn(SATELLITE_FOLLOW_UP, [])

    assert result.ambiguity is not None
    assert result.ambiguity.decision == "check_failed"
    assert result.ambiguity.measure_reading is not None
    assert result.ambiguity.failure is not None
    assert len(harness.of_kind("reference")) == 1, "the failure is the read, after the call"
    assert result.ambiguity.references is None
    assert harness.of_kind("agent")
    assert result.answer == "Foram pagos R$ 10."
    assert result.outcome == "full"
