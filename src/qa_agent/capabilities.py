"""answer_question / answer_turn: the public entry points of qa_agent (contracts/answering.md,
008 contracts/conversational-answering.md).

Neither raises DatasetSelector*/DataAccessError/pydantic_ai exceptions to its caller —
every reachable failure is caught here and translated into a QuestionAnsweringResult
with a Portuguese answer and outcome="none" (research.md §10).

The caught exception is no longer discarded: it is described as a `FailureDetail`
(root-cause type, redacted and length-capped message, transient verdict) and carried on
both the returned result and the run log entry (006 contracts/failure-details.md). The
Portuguese answer texts themselves are unchanged.
"""

from datetime import datetime, timezone
from collections.abc import Sequence
from typing import MutableSequence

from pydantic import BaseModel
from pydantic_ai.messages import ModelMessage, ToolCallPart, ToolReturnPart
from pydantic_ai.models import Model

from dataset_selector.capabilities import select_dataset
from dataset_selector.exceptions import (
    BriefingNotFoundError,
    DatasetNotFoundError,
    NoBriefingsAvailableError,
)
from dataset_selector.models import DatasetSelectionResult
from dataset_selector.selector import DatasetSelector
from dataset_selector.usage_log import SelectionLogger

from qa_agent.agent_factory import build_agent, history_messages
from qa_agent.ambiguity import CheckVocabularySource, build_reply, load_words
from qa_agent.ambiguity_check import run_check
from qa_agent.conversation import ConversationContext, ConversationTurn, fit_history
from qa_agent.deps import AgentDeps
from qa_agent.failures import describe_failure, never_transient
from qa_agent.models import (
    ASK_DECISIONS,
    AgentAnswer,
    AmbiguityCheckResult,
    AgentRunLogEntry,
    ConversationLogContext,
    FailureDetail,
    Outcome,
    QuestionAnsweringResult,
    RetrievalStep,
)
from qa_agent.prompt_loader import fingerprint, render
from qa_agent.run_log import RunLogger
from qa_agent.settings import AgentSettings
from qa_agent.step_budget import RETRIEVAL_STEP_LIMIT, StepBudget
from qa_agent.transient import classify

_NO_DATASET_ANSWER = "Não foi possível determinar a base de dados para responder a esta pergunta."
_PROCESSING_FAILED_ANSWER = "Não foi possível processar a pergunta no momento."
_UNKNOWN_DATASET_KEY = "<none>"

def answer_question(
    question: str,
    *,
    selector: DatasetSelector,
    selection_logger: SelectionLogger,
    run_logger: RunLogger,
    settings: AgentSettings,
    vocabulary_source: CheckVocabularySource,
) -> QuestionAnsweringResult:
    """Answers a standalone question as the first turn of a new chat (012 FR-011).

    It shares selection, the ambiguity check, the agent and finalization with
    `answer_turn`, so for the same question it makes the same model requests, returns the
    same result and logs the same line, except the `conversation` block (SC-010)."""
    return _answer(
        question,
        history=(),
        log_context=None,
        selector=selector,
        selection_logger=selection_logger,
        run_logger=run_logger,
        settings=settings,
        vocabulary_source=vocabulary_source,
    )


def answer_turn(
    message: str,
    *,
    context: ConversationContext,
    selector: DatasetSelector,
    selection_logger: SelectionLogger,
    run_logger: RunLogger,
    settings: AgentSettings,
    vocabulary_source: CheckVocabularySource,
) -> QuestionAnsweringResult:
    """Answers one message of a conversation, using the earlier visible turns to interpret it.

    `answer_question` is this with no history and no conversation block: both delegate to
    `_answer`, so the check, grounding and failure rules cannot drift (012 FR-011).

    Dataset selection runs on the current `message` alone, every turn. The history is
    trimmed here, not by callers, with `fit_history(context.history,
    settings.history_char_limit)`, so the web UI and the conversation runner can never
    disagree on what the model sees (008 FR-011); the ambiguity check gets the same kept
    turns as the agent. Each turn gets a fresh step budget (FR-009) and the
    `settings.prompt_version` prompt, which its run log entry also records in its
    `conversation` block (FR-013).
    """
    kept = fit_history(context.history, settings.history_char_limit)
    log_context = ConversationLogContext(
        conversation_id=context.conversation_id,
        turn_index=context.turn_index,
        history_turns_used=len(kept),
        history_turns_dropped=len(context.history) - len(kept),
        history_char_limit=settings.history_char_limit,
        prompt_version=settings.prompt_version,
    )
    return _answer(
        message,
        history=kept,
        log_context=log_context,
        selector=selector,
        selection_logger=selection_logger,
        run_logger=run_logger,
        settings=settings,
        vocabulary_source=vocabulary_source,
    )


