"""Write policy, diffs, failed drafts and the generation log (011 FR-026–FR-029,
contracts/generator-cli.md exit-code table)."""

from pathlib import Path

import pytest
import yaml

import briefing_generator.cli as cli_module
from briefing_generator import GENERATOR_VERSION
from briefing_generator.cli import main
from briefings.loader import load_briefing
from briefings.profile import profile_dataset
from briefings.validator import ValidationReport, Violation

DATASETS = Path(__file__).parent.parent.parent / "fixtures" / "briefings" / "datasets"
LOG_FIELDS = {
    "dataset_key", "profile_fingerprint", "model_name", "base_url", "prompt_version", "generator_version",
    "seed", "temperature", "model_calls", "calls", "input_tokens", "output_tokens", "retries",
    "duration_seconds", "dropped", "validation_result", "violations", "written_path", "output_fingerprint",
    "error", "started_at",
}


def _out(env: Path) -> Path:
    return env / "out"


def test_valid_briefing_with_absent_target_is_written_with_provenance(scripted, env: Path, read_log) -> None:
    code = main(["generate", "mini", "--seed", "3"], model=scripted().model())

    assert code == 0
    path = _out(env) / "mini.yaml"
    briefing = load_briefing(path)
    provenance = briefing.provenance
    assert provenance.generated_by == "scripted"
    assert provenance.generator_version == GENERATOR_VERSION
    assert provenance.prompt_version == "generate_v1"
    assert provenance.generator_seed == 3
    assert provenance.profile_fingerprint == profile_dataset(DATASETS / "mini").fingerprint
    assert provenance.profiled_at is not None and provenance.profiled_at.tzinfo is not None  # type: ignore[union-attr]
    assert provenance.reviewed_by is None
    keys = list(yaml.safe_load(path.read_text(encoding="utf-8")))
    assert keys[:4] == ["version", "name", "title", "description"] and keys[-1] == "provenance"
    [entry] = read_log()
    assert entry["validation_result"] == "ok"
    assert entry["written_path"].endswith("out/mini.yaml")
    assert len(entry["output_fingerprint"]) == 64


def test_unreviewed_target_is_replaced_and_a_diff_printed(scripted, env: Path, mini_dataset, capsys) -> None:
    assert main(["generate", "mini"], model=scripted().model()) == 0
    capsys.readouterr()
    changed = {**mini_dataset, "title": "Outro título"}

    assert main(["generate", "mini"], model=scripted(dataset=changed).model()) == 0

    out = capsys.readouterr().out
    assert "-title: Fatos mini" in out and "+title: Outro título" in out
    assert load_briefing(_out(env) / "mini.yaml").title == "Outro título"


def _mark_reviewed(path: Path) -> str:
    text = path.read_text(encoding="utf-8").replace("  reviewed_by: null\n", "")
    text = text.rstrip("\n") + "\n  reviewed_by: someone\n"
    path.write_text(text, encoding="utf-8")
    return text


def test_reviewed_target_is_protected_without_force(scripted, env: Path, read_log) -> None:
    assert main(["generate", "mini"], model=scripted().model()) == 0
    reviewed = _mark_reviewed(_out(env) / "mini.yaml")
    generator = scripted()

    code = main(["generate", "mini"], model=generator.model())

    assert code == 3
    assert generator.requests == 0  # no model call
    assert (_out(env) / "mini.yaml").read_text(encoding="utf-8") == reviewed
    assert read_log()[-1]["validation_result"] == "skipped_reviewed"


def test_force_replaces_a_reviewed_target_with_a_diff(scripted, env: Path, capsys) -> None:
    assert main(["generate", "mini"], model=scripted().model()) == 0
    _mark_reviewed(_out(env) / "mini.yaml")
    capsys.readouterr()

    assert main(["generate", "mini", "--force"], model=scripted().model()) == 0

    assert "-  reviewed_by: someone" in capsys.readouterr().out
    assert load_briefing(_out(env) / "mini.yaml").provenance.reviewed_by is None


