"""Pydantic I/O models crossing the qa_agent capability boundary (data-model.md)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# The agent's own classification of its answer (008 data-model.md):
#   full                — answered in full from queried data;
#   partial             — part answered, the rest declared as not covered;
#   none                — nothing answered: not covered, no match, or a processing failure;
#   needs_clarification — several readings with different amounts; the answer is a
#                         clarifying question with no dataset values.
Outcome = Literal["full", "partial", "none", "needs_clarification"]

# The ambiguity check's decision for one turn (012 FR-010), in the order the rule tries
# them; `check_failed` is outside that order: the check raised and the agent answers.
CheckDecision = Literal["ask_subject", "ask_measure", "ask_entity", "answer", "check_failed"]
ASK_DECISIONS: frozenset[str] = frozenset({"ask_subject", "ask_measure", "ask_entity"})


class AgentAnswer(BaseModel):
    """The `Agent`'s structured `output_type` — the model's own final turn."""

    answer: str = Field(min_length=1)
    outcome: Outcome = Field(
        description=(
            "Classificação do próprio resultado. "
            "full: a pergunta foi totalmente respondida com dados consultados; "
            "partial: parte da pergunta foi respondida e o que falta foi declarado; "
            "none: não foi possível responder (dados não cobrem a pergunta ou nada corresponde); "
            "needs_clarification: a pergunta tem mais de uma leitura com valores diferentes; "
            "a resposta é uma pergunta de esclarecimento sem valores."
        )
    )


class RetrievalStep(BaseModel):
    """One tool call/return pair pulled from a run's `all_messages()` (data-model.md)."""

    tool_name: str
    arguments: dict
    result_summary: str


class FailureDetail(BaseModel):
    """Describes one failure: why a question errored (006 data-model.md).

    Built only by `qa_agent.failures.describe_failure` / the dataset-selection branch of
    `answer_question`; persisted in run files and the run log.
    """

    type: str = Field(min_length=1)
    """Class name of the **root** exception in the cause chain."""
    message: str
    """`str(root)`, credential-free and length-capped. May be `""`, and is never replaced
    with a placeholder."""
    transient: bool
    """`True` only if a transient rule matches some link of the chain. Always `False` for
    dataset-selection failures and for anything unrecognized."""
    retry_after_seconds: float | None = None
    """Provider-suggested wait. Stored exactly as the provider gave it. The cap is applied
    only when waiting."""


class MeasureReading(BaseModel):
    """The measure call's validated output (012 data-model.md). The field descriptions the
    model sees come from the check prompt file; these are the fixed names and types."""

    termos_de_medida: list[str]
    """The measure words found in the message. Read by the rule."""
    assunto_na_mensagem: bool
    """Recorded only."""
    contexto_suficiente: bool
    """Rule 1: `False` asks what the message refers to."""
    medida: Literal["indicada", "herdada", "ambigua", "nao_se_aplica"]
    """The model's own label. Recorded only."""


class ReferenceReading(BaseModel):
    """The reference call's validated output: the references, copied as written."""

    mencoes: list[str]


class ReferenceResolution(BaseModel):
    """How one reference was resolved against the dataset's names (012 FR-016).

    `kind`:
    - `not_literal`: not in the current message, so it is ignored;
    - `bare`: no content word and no leading indefinite ("qual ação");
    - `indefinite`: no content word, and the first word is an indefinite article;
    - `exact`: equals a name in the counted rows;
    - `matches`: `match_count` distinct names contain it.
    """

    reference: str
    kind: Literal["not_literal", "bare", "indefinite", "exact", "matches"]
    match_count: int | None = None
    """Set only for `matches`."""
    fields: list[str] = []
    """Checked fields with ≥ 1 match (`matches`), or whose nouns appear (`indefinite`)."""

    @property
    def identified(self) -> bool:
        return self.kind == "exact" or (self.kind == "matches" and self.match_count == 1)

    @property
    def several(self) -> bool:
        return self.kind == "matches" and (self.match_count or 0) > 1


class AmbiguityCheckResult(BaseModel):
    """One checked turn's readings and decision (012 FR-010)."""

    decision: CheckDecision
    measure_reading: MeasureReading | None = None
    """`None` only if the measure call failed."""
    counted_measure_words: list[str] = []
    """Normalized; the measure words literally in the message (FR-004)."""
    references: list[ReferenceResolution] | None = None
    """`None` when the reference call did not run."""
    failure: FailureDetail | None = None
    """Set only with `check_failed`."""


class QuestionAnsweringResult(BaseModel):
    """`answer_question`'s public return type."""

    answer: str
    dataset_key: str
    outcome: Outcome
    steps: list[RetrievalStep] = []
    errored: bool = False
    failure: FailureDetail | None = None
    briefing_fingerprint: str | None = Field(
        default=None,
        description=(
            "SHA-256 hex of the dataset briefing used; None when dataset selection failed"
        ),
    )
    ambiguity: AmbiguityCheckResult | None = None
    """The ambiguity check's result; `None` when the check is off or selection failed."""


class ConversationLogContext(BaseModel):
    """Where a conversational turn sits in its chat, and how its history was trimmed
    (008 data-model.md). Only `answer_turn` builds one."""

    conversation_id: str
    turn_index: int = Field(ge=1)
    history_turns_used: int = Field(ge=0)
    """Turns passed to the model after `fit_history`."""
    history_turns_dropped: int = Field(ge=0)
    """`len(context.history) - history_turns_used`."""
    history_char_limit: int = Field(ge=0)
    """The limit in force for this turn."""
    prompt_version: str
    """The system prompt version used, e.g. `"v3"`."""


class AgentRunLogEntry(BaseModel):
    """FR-013's usage/research record — one per `answer_question` or `answer_turn` call.

    `question` is the current message exactly as typed; for a conversation turn it is
    never a rewritten, context-filled question.
    """

    question: str
    dataset_key: str
    outcome: Outcome
    timestamp: datetime
    failure: FailureDetail | None = None
    conversation: ConversationLogContext | None = None
    """Set by `answer_turn`; `None` for `answer_question` and for log lines written
    before 008."""
    ambiguity: AmbiguityCheckResult | None = None
    """`None` when the check is off, when dataset selection failed, and before 012."""
    prompt_version: str | None = None
    """The system prompt version used, on both paths from 012 on; `None` on older lines."""
