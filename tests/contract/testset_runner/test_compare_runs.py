"""Contract tests for User Story 2 Acceptance Scenarios (quickstart.md Scenario 6),
per contracts/comparing.md.
"""

import json
from pathlib import Path

import pytest

from qa_agent.ambiguity import AmbiguityCheckConfig
from qa_agent.models import QuestionAnsweringResult
from testset_runner.comparator import compare_runs
from testset_runner.models import TargetConfiguration
from testset_runner.runner import run_testset
from testset_runner.store import JsonFileRunStore

REPO_ROOT = Path(__file__).parent.parent.parent.parent
BUNDLED_TESTSET = REPO_ROOT / "data" / "testsets" / "orcamentos-aeb-csv.json"


class ScriptedAnswerer:
    """Answers every question with its own `expected` value, except `wrong_ns`,
    which get a deliberately incorrect numeric answer instead."""

    def __init__(self, testset_path: Path, *, wrong_ns: frozenset[int] = frozenset()) -> None:
        records = json.loads(testset_path.read_bytes())
        self._by_question_text = {record["question"]: record for record in records}
        self._wrong_ns = wrong_ns

    def answer(self, question: str) -> QuestionAnsweringResult:
        record = self._by_question_text[question]
        if record["n"] in self._wrong_ns:
            answer = "A resposta é 1."
        else:
            answer = f"A resposta é {record['expected']}."
        return QuestionAnsweringResult(
            answer=answer,
            dataset_key="orcamentos-aeb-csv",
            outcome="full",
            steps=[],
            errored=False,
        )


def test_comparison_accounts_for_every_question_not_just_the_changed_ones(
    tmp_path: Path,
) -> None:
    store = JsonFileRunStore(tmp_path)
    run_a = run_testset(
        BUNDLED_TESTSET,
        TargetConfiguration(model_name="model-a"),
        answerer=ScriptedAnswerer(BUNDLED_TESTSET, wrong_ns=frozenset({1})),
        store=store,
    )
    run_b = run_testset(
        BUNDLED_TESTSET,
        TargetConfiguration(model_name="model-b"),
        answerer=ScriptedAnswerer(BUNDLED_TESTSET),
        store=store,
    )

    comparison = compare_runs(
        f"{tmp_path}/{run_a.run_id}.json", f"{tmp_path}/{run_b.run_id}.json", store=store
    )

    assert len(comparison.entries) == 50
    assert sum(comparison.summary.values()) == 50
    entry_1 = next(e for e in comparison.entries if e.n == 1)
    assert entry_1.status_a == "not_matched"
    assert entry_1.status_b == "matched"
    assert entry_1.transition == "newly_passing"


def test_comparison_states_each_runs_target_configuration_directly(tmp_path: Path) -> None:
    store = JsonFileRunStore(tmp_path)
    run_a = run_testset(
        BUNDLED_TESTSET,
        TargetConfiguration(model_name="model-a", base_url="http://localhost:8000/v1"),
        answerer=ScriptedAnswerer(BUNDLED_TESTSET),
        store=store,
    )
    run_b = run_testset(
        BUNDLED_TESTSET,
        TargetConfiguration(model_name="model-b"),
        answerer=ScriptedAnswerer(BUNDLED_TESTSET),
        store=store,
    )

    comparison = compare_runs(
        f"{tmp_path}/{run_a.run_id}.json", f"{tmp_path}/{run_b.run_id}.json", store=store
    )

    assert comparison.run_a.model_name == "model-a"
    assert comparison.run_a.base_url == "http://localhost:8000/v1"
    assert comparison.run_b.model_name == "model-b"
    assert comparison.run_b.base_url is None


# --- 012 US4: the ambiguity check config is reported, never graded ----------------------


def _without_ambiguity_check(run_file: Path, out_dir: Path) -> Path:
    """The same stored run with its `ambiguity_check` removed (as a pre-012 run has it)."""
    raw = json.loads(run_file.read_text())
    raw.pop("ambiguity_check", None)
    out_dir.mkdir(parents=True, exist_ok=True)
    stripped = out_dir / run_file.name
    stripped.write_text(json.dumps(raw))
    return stripped


@pytest.mark.parametrize(
    "config_a,config_b",
    [
        (AmbiguityCheckConfig(enabled=True), AmbiguityCheckConfig(enabled=False)),
        (AmbiguityCheckConfig(enabled=False), AmbiguityCheckConfig(enabled=True)),
        (AmbiguityCheckConfig(enabled=True), None),
        (None, AmbiguityCheckConfig(enabled=False)),
        (None, None),
    ],
    ids=["on-vs-off", "off-vs-on", "on-vs-none", "none-vs-off", "none-vs-none"],
)
def test_012_ambiguity_check_configs_are_reported_and_never_change_transitions(
    tmp_path: Path,
    config_a: AmbiguityCheckConfig | None,
    config_b: AmbiguityCheckConfig | None,
) -> None:
    store = JsonFileRunStore(tmp_path / "runs")
    run_a = run_testset(
        BUNDLED_TESTSET,
        TargetConfiguration(model_name="model-a"),
        answerer=ScriptedAnswerer(BUNDLED_TESTSET, wrong_ns=frozenset({1, 3})),
        store=store,
        ambiguity_check=config_a,
    )
    run_b = run_testset(
        BUNDLED_TESTSET,
        TargetConfiguration(model_name="model-b"),
        answerer=ScriptedAnswerer(BUNDLED_TESTSET, wrong_ns=frozenset({2, 3})),
        store=store,
        ambiguity_check=config_b,
    )
    file_a = tmp_path / "runs" / f"{run_a.run_id}.json"
    file_b = tmp_path / "runs" / f"{run_b.run_id}.json"

    comparison = compare_runs(file_a, file_b, store=store)
    baseline = compare_runs(
        _without_ambiguity_check(file_a, tmp_path / "plain"),
        _without_ambiguity_check(file_b, tmp_path / "plain"),
        store=store,
    )

    assert comparison.ambiguity_check_a == config_a
    assert comparison.ambiguity_check_b == config_b
    assert baseline.ambiguity_check_a is None
    assert baseline.ambiguity_check_b is None
    assert comparison.entries == baseline.entries
    assert comparison.summary == baseline.summary
    transitions = {e.n: e.transition for e in comparison.entries}
    assert transitions[1] == "newly_passing"
    assert transitions[2] == "newly_failing"
    assert transitions[3] == "still_failing"
