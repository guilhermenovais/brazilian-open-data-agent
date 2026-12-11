"""008 SC-007 / FR-014 regression on the shared agent helper, `_answer_with_selection`.

Since 012 the standalone `answer_question` is the first turn of a new chat: it goes through
the same `_answer` as `answer_turn` (selection, ambiguity check, agent), with no history and
no conversation block (012 FR-011; the full equality is `test_path_equality.py`). These
assertions stay about the helper: with its keyword defaults (no `history`, no
`log_context`, no check result), the model receives exactly one request holding only the
question and the instructions of `settings.prompt_version` (here pinned to v1, so the
input is the same as before 008), and the run log records `"conversation": null`.
"""

import json
from pathlib import Path

from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from dataset_selector.briefing import FileBriefingSource
from dataset_selector.capabilities import select_dataset
from dataset_selector.locator import LocalDatasetLocator
from dataset_selector.selector import StaticDatasetSelector
from dataset_selector.usage_log import JsonlSelectionLogger
from qa_agent.capabilities import _answer_with_selection
from qa_agent.prompt_loader import render
from qa_agent.run_log import JsonlRunLogger
from qa_agent.settings import AgentSettings

REPO_ROOT = Path(__file__).parent.parent.parent.parent
BRIEFINGS_ROOT = REPO_ROOT / "data" / "briefings"
DATASETS_ROOT = REPO_ROOT / "data" / "datasets"
QUESTION = "Quanto foi pago pela AEB em 2013?"


def test_standalone_call_sends_only_the_question_with_v1_instructions(tmp_path: Path) -> None:
    received: list[tuple[list[ModelMessage], str | None]] = []

    def scripted(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        received.append((list(messages), info.instructions))
        return ModelResponse(parts=[TextPart(json.dumps({"answer": "ok", "outcome": "full"}))])

    selection = select_dataset(
        QUESTION,
        selector=StaticDatasetSelector(
            briefing_source=FileBriefingSource(BRIEFINGS_ROOT),
            locator=LocalDatasetLocator(DATASETS_ROOT),
        ),
        logger=JsonlSelectionLogger(tmp_path / "selections.jsonl"),
    )
    log_path = tmp_path / "runs.jsonl"

    _answer_with_selection(
        QUESTION,
        selection,
        run_logger=JsonlRunLogger(log_path),
        settings=AgentSettings(model_name="test", instrument=False, prompt_version="v1"),
        model_override=FunctionModel(scripted),
    )

    assert len(received) == 1
    messages, instructions = received[0]
    assert len(messages) == 1
    request = messages[0]
    assert isinstance(request, ModelRequest)
    user_parts = [p for p in request.parts if isinstance(p, UserPromptPart)]
    assert [p.content for p in user_parts] == [QUESTION]
    # pydantic-ai strips surrounding whitespace from instructions before sending them.
    assert instructions == render(selection.briefing, version="v1").strip()

    log_line = json.loads(log_path.read_text().splitlines()[0])
    assert "conversation" in log_line
    assert log_line["conversation"] is None