def test_violations_after_merge_write_a_failed_draft_and_leave_the_target(
    scripted, env: Path, read_log, monkeypatch, capsys
) -> None:
    assert main(["generate", "mini"], model=scripted().model()) == 0
    target_text = (_out(env) / "mini.yaml").read_text(encoding="utf-8")
    violation = Violation(kind="row_count_mismatch", location="datasets[0](unidades).row_count",
                          message="forced", expected=2, actual=3)
    real_merge = cli_module.merge

    def merge_with_violation(*args, **kwargs):
        result = real_merge(*args, **kwargs)
        return result.model_copy(update={"report": ValidationReport(dataset_key="mini", violations=[violation])})

    monkeypatch.setattr(cli_module, "merge", merge_with_violation)
    capsys.readouterr()

    code = main(["generate", "mini"], model=scripted().model())

    assert code == 1
    assert (_out(env) / "mini.failed.yaml").exists()
    assert (_out(env) / "mini.yaml").read_text(encoding="utf-8") == target_text
    assert "row_count_mismatch at datasets[0](unidades).row_count" in capsys.readouterr().out
    entry = read_log()[-1]
    assert entry["validation_result"] == "violations"
    assert entry["violations"][0]["kind"] == "row_count_mismatch"
    assert entry["written_path"].endswith("mini.failed.yaml")


def test_unknown_dataset_key_exits_2_and_logs_error(scripted, env: Path, read_log) -> None:
    generator = scripted()
    assert main(["generate", "inexistente"], model=generator.model()) == 2
    assert generator.requests == 0
    [entry] = read_log()
    assert entry["validation_result"] == "error"
    assert entry["profile_fingerprint"] is None
    assert entry["error"]["type"] == "ProfileError"


@pytest.mark.parametrize("outcome", ["ok", "error", "model_unreachable"])
def test_every_outcome_appends_one_complete_entry_without_the_api_key(
    scripted, env: Path, read_log, outcome: str
) -> None:
    secret = "sk-test-abcdefghijklmnop0123"
    key = "inexistente" if outcome == "error" else "mini"
    generator = scripted(raises=ConnectionError("down")) if outcome == "model_unreachable" else scripted()

    main(["generate", key, "--api-key", secret], model=generator.model())

    [entry] = read_log()
    assert set(entry) == LOG_FIELDS
    assert entry["validation_result"] == outcome
    assert secret not in (env / "generations.jsonl").read_text()
    for written in _out(env).glob("*") if _out(env).exists() else []:
        assert secret not in written.read_text(encoding="utf-8")


def test_dropped_items_and_summary_are_printed(scripted, env: Path, mini_dataset, capsys) -> None:
    dataset = {**mini_dataset, "entities": ["Agência Alfa", "Agência Gama"]}

    assert main(["generate", "mini"], model=scripted(dataset=dataset).model()) == 0

    lines = capsys.readouterr().out.splitlines()
    assert "dropped entity_not_stored at dataset.entities[1](Agência Gama): 'Agência Gama' is not a stored value of any column" in lines
    summary = lines[-1]
    assert summary.startswith("ok: calls=4 retries=0 tokens=")
    assert "profile=" in summary and "output=" in summary


def test_same_scripted_output_twice_is_byte_identical_except_profiled_at(scripted, env: Path) -> None:
    assert main(["generate", "mini", "--output-root", str(env / "a")], model=scripted().model()) == 0
    assert main(["generate", "mini", "--output-root", str(env / "b")], model=scripted().model()) == 0

    def without_profiled_at(path: Path) -> list[str]:
        return [line for line in path.read_text(encoding="utf-8").splitlines() if "profiled_at" not in line]

    assert without_profiled_at(env / "a" / "mini.yaml") == without_profiled_at(env / "b" / "mini.yaml")


def test_profile_command_prints_the_fingerprint_last(capsys) -> None:
    assert main(["profile", "mini", "--datasets-root", str(DATASETS)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == profile_dataset(DATASETS / "mini").fingerprint
