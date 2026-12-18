"""Contract test for the one answering path (012 contracts/paths-and-records.md, SC-010).

For each of the 50 standalone questions, `answer_question(q)` and `answer_turn(q, ...)`
on the first turn of a new chat (empty history) must send the model the same requests
(messages, instructions, tool definitions), return the same result and write the same log
line, apart from the `conversation` block.

The only substitution is the model: `qa_agent.agent_factory.build_model` is patched to
return a recording `FunctionModel`, shared by the two check calls and the agent, which
tells them apart by the request's single output tool (`classificar` is the measure call,
`extrair` the reference call, anything else the answering agent).
"""

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelResponse,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

import qa_agent.agent_factory as agent_factory
from dataset_selector.briefing import FileBriefingSource
from dataset_selector.locator import LocalDatasetLocator
from dataset_selector.selector import StaticDatasetSelector
from dataset_selector.usage_log import JsonlSelectionLogger
from qa_agent.ambiguity import FileCheckVocabularySource, named_measure_wordings
from qa_agent.capabilities import answer_question, answer_turn
from qa_agent.conversation import ConversationContext
from qa_agent.run_log import JsonlRunLogger
from qa_agent.settings import AgentSettings

REPO_ROOT = Path(__file__).parent.parent.parent.parent
BRIEFINGS_ROOT = REPO_ROOT / "data" / "briefings"
DATASETS_ROOT = REPO_ROOT / "data" / "datasets"
TESTSET = REPO_ROOT / "data" / "testsets" / "orcamentos-aeb-csv.json"

MEASURE_TOOL = "classificar"
REFERENCE_TOOL = "extrair"

QUESTIONS: list[str] = [item["question"] for item in json.loads(TESTSET.read_text())]
# The "orçamento" questions that name no measure: rule v4 doesn't ask the others.
ORCAMENTO_QUESTIONS = [
    q for q in QUESTIONS
    if "orçamento" in q.lower()
    and not named_measure_wordings(
        q, FileCheckVocabularySource(BRIEFINGS_ROOT).get("orcamentos-aeb-csv")
    )
]

# Message keys whose values differ between two otherwise identical runs: pydantic-ai
# stamps every run with a fresh id (`conversation_id`, unrelated to our chat id) and
# every message with the time.
VOLATILE_KEYS = {"timestamp", "tool_call_id", "run_id", "conversation_id"}


def _reading(terms: list[str], *, sufficient: bool, medida: str) -> dict:
    return {
        "termos_de_medida": terms,
        "assunto_na_mensagem": True,
        "contexto_suficiente": sufficient,
        "medida": medida,
    }


# scenario -> (measure reading, expected check decision)
SCENARIOS: dict[str, tuple[dict, str]] = {
    "answer": (_reading([], sufficient=True, medida="nao_se_aplica"), "answer"),
    "ask_subject": (_reading([], sufficient=False, medida="nao_se_aplica"), "ask_subject"),
    "ask_measure": (_reading(["orçamento"], sufficient=True, medida="ambigua"), "ask_measure"),
}


def _strip(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if k not in VOLATILE_KEYS}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


def _tools(tools: list) -> list[dict]:
    return [dataclasses.asdict(t) for t in tools]


def _snapshot(kind: str, messages: list[ModelMessage], info: AgentInfo) -> dict:
    return {
        "kind": kind,
        "messages": _strip(ModelMessagesTypeAdapter.dump_python(messages, mode="json")),
        "instructions": info.instructions,
        "function_tools": _tools(info.function_tools),
        "output_tools": _tools(info.output_tools),
        "allow_text_output": info.allow_text_output,
        "model_settings": info.model_settings,
    }


