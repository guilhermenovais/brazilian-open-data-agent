"""The ambiguity check's resources and rule (012 contracts/ambiguity-check.md,
contracts/check-resources.md).

Plain Python (pydantic, pandas, standard library), no `pydantic_ai` import (Eng. Principle
1): the two model calls are wired in `qa_agent.ambiguity_check`.

No word of any language and no column name lives here (Principle V). They come from three
files:
- the dataset's vocabulary, `<briefings_root>/<key>.ambiguity.json` (`CheckVocabulary`);
- the language's words and reply templates, `ambiguity_resources/words_<name>.json`;
- the calls' generic instructions, `ambiguity_resources/check_prompts_<name>.json`.

Two rule versions are kept (`AmbiguityCheckConfig.rule`):
- `v3` reproduces the frozen prototype (`specs/012-measure-ambiguity-check/evidence/
  frozen_rule_v3.py`) step by step;
- `v4` (the default) changes the subject and measure steps only, fitted to the final
  acceptance runs' errors and validated on held-out set 4 (`evidence/measure-heldout-4.json`).
Neither must be re-tuned without a new held-out set.
"""

import functools
import importlib.resources
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, create_model, field_validator, model_validator

import pandas as pd

from data_access.text_matching import MatchRules, normalize
from qa_agent.models import CheckDecision, MeasureReading, ReferenceResolution

_RESOURCE_NAME_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


def _resource_file(kind: str, name: str) -> Traversable:
    return importlib.resources.files("qa_agent") / "ambiguity_resources" / f"{kind}_{name}.json"


def _resource_exists(kind: str, name: str) -> bool:
    return bool(name) and set(name) <= _RESOURCE_NAME_CHARS and _resource_file(kind, name).is_file()


class AmbiguityCheckConfig(BaseModel):
    """Whether the check runs, and which resource versions it uses (data-model.md)."""

    model_config = ConfigDict(frozen=True)

    enabled: bool = True
    rule: Literal["v3", "v4"] = Field(
        default="v4", description="The decision rule's version (see `decide`)."
    )
    prompts: str = Field(
        default="v1", description="Must name `ambiguity_resources/check_prompts_<name>.json`."
    )
    words: str = Field(
        default="pt_v1", description="Must name `ambiguity_resources/words_<name>.json`."
    )

    @field_validator("prompts")
    @classmethod
    def _prompt_file_exists(cls, name: str) -> str:
        if not _resource_exists("check_prompts", name):
            raise ValueError(f"unknown check prompts {name!r}: no ambiguity_resources/check_prompts_{name}.json")
        return name

    @field_validator("words")
    @classmethod
    def _word_file_exists(cls, name: str) -> str:
        if not _resource_exists("words", name):
            raise ValueError(f"unknown check words {name!r}: no ambiguity_resources/words_{name}.json")
        return name


_SWITCH_VALUES = {"0": False, "false": False, "off": False, "1": True, "true": True, "on": True}


def ambiguity_check_from(flag_off: bool, env: str | None) -> AmbiguityCheckConfig:
    """The CLIs' switch: `--no-ambiguity-check` wins; else `QA_AGENT_AMBIGUITY_CHECK`
    (0/false/off or 1/true/on, any case); else on. Raises `ValueError` on another value."""
    if flag_off:
        return AmbiguityCheckConfig(enabled=False)
    if not env:
        return AmbiguityCheckConfig()
    enabled = _SWITCH_VALUES.get(env.strip().lower())
    if enabled is None:
        raise ValueError("QA_AGENT_AMBIGUITY_CHECK must be one of 0, 1, false, true, off, on")
    return AmbiguityCheckConfig(enabled=enabled)


def describe_check(config: AmbiguityCheckConfig | None) -> str:
    """`on (rule v4, prompts v1, words pt_v1)`, `off`, or `not recorded`, for run summaries."""
    if config is None:
        return "not recorded"
    if not config.enabled:
        return "off"
    return f"on (rule {config.rule}, prompts {config.prompts}, words {config.words})"