def _answer(
    message: str,
    *,
    history: Sequence[ConversationTurn],
    log_context: ConversationLogContext | None,
    selector: DatasetSelector,
    selection_logger: SelectionLogger,
    run_logger: RunLogger,
    settings: AgentSettings,
    vocabulary_source: CheckVocabularySource,
) -> QuestionAnsweringResult:
    """Select the dataset, run the ambiguity check, then either reply with the check's
    clarifying question or run the agent (012 contracts/ambiguity-check.md).

    A clarifying reply is templated: no agent run, no data query, outcome
    `needs_clarification`. The `answer` and `check_failed` decisions both run the agent
    exactly as it runs with the check off (FR-008, FR-009)."""
    prompt_version = settings.prompt_version
    try:
        selection = select_dataset(message, selector, selection_logger)
    except (NoBriefingsAvailableError, DatasetNotFoundError, BriefingNotFoundError) as exc:
        return _finalize(
            question=message,
            dataset_key=_UNKNOWN_DATASET_KEY,
            answer=_NO_DATASET_ANSWER,
            outcome="none",
            run_logger=run_logger,
            errored=True,
            failure=describe_failure(exc, secrets=[settings.api_key], classify=never_transient),
            log_context=log_context,
            prompt_version=prompt_version,
        )

    check: AmbiguityCheckResult | None = None
    if settings.ambiguity_check.enabled:
        check = run_check(
            message,
            history=history,
            selection=selection,
            vocabulary_source=vocabulary_source,
            settings=settings,
        )
        if check.decision in ASK_DECISIONS:
            return _finalize(
                question=message,
                dataset_key=selection.dataset_key,
                answer=_check_reply(check, selection.dataset_key, vocabulary_source, settings),
                outcome="needs_clarification",
                run_logger=run_logger,
                briefing_fingerprint=fingerprint(selection.briefing),
                log_context=log_context,
                ambiguity=check,
                prompt_version=prompt_version,
            )

    return _answer_with_selection(
        message,
        selection,
        run_logger=run_logger,
        settings=settings,
        history=history,
        prompt_version=prompt_version,
        log_context=log_context,
        ambiguity=check,
    )


def _check_reply(
    check: AmbiguityCheckResult,
    dataset_key: str,
    vocabulary_source: CheckVocabularySource,
    settings: AgentSettings,
) -> str:
    # The check just loaded both successfully; an ask decision implies they exist.
    return build_reply(
        check.decision,
        check.references,
        vocabulary_source.get(dataset_key),
        load_words(settings.ambiguity_check.words),
    )


def _answer_with_selection(
    question: str,
    selection: DatasetSelectionResult,
    *,
    run_logger: RunLogger,
    settings: AgentSettings,
    model_override: Model | str | None = None,
    capture_deps: MutableSequence[AgentDeps] | None = None,
    history: Sequence[ConversationTurn] = (),
    prompt_version: str | None = None,
    log_context: ConversationLogContext | None = None,
    ambiguity: AmbiguityCheckResult | None = None,
) -> QuestionAnsweringResult:
    """Runs the agent for an already-resolved dataset selection and logs the result.

    The shared core of `answer_question` and `answer_turn`, so the no-fabrication,
    failure-translation and outcome-clamp rules cannot drift between the two paths (008
    FR-012). `history` (already trimmed by the caller) is sent as prior text-only
    messages, `prompt_version` overrides `settings.prompt_version` and `log_context` is
    recorded on the run log entry, and `ambiguity` (the check's result, if it ran) on both the
    result and the log entry. Their defaults reproduce the standalone call exactly: no
    message history, the configured prompt version, `conversation=None` and no check.

    Split out of `answer_question` so contract tests can inject a scripted
    `pydantic_ai` test-double model (`model_override`) without a live model call —
    `AgentSettings.model_name` is a plain `str` (Engineering Principle 7) and cannot
    itself carry a test double, and `pydantic-ai`'s own model-override mechanism is
    scoped to a specific `Agent` instance, which `answer_question` never exposes.
    `capture_deps`, if given, has the run's `AgentDeps` appended to it so a test can
    inspect `step_budget` after the call — another test-only seam for the same reason.
    """
    step_budget = StepBudget(limit=RETRIEVAL_STEP_LIMIT)
    deps = AgentDeps(
        dataset=selection.dataset,
        dataset_key=selection.dataset_key,
        step_budget=step_budget,
        text_matching=settings.text_matching,
    )
    if capture_deps is not None:
        capture_deps.append(deps)
    agent = build_agent(settings)
    prompt_version = prompt_version or settings.prompt_version
    system_prompt = render(selection.briefing, prompt_version)
    briefing_fingerprint = fingerprint(selection.briefing)
    message_history = history_messages(history)

    try:
        run_result = agent.run_sync(
            question,
            deps=deps,
            instructions=system_prompt,
            model=model_override,
            message_history=message_history or None,
        )
    except Exception as exc:
        return _finalize(
            question=question,
            dataset_key=selection.dataset_key,
            answer=_PROCESSING_FAILED_ANSWER,
            outcome="none",
            run_logger=run_logger,
            errored=True,
            failure=describe_failure(exc, secrets=[settings.api_key], classify=classify),
            briefing_fingerprint=briefing_fingerprint,
            log_context=log_context,
            ambiguity=ambiguity,
            prompt_version=prompt_version,
        )

    agent_answer: AgentAnswer = run_result.output
    outcome = _clamp_outcome(reported=agent_answer.outcome, budget=step_budget)
    # `new_messages()` excludes the history, so `steps` are current-turn only (research.md
    # R2). On the standalone path it equals `all_messages()`.
    steps = _extract_steps(run_result.new_messages())

    return _finalize(
        question=question,
        dataset_key=selection.dataset_key,
        answer=agent_answer.answer,
        outcome=outcome,
        run_logger=run_logger,
        steps=steps,
        briefing_fingerprint=briefing_fingerprint,
        log_context=log_context,
        ambiguity=ambiguity,
        prompt_version=prompt_version,
    )