class Recorder:
    """Patches the model with a scripted `FunctionModel` and records every request."""

    def __init__(self, monkeypatch, reading: dict) -> None:
        self.requests: list[dict] = []

        def dispatch(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            tool = info.output_tools[0].name if info.output_tools else None
            if tool == MEASURE_TOOL:
                self.requests.append(_snapshot("measure", messages, info))
                return ModelResponse(parts=[ToolCallPart(tool_name=MEASURE_TOOL, args=reading)])
            if tool == REFERENCE_TOOL:
                self.requests.append(_snapshot("reference", messages, info))
                return ModelResponse(
                    parts=[ToolCallPart(tool_name=REFERENCE_TOOL, args={"mencoes": []})]
                )
            self.requests.append(_snapshot("agent", messages, info))
            return ModelResponse(
                parts=[TextPart(json.dumps({"answer": "ok", "outcome": "full"}))]
            )

        model = FunctionModel(dispatch)
        monkeypatch.setattr(agent_factory, "build_model", lambda settings: model)

    def take(self) -> list[dict]:
        taken, self.requests = self.requests, []
        return taken


def _log_line(path: Path) -> dict:
    lines = path.read_text().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    entry.pop("timestamp")
    return entry


def _run_both(question: str, scenario: str, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("QA_AGENT_PROMPT_VERSION", raising=False)
    monkeypatch.delenv("QA_AGENT_CONVERSATION_PROMPT_VERSION", raising=False)
    reading, expected_decision = SCENARIOS[scenario]
    recorder = Recorder(monkeypatch, reading)
    settings = AgentSettings(model_name="test", instrument=False)
    selector = StaticDatasetSelector(
        briefing_source=FileBriefingSource(BRIEFINGS_ROOT),
        locator=LocalDatasetLocator(DATASETS_ROOT),
    )
    selection_logger = JsonlSelectionLogger(tmp_path / "selections.jsonl")
    vocabulary_source = FileCheckVocabularySource(BRIEFINGS_ROOT)

    standalone = answer_question(
        question,
        selector=selector,
        selection_logger=selection_logger,
        run_logger=JsonlRunLogger(tmp_path / "a.jsonl"),
        settings=settings,
        vocabulary_source=vocabulary_source,
    )
    standalone_requests = recorder.take()

    turn = answer_turn(
        question,
        context=ConversationContext(conversation_id="c", turn_index=1, history=[]),
        selector=selector,
        selection_logger=selection_logger,
        run_logger=JsonlRunLogger(tmp_path / "b.jsonl"),
        settings=settings,
        vocabulary_source=vocabulary_source,
    )
    turn_requests = recorder.take()

    # The scenario really took the intended branch.
    assert standalone.ambiguity is not None
    assert standalone.ambiguity.decision == expected_decision
    kinds = [r["kind"] for r in standalone_requests]
    if expected_decision == "answer":
        assert kinds[0] == "measure" and kinds[-1] == "agent"
    else:
        # Rule v4 also runs the reference call on a subject ask; never the agent.
        assert kinds[0] == "measure" and "agent" not in kinds
        assert standalone.outcome == "needs_clarification"

    assert turn_requests == standalone_requests
    assert turn.model_dump() == standalone.model_dump()

    standalone_line = _log_line(tmp_path / "a.jsonl")
    turn_line = _log_line(tmp_path / "b.jsonl")
    assert standalone_line.pop("conversation") is None
    assert turn_line.pop("conversation") is not None
    assert turn_line == standalone_line


@pytest.mark.parametrize("scenario", ["answer", "ask_subject"])
@pytest.mark.parametrize("question", QUESTIONS)
def test_first_turn_equals_standalone(question, scenario, tmp_path, monkeypatch):
    _run_both(question, scenario, tmp_path, monkeypatch)


def test_testset_has_fifty_questions():
    assert len(QUESTIONS) == 50
    assert ORCAMENTO_QUESTIONS


@pytest.mark.parametrize("question", ORCAMENTO_QUESTIONS)
def test_first_turn_equals_standalone_ask_measure(question, tmp_path, monkeypatch):
    _run_both(question, "ask_measure", tmp_path, monkeypatch)
