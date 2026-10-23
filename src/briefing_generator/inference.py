"""The model step: semantic output from structured-output calls (011 FR-020–FR-024, R9).

One dataset-level call gets the compact profile of every file; then one call per data file
gets only that file's slice of the profile, its first rows and the metadata hints that
mention its columns. A file whose slice is longer than `max_profile_chars_per_call` is
described in groups of whole fields, in column order, whose outputs are concatenated.

Each call is a pydantic-ai `Agent` with `output_type` set to a `briefings.semantic` model
and an output retry budget (`retries={"output": N}`): an output that fails validation is sent back with the error, and each
retry is counted (from the `RetryPromptPart`s of the run). The model never writes YAML and
never sees a field it could fill with a profiled value.
"""

import json
from collections.abc import Sequence
from typing import TypeVar

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior
from pydantic_ai.messages import ModelRequest, RetryPromptPart
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from briefing_generator.log import CallRecord
from briefing_generator.prompt_loader import render_dataset, render_file
from briefing_generator.settings import GeneratorSettings
from briefings.merge import planned_relationships
from briefings.profile import ColumnProfile, DatasetProfile, FileProfile, MetadataHint
from briefings.semantic import DatasetLevelSemantics, FileSemantics
from qa_agent.failures import iter_chain

Output = TypeVar("Output", bound=BaseModel)
_NO_HINTS = "(nenhum)"


class GenerationModelError(Exception):
    """Base class of the model-step failures. `calls` holds the calls that completed before
    the failure, so the generation log still records them."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.calls: list[CallRecord] = []


class ModelOutputInvalidError(GenerationModelError):
    """A call's output still failed validation after every retry."""


class ModelUnreachableError(GenerationModelError):
    """The model endpoint could not be reached or refused the request."""


class InferenceResult(BaseModel):
    dataset: DatasetLevelSemantics
    files: list[FileSemantics]
    calls: list[CallRecord]


def build_model(settings: GeneratorSettings) -> Model | str:
    """As `qa_agent.agent_factory.build_agent`: an OpenAI-compatible model when `base_url`
    is set (the local vLLM server), else the model name for pydantic-ai to resolve."""
    if settings.base_url is None:
        return settings.model_name
    return OpenAIChatModel(
        settings.model_name,
        provider=OpenAIProvider(base_url=settings.base_url, api_key=settings.api_key),
    )


def generate_semantics(
    profile: DatasetProfile, settings: GeneratorSettings, model: Model | str
) -> InferenceResult:
    """Runs every call. Raises `ModelOutputInvalidError` or `ModelUnreachableError`, with
    the calls completed so far in `.calls`."""
    calls: list[CallRecord] = []
    model_settings = _model_settings(settings)
    try:
        dataset = _call(
            model, DatasetLevelSemantics, settings, model_settings, "dataset",
            render_dataset(settings.prompt_version, _json(dataset_view(profile)), _hints(profile.metadata_hints)),
            calls,
        )
        files: list[FileSemantics] = []
        for file in profile.files:
            target = _same_as_target(profile, file.name)
            hints = _hints([h for h in profile.metadata_hints if _mentions(h, file)])
            groups = field_groups(file, target, settings.max_profile_chars_per_call)
            outputs: list[FileSemantics] = []
            for k, columns in enumerate(groups, start=1):
                scope = f"file:{file.name}" if len(groups) == 1 else f"file:{file.name}#group{k}"
                prompt = render_file(
                    settings.prompt_version,
                    _json(file_view(file, target, columns)),
                    hints,
                    _json(_samples(file, columns)),
                )
                outputs.append(_call(model, FileSemantics, settings, model_settings, scope, prompt, calls))
            files.append(_concatenate(file.name, outputs))
    except GenerationModelError as exc:
        exc.calls = list(calls)
        raise
    return InferenceResult(dataset=dataset, files=files, calls=calls)


def _call(model: Model | str, output_type: type[Output], settings: GeneratorSettings,
          model_settings: ModelSettings | None, scope: str, prompt: str, calls: list[CallRecord]) -> Output:
    agent = Agent(model=model, output_type=output_type, retries={"output": settings.max_output_retries})
    agent.instrument = settings.instrument
    try:
        result = agent.run_sync(prompt, model_settings=model_settings)
    except UnexpectedModelBehavior as exc:
        raise ModelOutputInvalidError(f"{scope}: {exc}") from exc
    except Exception as exc:
        if any(isinstance(link, (ModelAPIError, ConnectionError, TimeoutError)) for link in iter_chain(exc)):
            raise ModelUnreachableError(f"{scope}: {exc}") from exc
        raise
    usage = result.usage
    retries = sum(
        1 for message in result.all_messages() if isinstance(message, ModelRequest)
        for part in message.parts if isinstance(part, RetryPromptPart)
    )
    calls.append(CallRecord(scope=scope, requests=usage.requests, retries=retries,
                            input_tokens=usage.input_tokens or 0, output_tokens=usage.output_tokens or 0))
    return result.output