class EntityField(BaseModel):
    """One checked field: its column, its plain-language label and the nouns that name it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    field: str = Field(min_length=1)
    label: str = Field(min_length=1)
    nouns: list[str] = Field(min_length=1)


class CheckVocabulary(BaseModel):
    """A dataset's check vocabulary, read from its sidecar file (Principle V)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    measure_section_heading: str = Field(min_length=1)
    ambiguous_wordings: list[str] = []
    measure_names: list[str] = []
    measure_wordings: list[str] = []
    """Wordings that name one measure (the briefing's table). Rule v4: a message containing
    one is not asked which measure it means."""
    names_source: str | None = None
    period_field: str | None = None
    entity_fields: list[EntityField] = []
    prompt_slots: dict[str, str] = {}

    @model_validator(mode="after")
    def _consistent(self) -> "CheckVocabulary":
        if self.ambiguous_wordings and len(self.measure_names) < 2:
            raise ValueError("measure_names needs at least 2 items when ambiguous_wordings is set")
        if self.entity_fields and (not self.names_source or not self.period_field):
            raise ValueError("names_source and period_field are required when entity_fields is set")
        return self

    @functools.cached_property
    def ambiguous_normalized(self) -> frozenset[str]:
        return frozenset(normalize(w) for w in self.ambiguous_wordings)

    @functools.cached_property
    def measure_wordings_normalized(self) -> frozenset[str]:
        return frozenset(w for w in (normalize(x) for x in self.measure_wordings) if w)

    @functools.cached_property
    def nouns_normalized(self) -> frozenset[str]:
        return frozenset(normalize(n) for f in self.entity_fields for n in f.nouns)


