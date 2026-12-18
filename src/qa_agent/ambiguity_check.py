"""run_check: the ambiguity check before the agent (012 contracts/ambiguity-check.md).

The pydantic-ai wiring of the check; the rule itself is in `qa_agent.ambiguity`. Two
narrow calls with no tools (research R2): the measure call always runs, and the reference
call runs only when the dataset declares checked entity fields and the measure rules let
the turn through (or, rule v4, when the subject rule asks: an indefinite reference turns
that into the entity question). The model only copies words out of the message and rates the
context; the decision is code (Principle VI).

The check never raises and never blocks a turn: any failure is recorded as
`check_failed`, and the turn goes on to the agent as if the check were off (research R8).
"""

from collections.abc import Sequence
from typing import Any

import pandas as pd
from pydantic_ai.messages import ModelRequest, SystemPromptPart
from pydantic_ai.models import Model

from data_access.text_matching import MatchRules
from dataset_selector.models import DatasetSelectionResult
from qa_agent.agent_factory import build_check_agent, history_messages
from qa_agent.ambiguity import (
    CheckCall,
    CheckVocabularySource,
    counted_measure_words,
    decide,
    load_check_prompts,
    load_words,
    render_check_calls,
    resolve_reference,
)
from qa_agent.conversation import ConversationTurn
from qa_agent.failures import describe_failure
from qa_agent.models import AmbiguityCheckResult, MeasureReading, ReferenceReading, ReferenceResolution
from qa_agent.settings import AgentSettings
from qa_agent.transient import classify


def run_check(
    message: str,
    *,
    history: Sequence[ConversationTurn],
    selection: DatasetSelectionResult,
    vocabulary_source: CheckVocabularySource,
    settings: AgentSettings,
    model_override: Model | None = None,
) -> AmbiguityCheckResult:
    """The check's readings and decision for one turn. `history` is already trimmed, the
    same turns the agent gets."""
    measure: MeasureReading | None = None
    references: list[ReferenceResolution] | None = None
    try:
        config = settings.ambiguity_check
        vocabulary = vocabulary_source.get(selection.dataset_key)
        words = load_words(config.words)
        measure_call, reference_call = render_check_calls(
            load_check_prompts(config.prompts), vocabulary, selection.briefing
        )

        def ask(call: CheckCall) -> dict[str, Any]:
            agent = build_check_agent(
                settings,
                call.output_model.model_json_schema(),
                tool_name=call.tool_name,
                tool_description=call.tool_description,
            )
            # The system text is sent as a system message, not as `instructions`, which
            # pydantic-ai strips: the frozen call sent it verbatim.
            system = ModelRequest(parts=[SystemPromptPart(call.system)])
            return agent.run_sync(
                message,
                message_history=[system, *history_messages(history)],
                model=model_override,
            ).output

        measure = MeasureReading.model_validate(ask(measure_call))
        decision = decide(message, measure, None, vocabulary, config.rule)
        needs_references = decision == "answer" or (config.rule == "v4" and decision == "ask_subject")
        if needs_references and vocabulary.entity_fields:
            reading = ReferenceReading.model_validate(ask(reference_call))
            rules = MatchRules.from_config(settings.text_matching)
            names: list[pd.DataFrame] = []

            def rows() -> pd.DataFrame:
                if not names:
                    assert vocabulary.names_source is not None
                    names.append(selection.dataset.read(vocabulary.names_source))
                return names[0]

            references = [
                resolve_reference(
                    reference, message, rows=rows, vocabulary=vocabulary, words=words, rules=rules
                )
                for reference in reading.mencoes
            ]
            decision = decide(message, measure, references, vocabulary, config.rule)
    except Exception as exc:
        return AmbiguityCheckResult(
            decision="check_failed",
            measure_reading=measure,
            counted_measure_words=_counted(message, measure),
            references=references,
            failure=describe_failure(exc, secrets=[settings.api_key], classify=classify),
        )
    return AmbiguityCheckResult(
        decision=decision,
        measure_reading=measure,
        counted_measure_words=_counted(message, measure),
        references=references,
    )


def _counted(message: str, measure: MeasureReading | None) -> list[str]:
    return [] if measure is None else counted_measure_words(message, measure.termos_de_medida)