def _model_settings(settings: GeneratorSettings) -> ModelSettings | None:
    model_settings = ModelSettings()
    if settings.seed is not None:
        model_settings["seed"] = settings.seed
    if settings.temperature is not None:
        model_settings["temperature"] = settings.temperature
    return model_settings or None


# -- what each call sees -----------------------------------------------------------------


def dataset_view(profile: DatasetProfile) -> dict:
    """The compact profile of the dataset-level call. Metadata hints are not in it: they go
    in their own, labelled prompt block (US3-7)."""
    same_as = {s.file: s.target for s in profile.same_as_candidates}
    return {
        "dataset": profile.dataset_key,
        "files": [
            {
                "name": f.name,
                "source": f.source,
                "row_count": f.row_count,
                **({"same_as": same_as[f.name]} if f.name in same_as else {}),
                "columns": [_column_view(c) for c in f.columns] if f.name not in same_as else [c.name for c in f.columns],
            }
            for f in profile.files
        ],
        "relationships": [
            {"name": name, "from": f"{fk.from_file}.{fk.from_column}", "to": f"{fk.to_file}.{fk.to_column}"}
            for name, fk in planned_relationships(profile)
        ],
        "temporal_columns": sorted({f"{file}.{c.name}" for file, c in profile.temporal_columns()}),
        "anomalies": [{"id": a.id, "fact": a.fact} for a in profile.anomalies],
    }


def file_view(file: FileProfile, same_as: str | None, columns: Sequence[ColumnProfile]) -> dict:
    view: dict = {"name": file.name, "source": file.source, "row_count": file.row_count}
    if same_as is not None:
        view["same_as"] = same_as
    view["columns"] = [_column_view(c) for c in columns]
    return view


def field_groups(file: FileProfile, same_as: str | None, budget: int) -> list[list[ColumnProfile]]:
    """The file's columns in groups whose profile slice fits `budget` characters, in column
    order, never splitting a field. A single field larger than the budget is its own group."""
    if len(_json(file_view(file, same_as, file.columns))) <= budget:
        return [list(file.columns)]
    groups: list[list[ColumnProfile]] = [[]]
    for column in file.columns:
        candidate = groups[-1] + [column]
        if groups[-1] and len(_json(file_view(file, same_as, candidate))) > budget:
            groups.append([column])
        else:
            groups[-1] = candidate
    return groups


def _column_view(column: ColumnProfile) -> dict:
    view: dict = {"name": column.name, "datatype": column.datatype, "distinct_count": column.distinct_count}
    if column.null_count:
        view["null_count"] = column.null_count
    if column.values is not None:
        view["values"] = column.values
    elif column.top_values is not None:
        view["top_values"] = column.top_values
    if column.min is not None:
        view["min"], view["max"] = column.min, column.max
    if column.temporal:
        view["temporal"] = True
    return view


def _samples(file: FileProfile, columns: Sequence[ColumnProfile]) -> list[dict[str, str]]:
    names = [c.name for c in columns]
    return [{name: row.get(name, "") for name in names} for row in file.samples]


def _same_as_target(profile: DatasetProfile, name: str) -> str | None:
    return next((s.target for s in profile.same_as_candidates if s.file == name), None)


def _mentions(hint: MetadataHint, file: FileProfile) -> bool:
    return any(column.name in hint.text for column in file.columns)


def _hints(hints: Sequence[MetadataHint]) -> str:
    if not hints:
        return _NO_HINTS
    return "\n\n".join(f"### {h.source}\n\n```\n{h.text}\n```" for h in hints)


def _concatenate(name: str, outputs: list[FileSemantics]) -> FileSemantics:
    """One `FileSemantics` from a file's field-group outputs."""
    return FileSemantics(
        dataset=name,
        description=next((o.description for o in outputs if o.description), None),
        ai_context=next((o.ai_context for o in outputs if o.ai_context), None),
        fields=[f for o in outputs for f in o.fields],
    )


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
