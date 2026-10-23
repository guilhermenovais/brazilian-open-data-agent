"""QuestionAnswerer: the seam over `qa_agent.answer_question` (research.md R2).

Lives here rather than under `testset_runner` because `web_ui` is a second consumer with
no dataset-specific logic of its own — a leaf-package cross-import (`web_ui` importing
from `testset_runner`) would be backwards layering, so the seam moved up to `qa_agent`,
where both `testset_runner` and `web_ui` can depend on it directly.

`QaAgentQuestionAnswerer` is built once per run/process from a model/base-url/api-key
target — one `AgentSettings`, one `StaticDatasetSelector`, one selection/run logger pair,
all reused across every question; nothing here carries per-question state. It implements
both `QuestionAnswerer` and `ConversationalAnswerer`; a conversation's history always
arrives with each call, never stored here (008 research.md R1).
"""

from pathlib import Path
from typing import Protocol

from briefings.render import renderer_for
from dataset_selector.briefing import BriefingSource, FileBriefingSource, StructuredBriefingSource
from dataset_selector.locator import LocalDatasetLocator
from dataset_selector.selector import StaticDatasetSelector
from dataset_selector.usage_log import JsonlSelectionLogger

from data_access.text_matching import TextMatchingConfig
from qa_agent.capabilities import answer_question, answer_turn
from qa_agent.conversation import ConversationContext
from qa_agent.models import BriefingConfig, QuestionAnsweringResult
from qa_agent.prompt_loader import check_version
from qa_agent.run_log import JsonlRunLogger
from qa_agent.settings import REPO_ROOT, AgentSettings, BriefingSettings

DEFAULT_DATASETS_ROOT = REPO_ROOT / "data" / "datasets"
DEFAULT_SELECTION_LOG_PATH = REPO_ROOT / "data" / "logs" / "dataset_selections.jsonl"
DEFAULT_RUN_LOG_PATH = REPO_ROOT / "data" / "logs" / "qa_agent_runs.jsonl"


def briefing_source_from(settings: BriefingSettings) -> BriefingSource:
    """The one place the briefing format is chosen (Engineering Principle 3)."""
    if settings.source == "structured":
        return StructuredBriefingSource(settings.root, renderer_for(settings.renderer))
    return FileBriefingSource(settings.root)


def briefing_config_of(answerer: object) -> BriefingConfig | None:
    """The answerer's `briefing_config`, or `None` for one that has none (a test double or
    a third-party answerer), so the runners record it without widening their protocols."""
    config = getattr(answerer, "briefing_config", None)
    return config if isinstance(config, BriefingConfig) else None


class QuestionAnswerer(Protocol):
    def answer(self, question: str) -> QuestionAnsweringResult: ...


class ConversationalAnswerer(Protocol):
    """Answers one message of a conversation, given the earlier visible turns (008).

    Two consumers (Eng. Principle 2): the web UI chat, which rebuilds `context` from the
    browser's payload on every request, and `testset_runner`'s conversation runner, which
    replays scripted conversations turn by turn. Kept separate from `QuestionAnswerer.answer`
    so the standalone contract, and every existing double of it, stays untouched.
    """

    def answer_turn(self, message: str, context: ConversationContext) -> QuestionAnsweringResult: ...


class QaAgentQuestionAnswerer:
    def __init__(
        self,
        model_name: str,
        base_url: str | None = None,
        *,
        api_key: str | None = None,
        prompt_version: str | None = None,
        briefing: BriefingSettings | None = None,
        datasets_root: str | Path = DEFAULT_DATASETS_ROOT,
        selection_log_path: str | Path = DEFAULT_SELECTION_LOG_PATH,
        run_log_path: str | Path = DEFAULT_RUN_LOG_PATH,
        history_char_limit: int = 16_000,
        text_matching: TextMatchingConfig = TextMatchingConfig(),
    ) -> None:
        """`prompt_version=None` lets `AgentSettings` resolve it (QA_AGENT_PROMPT_VERSION,
        then the default). An explicit unknown version raises `UnknownPromptVersionError`
        before anything else is built. It applies to `answer` only: `answer_turn` always
        uses `CONVERSATION_PROMPT_VERSION`.

        `briefing=None` lets `BriefingSettings` resolve it (QA_BRIEFING_* env vars, then the
        defaults). The briefing source is built from it once, here (011 research.md R4)."""
        briefing = briefing if briefing is not None else BriefingSettings()
        if prompt_version is None:
            self._settings = AgentSettings(
                model_name=model_name,
                base_url=base_url,
                api_key=api_key,
                history_char_limit=history_char_limit,
                text_matching=text_matching,
                briefing=briefing,
            )
        else:
            check_version(prompt_version)
            self._settings = AgentSettings(
                model_name=model_name,
                base_url=base_url,
                api_key=api_key,
                prompt_version=prompt_version,
                history_char_limit=history_char_limit,
                text_matching=text_matching,
                briefing=briefing,
            )
        self._selector = StaticDatasetSelector(
            briefing_source=briefing_source_from(briefing),
            locator=LocalDatasetLocator(datasets_root),
        )
        self._selection_logger = JsonlSelectionLogger(selection_log_path)
        self._run_logger = JsonlRunLogger(run_log_path)

    @property
    def prompt_version(self) -> str:
        """The prompt version this answerer actually uses."""
        return self._settings.prompt_version

    def answer(self, question: str) -> QuestionAnsweringResult:
        return answer_question(
            question,
            selector=self._selector,
            selection_logger=self._selection_logger,
            run_logger=self._run_logger,
            settings=self._settings,
        )

    @property
    def briefing_config(self) -> BriefingConfig:
        """The briefing source, renderer and root this answerer reads, so callers can
        record them (011 FR-010)."""
        return BriefingConfig.from_settings(self._settings.briefing)

    @property
    def history_char_limit(self) -> int:
        """The history limit `answer_turn` applies, so callers can record it."""
        return self._settings.history_char_limit

    @property
    def text_matching(self) -> TextMatchingConfig:
        """The text-matching config the data tools use, so callers can record it (009)."""
        return self._settings.text_matching

    def answer_turn(self, message: str, context: ConversationContext) -> QuestionAnsweringResult:
        return answer_turn(
            message,
            context=context,
            selector=self._selector,
            selection_logger=self._selection_logger,
            run_logger=self._run_logger,
            settings=self._settings,
        )
