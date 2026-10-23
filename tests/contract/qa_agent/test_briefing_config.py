"""The briefing configuration reaches the prompt and the run log (011 FR-007–FR-010,
contracts/briefing-sources-and-rendering.md test map).

The real `QaAgentQuestionAnswerer` runs end to end, built from a `BriefingSettings`; the only
substitution is a scripted `FunctionModel` injected through the `_answer_with_selection`
model-override seam, as in the other qa_agent contract tests.
"""

import json
import shutil
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

import qa_agent.capabilities as qa_capabilities
from briefings.loader import load_briefing
from briefings.render import renderer_for
from qa_agent.answerer import QaAgentQuestionAnswerer
from qa_agent.models import BriefingConfig
from qa_agent.prompt_loader import fingerprint
from qa_agent.settings import BriefingSettings

REPO_ROOT = Path(__file__).parent.parent.parent.parent
STRUCTURED_ROOT = REPO_ROOT / "data" / "briefings"
MARKDOWN_ROOT = REPO_ROOT / "data" / "briefings_markdown"
DATASET_KEY = "orcamentos-aeb-csv"
# The Markdown briefing's fingerprint before this feature moved it (011 T003): the move is
# byte-identical, so the Markdown source must reproduce it exactly (US2-4).
MARKDOWN_FINGERPRINT = "4f2597d6ed811d6f2f30787aaf7a7f7b894ac82cbf261483fa2a03bffd730710"


class Harness:
    def __init__(self, tmp_path: Path, monkeypatch, briefing: BriefingSettings) -> None:
        self.log_path = tmp_path / "runs.jsonl"
        self.instructions: list[str | None] = []
        self.answerer = QaAgentQuestionAnswerer(
            "test",
            briefing=briefing,
            selection_log_path=tmp_path / "selections.jsonl",
            run_log_path=self.log_path,
        )

        def scripted(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            self.instructions.append(info.instructions)
            return ModelResponse(parts=[TextPart(json.dumps({"answer": "ok", "outcome": "none"}))])

        real = qa_capabilities._answer_with_selection
        model = FunctionModel(scripted)
        monkeypatch.setattr(
            qa_capabilities, "_answer_with_selection",
            lambda *args, **kwargs: real(*args, model_override=model, **kwargs),
        )

    def log(self) -> dict:
        [line] = self.log_path.read_text().splitlines()
        return json.loads(line)


@pytest.mark.parametrize("renderer", ["yaml", "markdown"])
def test_structured_yaml_briefing_reaches_prompt_and_log(tmp_path: Path, monkeypatch, renderer: str) -> None:
    harness = Harness(
        tmp_path, monkeypatch,
        BriefingSettings(source="structured", root=STRUCTURED_ROOT, renderer=renderer),  # type: ignore[arg-type]
    )

    result = harness.answerer.answer("Quanto a AEB pagou em 2010?")

    rendered = renderer_for(renderer).render(load_briefing(STRUCTURED_ROOT / f"{DATASET_KEY}.yaml"))  # type: ignore[arg-type]
    [instructions] = harness.instructions
    # pydantic-ai strips the trailing newline of the instructions.
    assert instructions is not None and rendered.strip() in instructions
    assert result.briefing_fingerprint == fingerprint(rendered)
    assert harness.log()["briefing"] == {
        "source": "structured",
        "renderer": renderer,
        "root": "data/briefings",
        "fingerprint": fingerprint(rendered),
    }


def test_markdown_source_fingerprint_unchanged(tmp_path: Path, monkeypatch) -> None:
    harness = Harness(tmp_path, monkeypatch, BriefingSettings(source="markdown", root=MARKDOWN_ROOT))

    result = harness.answerer.answer("Quanto a AEB pagou em 2010?")

    assert result.briefing_fingerprint == MARKDOWN_FINGERPRINT
    assert harness.log()["briefing"] == {
        "source": "markdown",
        "renderer": None,
        "root": "data/briefings_markdown",
        "fingerprint": MARKDOWN_FINGERPRINT,
    }


def test_conflict_surfaces_as_selection_failure(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "briefings"
    root.mkdir()
    shutil.copy(STRUCTURED_ROOT / f"{DATASET_KEY}.yaml", root)
    shutil.copy(MARKDOWN_ROOT / f"{DATASET_KEY}.md", root)
    harness = Harness(tmp_path, monkeypatch, BriefingSettings(source="structured", root=root))

    result = harness.answerer.answer("Quanto a AEB pagou em 2010?")

    assert result.errored
    assert result.failure is not None and result.failure.type == "BriefingConflictError"
    assert result.answer == qa_capabilities._NO_DATASET_ANSWER
    assert harness.instructions == []
    entry = harness.log()
    assert entry["briefing"] is None
    assert entry["failure"]["type"] == "BriefingConflictError"


def test_schema_error_surfaces_as_selection_failure(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "briefings"
    root.mkdir()
    (root / f"{DATASET_KEY}.yaml").write_text("version: '1'\nname: orcamentos-aeb-csv\n", encoding="utf-8")
    harness = Harness(tmp_path, monkeypatch, BriefingSettings(source="structured", root=root))

    result = harness.answerer.answer("Quanto a AEB pagou em 2010?")

    assert result.errored
    assert result.failure is not None and result.failure.type == "BriefingSchemaError"
    assert harness.log()["briefing"] is None


def test_answerer_exposes_briefing_config(tmp_path: Path) -> None:
    answerer = QaAgentQuestionAnswerer(
        "test",
        briefing=BriefingSettings(source="structured", root=STRUCTURED_ROOT, renderer="markdown"),
        selection_log_path=tmp_path / "s.jsonl",
        run_log_path=tmp_path / "r.jsonl",
    )
    assert answerer.briefing_config == BriefingConfig(
        source="structured", renderer="markdown", root="data/briefings"
    )
    outside = QaAgentQuestionAnswerer("test", briefing=BriefingSettings(root=tmp_path))
    assert outside.briefing_config == BriefingConfig(source="markdown", renderer=None, root=str(tmp_path))