def _extract_steps(messages: list[ModelMessage]) -> list[RetrievalStep]:
    steps: list[RetrievalStep] = []
    calls_by_id: dict[str, ToolCallPart] = {}
    for message in messages:
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                calls_by_id[part.tool_call_id] = part
            elif isinstance(part, ToolReturnPart):
                call = calls_by_id.get(part.tool_call_id)
                if call is None:
                    continue
                arguments = call.args_as_dict() if isinstance(call.args, str) else dict(call.args or {})
                content = part.content
                if isinstance(content, BaseModel):
                    result_summary = content.model_dump_json()
                else:
                    result_summary = str(content)
                steps.append(
                    RetrievalStep(
                        tool_name=call.tool_name,
                        arguments=arguments,
                        result_summary=result_summary,
                    )
                )
    return steps


def _clamp_outcome(
    *, reported: Outcome, budget: StepBudget
) -> Outcome:
    """The final outcome for the model's reported one (008 data-model.md "Outcome clamp").

    | reported              | successes == 0        | successes >= 1        |
    |-----------------------|-----------------------|-----------------------|
    | full                  | none                  | full                  |
    | partial               | none                  | partial               |
    | none                  | none                  | none                  |
    | needs_clarification   | needs_clarification   | needs_clarification   |

    An answer can't claim data it never retrieved, so `full`/`partial` with no successful
    tool call become `none`. `needs_clarification` is exempt: a clarifying question makes
    no data claim and is often correct with zero tool calls. If it leaks amounts anyway,
    the grader's amount check catches that (008 research §2). Errored paths never reach
    this function; they are finalized with `outcome="none"` directly.
    """
    if reported == "needs_clarification":
        return reported
    if budget.successes == 0:
        return "none"
    return reported


def _finalize(
    *,
    question: str,
    dataset_key: str,
    answer: str,
    outcome: Outcome,
    run_logger: RunLogger,
    steps: list[RetrievalStep] | None = None,
    errored: bool = False,
    failure: FailureDetail | None = None,
    briefing_fingerprint: str | None = None,
    log_context: ConversationLogContext | None = None,
    ambiguity: AmbiguityCheckResult | None = None,
    prompt_version: str | None = None,
) -> QuestionAnsweringResult:
    run_logger.log(
        AgentRunLogEntry(
            question=question,
            dataset_key=dataset_key,
            outcome=outcome,
            timestamp=datetime.now(timezone.utc),
            failure=failure,
            conversation=log_context,
            ambiguity=ambiguity,
            prompt_version=prompt_version,
        )
    )
    return QuestionAnsweringResult(
        answer=answer,
        dataset_key=dataset_key,
        outcome=outcome,
        steps=steps or [],
        errored=errored,
        failure=failure,
        briefing_fingerprint=briefing_fingerprint,
        ambiguity=ambiguity,
    )
