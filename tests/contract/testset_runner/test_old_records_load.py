"""SC-008 (012 contracts/paths-and-records.md, "Records"): records written before 012 still
load, with the new fields at their "not recorded" values.

- every `data/testset_runs/*.json` loads as `TestRun`, every `data/conversation_runs/*.json`
  as `ConversationRun`, and the pre-006 and 008 fixtures as `TestRun`: `ambiguity_check`
  is `None`, `text_matching.join_hyphens` is `False` wherever `text_matching` is set, every
  `results[].ambiguity` / `turns[].ambiguity` is `None`, and the stored
  `target.prompt_version` / `prompt_version` keeps its value (e.g. `"v2"`);
- every old line of `data/logs/qa_agent_runs.jsonl` loads as `AgentRunLogEntry` with
  `ambiguity` and `prompt_version` `None`.

`data/testset_runs/`, `data/conversation_runs/` and `data/logs/` are gitignored, so on a
CI checkout those sources are skipped.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from qa_agent.ambiguity import AmbiguityCheckConfig
from qa_agent.models import AgentRunLogEntry
from testset_runner.store import JsonFileConversationRunStore, JsonFileRunStore

REPO_ROOT = Path(__file__).parent.parent.parent.parent
TESTSET_RUNS_DIR = REPO_ROOT / "data" / "testset_runs"
CONVERSATION_RUNS_DIR = REPO_ROOT / "data" / "conversation_runs"
USAGE_LOG = REPO_ROOT / "data" / "logs" / "qa_agent_runs.jsonl"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "testset_runner"
RUN_FIXTURES = [FIXTURES_DIR / "pre-006-run.json", FIXTURES_DIR / "008-sample-run.json"]


def _files(directory: Path) -> list[Path]:
    return sorted(directory.glob("*.json")) if directory.is_dir() else []


def _params(directory: Path) -> list:
    files = _files(directory)
    if not files:
        reason = f"{directory.relative_to(REPO_ROOT)} is absent or empty (gitignored; CI checkout)"
        return [pytest.param(None, marks=pytest.mark.skip(reason=reason), id="absent")]
    return [pytest.param(path, id=path.name) for path in files]


def _assert_pre_012_text_matching(run, raw: dict) -> None:
    if raw.get("text_matching") is None:
        assert run.text_matching is None
        return
    assert "join_hyphens" not in raw["text_matching"], "not a pre-012 record"
    assert run.text_matching is not None
    assert run.text_matching.join_hyphens is False
    for key, value in raw["text_matching"].items():
        assert getattr(run.text_matching, key) == value


def _is_012_or_later(run, raw: dict) -> bool:
    """A run written since 012 records its check config; it must load it back unchanged,
    except that a config written before rule v4 existed loads as rule v3 (the pre-012
    defaults below don't apply to it)."""
    if "ambiguity_check" not in raw:
        return False
    stored = raw["ambiguity_check"]
    expected = {"rule": "v3", **stored} if stored is not None else None
    assert run.ambiguity_check == (
        None if expected is None else AmbiguityCheckConfig.model_validate(expected)
    )
    return True


def _assert_old_test_run(path: Path) -> None:
    raw = json.loads(path.read_text())
    run = JsonFileRunStore(path.parent).load(path)
    if _is_012_or_later(run, raw):
        return

    assert run.ambiguity_check is None
    _assert_pre_012_text_matching(run, raw)
    assert all(result.ambiguity is None for result in run.results)
    assert run.target.prompt_version == raw["target"].get("prompt_version")


@pytest.mark.parametrize("path", _params(TESTSET_RUNS_DIR))
def test_stored_testset_runs_load_with_pre_012_defaults(path: Path) -> None:
    _assert_old_test_run(path)


@pytest.mark.parametrize("path", [pytest.param(p, id=p.name) for p in RUN_FIXTURES])
def test_run_fixtures_load_with_pre_012_defaults(path: Path) -> None:
    _assert_old_test_run(path)


def test_some_stored_testset_run_keeps_a_v2_prompt_version() -> None:
    """The example the contract names: a stored `v2` is not replaced by the new default."""
    files = _files(TESTSET_RUNS_DIR)
    v2_files = [p for p in files if json.loads(p.read_text())["target"].get("prompt_version") == "v2"]
    if not v2_files:
        pytest.skip("no stored testset run recorded prompt_version v2")
    run = JsonFileRunStore(TESTSET_RUNS_DIR).load(v2_files[0])
    assert run.target.prompt_version == "v2"


@pytest.mark.parametrize("path", _params(CONVERSATION_RUNS_DIR))
def test_stored_conversation_runs_load_with_pre_012_defaults(path: Path) -> None:
    raw = json.loads(path.read_text())
    run = JsonFileConversationRunStore(path.parent).load(path)
    if _is_012_or_later(run, raw):
        return

    assert run.ambiguity_check is None
    _assert_pre_012_text_matching(run, raw)
    assert all(
        turn.ambiguity is None for conversation in run.results for turn in conversation.turns
    )
    assert run.prompt_version == raw["prompt_version"]
    assert run.target.prompt_version == raw["target"].get("prompt_version")


def test_old_usage_log_lines_load_with_no_ambiguity_and_no_prompt_version() -> None:
    if not USAGE_LOG.is_file():
        pytest.skip(f"{USAGE_LOG.relative_to(REPO_ROOT)} is absent (gitignored; CI checkout)")

    checked = 0
    for line_number, line in enumerate(USAGE_LOG.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        raw = json.loads(line)
        if "ambiguity" in raw or "prompt_version" in raw:
            continue  # a line written from 012 on (e.g. by a live run)
        try:
            entry = AgentRunLogEntry.model_validate(raw)
        except ValidationError as exc:
            pytest.fail(f"line {line_number} does not load as AgentRunLogEntry: {exc}")
        assert entry.ambiguity is None, f"line {line_number}"
        assert entry.prompt_version is None, f"line {line_number}"
        if raw.get("conversation") is not None:
            assert entry.conversation is not None
            assert entry.conversation.prompt_version == raw["conversation"]["prompt_version"], (
                f"line {line_number}"
            )
        checked += 1

    if checked == 0:
        pytest.skip("the usage log has no pre-012 lines")


def test_a_check_config_without_a_rule_loads_as_rule_v3() -> None:
    """Runs recorded before rule v4 existed ran rule v3; a new config defaults to v4."""
    from testset_runner.models import stored_ambiguity_check

    assert stored_ambiguity_check({"enabled": True, "prompts": "v1", "words": "pt_v1"})["rule"] == "v3"
    assert stored_ambiguity_check({"enabled": True, "rule": "v4"})["rule"] == "v4"
    assert stored_ambiguity_check(None) is None
    assert AmbiguityCheckConfig().rule == "v4"
