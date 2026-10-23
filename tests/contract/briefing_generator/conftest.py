"""A scripted generator model for the briefing_generator contract tests (FunctionModel).

`ScriptedGenerator` answers the dataset-level call with `dataset` and each file call with
`files[<name>]` (default: a bare `{"dataset": <name>}`), recording every prompt it gets.
"""

import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

DATASETS = Path(__file__).parent.parent.parent / "fixtures" / "briefings" / "datasets"
FILE_PROFILE = "## Perfil do arquivo\n\n"
SAMPLES = "\n\n## Primeiras linhas do arquivo"

MINI_DATASET = {
    "title": "Fatos mini",
    "description": "Valores empenhados e pagos por unidade e ano.",
    "grain": "um fato de uma unidade em um ano",
    "entities": ["Agência Alfa"],
    "period_field": "ano",
    "roles": {"geral": "primary"},
    "question_terms": [{"terms": ["pago"], "field": "valor_pago"}],
}


def first_prompt(messages: list[ModelMessage]) -> str:
    for message in messages:
        if isinstance(message, ModelRequest):
            for part in message.parts:
                if isinstance(part, UserPromptPart) and isinstance(part.content, str):
                    return part.content
    raise AssertionError("no user prompt")


def file_name(prompt: str) -> str | None:
    if FILE_PROFILE not in prompt:
        return None
    return json.loads(prompt.split(FILE_PROFILE, 1)[1].split(SAMPLES, 1)[0])["name"]


class ScriptedGenerator:
    def __init__(self, dataset: dict | None = None, files: dict[str, dict] | None = None,
                 invalid_times: int = 0, raises: BaseException | None = None) -> None:
        self.dataset = dataset if dataset is not None else MINI_DATASET
        self.files = files or {}
        self.invalid_times = invalid_times
        self.raises = raises
        self.prompts: list[str] = []
        self.infos: list[AgentInfo] = []
        self.requests = 0

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.requests += 1
        self.infos.append(info)
        if self.raises is not None:
            raise self.raises
        prompt = first_prompt(messages)
        if len(messages) == 1:
            self.prompts.append(prompt)
        name = file_name(prompt)
        if self.invalid_times > 0:
            self.invalid_times -= 1
            args: dict = {"title": ""} if name is None else {"fields": "not a list"}
        elif name is None:
            args = self.dataset
        else:
            args = self.files.get(name, {"dataset": name})
        return ModelResponse(parts=[ToolCallPart(tool_name=info.output_tools[0].name, args=json.dumps(args))])

    def model(self) -> FunctionModel:
        return FunctionModel(self)


@pytest.fixture
def env(tmp_path: Path, monkeypatch) -> Path:
    """Generator settings pointing at tmp output/log and the fixture datasets."""
    monkeypatch.setenv("BRIEFING_GEN_MODEL_NAME", "scripted")
    monkeypatch.setenv("BRIEFING_GEN_OUTPUT_ROOT", str(tmp_path / "out"))
    monkeypatch.setenv("BRIEFING_GEN_DATASETS_ROOT", str(DATASETS))
    monkeypatch.setenv("BRIEFING_GEN_LOG_PATH", str(tmp_path / "generations.jsonl"))
    monkeypatch.setenv("BRIEFING_GEN_INSTRUMENT", "false")
    for var in ("BRIEFING_GEN_BASE_URL", "BRIEFING_GEN_API_KEY", "BRIEFING_GEN_SEED", "BRIEFING_GEN_TEMPERATURE"):
        monkeypatch.delenv(var, raising=False)
    return tmp_path


def log_entries(tmp_path: Path) -> list[dict]:
    path = tmp_path / "generations.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@pytest.fixture
def scripted():
    """The `ScriptedGenerator` class (tests import nothing from conftest under importlib mode)."""
    return ScriptedGenerator


@pytest.fixture
def read_log(env: Path):
    return lambda: log_entries(env)


@pytest.fixture
def mini_dataset() -> dict:
    return dict(MINI_DATASET)
