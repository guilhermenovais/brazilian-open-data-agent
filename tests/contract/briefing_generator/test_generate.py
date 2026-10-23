"""The model step, driven by a scripted FunctionModel (011 FR-023, FR-024, US3-3/7/8)."""

import json
from pathlib import Path

import pytest
from pydantic_ai.messages import RetryPromptPart

from briefing_generator.cli import main
from briefing_generator.inference import (
    ModelOutputInvalidError,
    generate_semantics,
)
from briefing_generator.settings import GeneratorSettings
from briefings.profile import profile_dataset

DATASETS = Path(__file__).parent.parent.parent / "fixtures" / "briefings" / "datasets"


def _settings(**changes) -> GeneratorSettings:
    return GeneratorSettings(model_name="scripted", instrument=False, **changes)


def test_call_split_one_dataset_call_plus_one_per_file(scripted) -> None:
    generator = scripted()
    profile = profile_dataset(DATASETS / "mini")

    result = generate_semantics(profile, _settings(), generator.model())

    assert [c.scope for c in result.calls] == ["dataset", "file:unidades", "file:geral", "file:fatos"]
    file_prompts = generator.prompts[1:]
    for prompt, file in zip(file_prompts, profile.files):
        slice_json = json.loads(prompt.split("## Perfil do arquivo\n\n", 1)[1].split("\n\n## Primeiras", 1)[0])
        assert slice_json["name"] == file.name
        assert [c["name"] for c in slice_json["columns"]] == [c.name for c in file.columns]
        others = {c.name for f in profile.files if f.name != file.name for c in f.columns} - {c.name for c in file.columns}
        assert not any(f'"{name}"' in prompt for name in others)
    assert "Ministério Beta" in file_prompts[1]  # geral's first rows are in its prompt


def test_wide_file_is_split_into_field_groups_with_small_budget(scripted) -> None:
    generator = scripted(files={"geral": {"dataset": "geral", "fields": [{"name": "ano", "description": "Ano."}]}})
    profile = profile_dataset(DATASETS / "mini")

    result = generate_semantics(profile, _settings(max_profile_chars_per_call=300), generator.model())

    geral_scopes = [c.scope for c in result.calls if c.scope.startswith("file:geral")]
    assert len(geral_scopes) > 1
    assert geral_scopes == [f"file:geral#group{k}" for k in range(1, len(geral_scopes) + 1)]
    grouped = [p for p in generator.prompts if '## Perfil do arquivo\n\n{"name":"geral"' in p]
    columns = [
        c["name"] for p in grouped
        for c in json.loads(p.split("## Perfil do arquivo\n\n", 1)[1].split("\n\n## Primeiras", 1)[0])["columns"]
    ]
    assert columns == [c.name for c in profile.file("geral").columns]  # type: ignore[union-attr]
    geral = next(f for f in result.files if f.dataset == "geral")
    assert [f.name for f in geral.fields] == ["ano"] * len(geral_scopes)


def test_hints_are_labelled_as_source_text(scripted) -> None:
    generator = scripted()
    generate_semantics(profile_dataset(DATASETS / "mini"), _settings(), generator.model())

    dataset_prompt = generator.prompts[0]
    hint_block = dataset_prompt.split("## Textos de origem (podem estar errados)", 1)[1]
    profile_block = dataset_prompt.split("## Perfil", 1)[1].split("## Textos de origem", 1)[0]
    assert "Identificador do fato" in hint_block
    assert "Identificador do fato" not in profile_block
    assert "metadados" not in profile_block


def test_invalid_output_is_retried_with_error_fed_back(scripted) -> None:
    generator = scripted(invalid_times=1)

    result = generate_semantics(profile_dataset(DATASETS / "mini"), _settings(), generator.model())

    first = result.calls[0]
    assert (first.scope, first.requests, first.retries) == ("dataset", 2, 1)
    assert sum(c.retries for c in result.calls) == 1
    second_request = generator.infos[1]
    assert second_request is not None


def test_retry_prompt_part_reaches_the_model(scripted) -> None:
    seen: list[bool] = []
    generator = scripted(invalid_times=1)
    original = generator.__call__

    def spy(messages, info):
        seen.append(any(isinstance(p, RetryPromptPart) for m in messages for p in getattr(m, "parts", [])))
        return original(messages, info)

    from pydantic_ai.models.function import FunctionModel

    generate_semantics(profile_dataset(DATASETS / "mini"), _settings(), FunctionModel(spy))
    assert seen[:2] == [False, True]


def test_retries_exhausted_is_model_output_invalid(scripted, env: Path, read_log) -> None:
    generator = scripted(invalid_times=100)

    code = main(["generate", "mini", "--max-output-retries", "2"], model=generator.model())

    assert code == 1
    assert not (env / "out").exists() or not any((env / "out").iterdir())
    [entry] = read_log()
    assert entry["validation_result"] == "model_output_invalid"
    # The root of the chain: the last output's validation error.
    assert entry["error"]["type"] == "ValidationError"


def test_retries_exhausted_raises_typed_error(scripted) -> None:
    with pytest.raises(ModelOutputInvalidError):
        generate_semantics(profile_dataset(DATASETS / "mini"), _settings(max_output_retries=1),
                           scripted(invalid_times=100).model())


def test_usage_is_summed_from_result_usage(scripted, env: Path, read_log) -> None:
    assert main(["generate", "mini"], model=scripted(invalid_times=1).model()) == 0

    [entry] = read_log()
    calls = entry["calls"]
    assert len(calls) == 4
    assert entry["model_calls"] == sum(c["requests"] for c in calls) == 5
    assert entry["retries"] == 1
    assert entry["input_tokens"] == sum(c["input_tokens"] for c in calls) > 0
    assert entry["output_tokens"] == sum(c["output_tokens"] for c in calls) > 0


def test_seed_and_temperature_are_passed_as_model_settings(scripted) -> None:
    generator = scripted()
    generate_semantics(profile_dataset(DATASETS / "mini"), _settings(seed=7, temperature=0.3), generator.model())
    assert all(info.model_settings and info.model_settings.get("seed") == 7 for info in generator.infos)
    assert all(info.model_settings and info.model_settings.get("temperature") == 0.3 for info in generator.infos)


def test_no_seed_sends_no_model_settings(scripted) -> None:
    generator = scripted()
    generate_semantics(profile_dataset(DATASETS / "mini"), _settings(), generator.model())
    assert all(not info.model_settings or "seed" not in info.model_settings for info in generator.infos)


def test_endpoint_unreachable_is_model_unreachable(scripted, env: Path, read_log, capsys) -> None:
    secret = "sk-live-0123456789abcdefghij"
    generator = scripted(raises=ConnectionError(f"connection refused (api_key={secret})"))

    code = main(["generate", "mini", "--api-key", secret], model=generator.model())

    assert code == 1
    assert not (env / "out" / "mini.yaml").exists()
    [entry] = read_log()
    assert entry["validation_result"] == "model_unreachable"
    log_text = (env / "generations.jsonl").read_text()
    assert secret not in log_text
    assert secret not in capsys.readouterr().err