class ListJoiner(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    separator: str
    last: str

    def join(self, items: list[str]) -> str:
        """`"a, b, c ou d"`: `separator` between items, `last` before the final one."""
        if len(items) <= 1:
            return "".join(items)
        return self.separator.join(items[:-1]) + self.last + items[-1]


class CheckReplies(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ask_subject: str
    ask_measure: str
    ask_entity: str


class CheckWords(BaseModel):
    """A language's words for the entity rule and its reply templates (`words_<name>.json`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    indefinite: list[str]
    demonstrative: list[str]
    list_joiner: ListJoiner
    replies: CheckReplies


class CheckCallPrompt(BaseModel):
    """One call's generic instructions, with `{slot}`s for the dataset's fragments."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tool_name: str
    tool_description: str
    system: str
    fields: dict[str, str]


class CheckPrompts(BaseModel):
    """The two calls' instructions (`check_prompts_<name>.json`)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    measure: CheckCallPrompt
    reference: CheckCallPrompt


@functools.cache
def load_words(name: str) -> CheckWords:
    return CheckWords.model_validate(json.loads(_resource_file("words", name).read_text(encoding="utf-8")))


@functools.cache
def load_check_prompts(name: str) -> CheckPrompts:
    return CheckPrompts.model_validate(
        json.loads(_resource_file("check_prompts", name).read_text(encoding="utf-8"))
    )


class CheckVocabularyNotFoundError(Exception):
    def __init__(self, key: str) -> None:
        super().__init__(f"no ambiguity check vocabulary for dataset {key!r}")
        self.key = key


class CheckVocabularySource(Protocol):
    def get(self, key: str) -> CheckVocabulary: ...


class FileCheckVocabularySource:
    """Reads `<briefings_root>/<key>.ambiguity.json`, next to the dataset's briefing."""

    def __init__(self, briefings_root: str | Path) -> None:
        self._root = Path(briefings_root)

    def get(self, key: str) -> CheckVocabulary:
        path = self._root / f"{key}.ambiguity.json"
        if not path.exists():
            raise CheckVocabularyNotFoundError(key)
        return CheckVocabulary.model_validate(json.loads(path.read_text(encoding="utf-8")))


def counted_measure_words(message: str, words: list[str]) -> list[str]:
    """The normalized measure words that literally appear in `message` (FR-004).

    A word copied from an earlier turn is not counted. An item empty after normalization
    is dropped: `""` is a substring of everything."""
    normalized_message = normalize(message)
    counted: list[str] = []
    for word in words:
        normalized = normalize(word)
        if normalized and normalized in normalized_message:
            counted.append(normalized)
    return counted


_YEAR = re.compile(r"\b(?:19|20)\d\d\b")


def message_years(message: str) -> list[str]:
    """Every 4-digit 1900–2099 token in the message: the period the names are counted in."""
    return _YEAR.findall(message)


def resolve_reference(
    reference: str,
    message: str,
    *,
    rows: Callable[[], pd.DataFrame],
    vocabulary: CheckVocabulary,
    words: CheckWords,
    rules: MatchRules,
) -> ReferenceResolution:
    """How one extracted reference resolves against the dataset's names (FR-016; the
    frozen v2 `resolve`, step by step). `rows` is called only when names are needed."""
    normalized = normalize(reference)
    if not normalized or normalized not in normalize(message):
        return ReferenceResolution(reference=reference, kind="not_literal")

    nouns = vocabulary.nouns_normalized
    indefinite = frozenset(normalize(w) for w in words.indefinite)
    function_words = nouns | frozenset(normalize(w) for w in words.demonstrative) | indefinite
    reference_words = rules.words(reference)
    content = [w for w in reference_words if w not in rules.stopwords and w not in function_words]
    if not content:
        if reference_words and reference_words[0] in indefinite:
            fields = [
                f.field for f in vocabulary.entity_fields
                if any(normalize(n) in reference_words for n in f.nouns)
            ]
            return ReferenceResolution(reference=reference, kind="indefinite", fields=fields)
        return ReferenceResolution(reference=reference, kind="bare")

    query = " ".join(token for token in reference.split() if normalize(token) not in function_words)
    years = set(message_years(message))
    table = rows()
    if years:
        assert vocabulary.period_field is not None
        table = table[table[vocabulary.period_field].astype(str).isin(sorted(years))]
    stored_names = {f.field: _present(table[f.field].tolist()) for f in vocabulary.entity_fields}
    for values in stored_names.values():
        if any(rules.equals(stored, reference) for stored in values):
            return ReferenceResolution(reference=reference, kind="exact")
    names: set[str] = set()
    fields: list[str] = []
    for field, values in stored_names.items():
        matched = {stored for stored in values if rules.contains(stored, query)}
        if matched:
            fields.append(field)
            names |= matched
    return ReferenceResolution(reference=reference, kind="matches", match_count=len(names), fields=fields)


def _present(values: list[Any]) -> set[str]:
    """The distinct non-missing stored values (`None`, NaN and blank are skipped)."""
    return {str(v) for v in values if not (v is None or bool(pd.isna(v))) and str(v).strip()}


def named_measure_wordings(message: str, vocabulary: CheckVocabulary) -> list[str]:
    """The vocabulary's measure-naming wordings that start a word of `message` (rule v4).

    Matching at a word start, with any ending, lets "gasto" find "gastos" and "empenhado"
    find "empenhados", but keeps "pago" out of "apagou"."""
    normalized_message = normalize(message)
    return sorted(
        w for w in vocabulary.measure_wordings_normalized
        if re.search(rf"(?<!\w){re.escape(w)}", normalized_message)
    )


def decide(
    message: str,
    measure: MeasureReading,
    references: list[ReferenceResolution] | None,
    vocabulary: CheckVocabulary,
    rule: Literal["v3", "v4"] = "v4",
) -> CheckDecision:
    """FR-003's rules, in order: ask subject, ask measure, ask entity, answer.

    `references=None` means the reference call did not run, so rule 3 can't fire.

    Rule v4 differs from v3 in two steps:
    - subject: when the context is insufficient but the message has an indefinite
      reference ("uma ação"), the entity question is asked instead, being more specific;
    - measure: no measure question when the model reads that no value is asked
      (`nao_se_aplica`), or when the message itself contains a wording that names one
      measure (`measure_wordings`), as the briefing's table says."""
    if not measure.contexto_suficiente:
        if rule == "v4" and any(r.kind == "indefinite" for r in references or []):
            return "ask_entity"
        return "ask_subject"
    counted = counted_measure_words(message, measure.termos_de_medida)
    if counted and all(word in vocabulary.ambiguous_normalized for word in counted):
        if rule == "v3" or (
            measure.medida != "nao_se_aplica" and not named_measure_wordings(message, vocabulary)
        ):
            return "ask_measure"
    if _entity_triggers(references or []):
        return "ask_entity"
    return "answer"


def _entity_triggers(references: list[ReferenceResolution]) -> list[ReferenceResolution]:
    """The references that fire rule 3: every indefinite one (3a), and every one matching
    several names when none is identified (3b, the fragment guard)."""
    triggers = [r for r in references if r.kind == "indefinite"]
    if not any(r.identified for r in references):
        triggers += [r for r in references if r.several]
    return triggers


def build_reply(
    decision: CheckDecision,
    references: list[ReferenceResolution] | None,
    vocabulary: CheckVocabulary,
    words: CheckWords,
) -> str:
    """The templated clarifying reply for an `ask_*` decision (research R7). It never
    carries a value from the dataset or the message."""
    replies = words.replies
    if decision == "ask_subject":
        return replies.ask_subject
    if decision == "ask_measure":
        return replies.ask_measure.replace("{measures}", words.list_joiner.join(vocabulary.measure_names))
    if decision == "ask_entity":
        involved = {field for r in _entity_triggers(references or []) for field in r.fields}
        labels = [f.label for f in vocabulary.entity_fields if f.field in involved]
        if not labels:
            labels = [f.label for f in vocabulary.entity_fields]
        return replies.ask_entity.replace("{labels}", words.list_joiner.join(labels))
    raise ValueError(f"no reply for decision {decision!r}")


class CheckRenderError(ValueError):
    """The check's instructions could not be rendered for this dataset."""


_SLOT = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_MEASURE_SECTION_SLOT = "measure_section"


@dataclass(frozen=True)
class CheckCall:
    """One rendered narrow call: its instructions and its single output tool."""

    system: str
    tool_name: str
    tool_description: str
    output_model: type[BaseModel]


def cut_measure_section(briefing_text: str, heading: str) -> str:
    """The briefing text after `## <heading>` up to the next `## ` heading (the frozen
    prototype's cut: first match, DOTALL)."""
    match = re.search(rf"## {re.escape(heading)}\n(.*?)(?=\n## )", briefing_text, re.DOTALL)
    if match is None:
        raise CheckRenderError(f"briefing has no section {heading!r} followed by another section")
    return match.group(1)


def render_check_calls(
    prompts: CheckPrompts, vocabulary: CheckVocabulary, briefing: str
) -> tuple[CheckCall, CheckCall]:
    """The measure call and the reference call, with the dataset's fragments filled in.

    Each `{slot}` is replaced by its value in one pass, so a brace inside a value (or in
    the briefing) is kept as is. A slot with no value is an error."""
    values = {**vocabulary.prompt_slots, _MEASURE_SECTION_SLOT: cut_measure_section(
        briefing, vocabulary.measure_section_heading
    )}
    measure = _render_call(prompts.measure, values, "MeasureReading", {
        "termos_de_medida": list[str],
        "assunto_na_mensagem": bool,
        "contexto_suficiente": bool,
        "medida": Literal["indicada", "herdada", "ambigua", "nao_se_aplica"],
    })
    reference = _render_call(prompts.reference, values, "ReferenceReading", {"mencoes": list[str]})
    return measure, reference


def _render_call(
    prompt: CheckCallPrompt, values: dict[str, str], model_name: str, field_types: dict[str, Any]
) -> CheckCall:
    if set(prompt.fields) != set(field_types):
        raise CheckRenderError(f"{model_name} fields must be {sorted(field_types)}, got {sorted(prompt.fields)}")
    definitions: dict[str, Any] = {
        name: (field_types[name], Field(description=_fill(description, values)))
        for name, description in prompt.fields.items()
    }
    return CheckCall(
        system=_fill(prompt.system, values),
        tool_name=prompt.tool_name,
        tool_description=prompt.tool_description,
        output_model=create_model(model_name, **definitions),
    )


def _fill(template: str, values: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in values:
            raise CheckRenderError(f"no value for slot {{{name}}}")
        return values[name]

    return _SLOT.sub(replace, template)
