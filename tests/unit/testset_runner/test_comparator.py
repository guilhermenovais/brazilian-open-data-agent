"""Unit tests for compare_runs's transition-bucket logic and hash-gating
(data-model.md's ComparisonEntry.transition rule)."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from testset_runner.comparator import compare_runs
from testset_runner.exceptions import IncompatibleRunsError
from qa_agent.models import QuestionAnsweringResult
from testset_runner.runner import run_testset
from testset_runner.store import JsonFileRunStore

FIXTURES = Path(__file__).parent.parent.parent / "fixtures" / "testset_runner"
PRE_006_RUN = FIXTURES / "pre-006-run.json"
MINI_TESTSET = FIXTURES / "mini-testset.json"


class ConstantAnswerer:
    def answer(self, question: str) -> QuestionAnsweringResult:
        return QuestionAnsweringResult(answer="42", dataset_key="sample", outcome="full")
from testset_runner.models import (
    QuestionResult,
    RetryPolicy,
    RunSummary,
    TargetConfiguration,
    Testset,
    TestRun,
)


class InMemoryRunStore:
    def __init__(self, runs: dict[str, TestRun]) -> None:
        self._runs = runs

    def save(self, run: TestRun) -> str:
        self._runs[run.run_id] = run
        return run.run_id

    def load(self, path: str | Path) -> TestRun:
        return self._runs[str(path)]


def _result(n: int, status: str) -> QuestionResult:
    return QuestionResult(
        n=n,
        question=f"Question {n}",
        expected="10",
        category="single-lookup",
        actual_answer="10",
        agent_outcome="full",
        dataset_key="sample",
        steps=[],
        match_status=status,
    )


def _run(run_id: str, content_hash: str, statuses: dict[int, str]) -> TestRun:
    results = [_result(n, status) for n, status in statuses.items()]
    summary = RunSummary(
        total_questions=len(results),
        match_rate=0.0,
        by_status={},
        by_category={},
        target_unreachable=False,
    )
    return TestRun(
        run_id=run_id,
        created_at=datetime.now(timezone.utc),
        testset=Testset(path="t.json", content_hash=content_hash, questions=[]),
        target=TargetConfiguration(model_name="fake"),
        results=results,
        summary=summary,
    )


def _compare(statuses_a: dict[int, str], statuses_b: dict[int, str]):
    run_a = _run("a", "hash1", statuses_a)
    run_b = _run("b", "hash1", statuses_b)
    store = InMemoryRunStore({"a": run_a, "b": run_b})
    return compare_runs("a", "b", store=store)


@pytest.mark.parametrize(
    "status_a,status_b,expected_transition",
    [
        ("matched", "matched", "still_passing"),
        ("not_matched", "matched", "newly_passing"),
        ("needs_review", "matched", "newly_passing"),
        ("errored", "matched", "newly_passing"),
        ("matched", "not_matched", "newly_failing"),
        ("matched", "needs_review", "newly_failing"),
        ("matched", "errored", "newly_failing"),
        ("not_matched", "not_matched", "still_failing"),
        ("needs_review", "not_matched", "still_failing"),
        ("not_matched", "needs_review", "still_failing"),
        ("needs_review", "errored", "still_failing"),
        ("needs_review", "needs_review", "unchanged_other"),
        ("errored", "errored", "unchanged_other"),
    ],
)
def test_transition_bucket_rules(status_a: str, status_b: str, expected_transition: str) -> None:
    comparison = _compare({1: status_a}, {1: status_b})
    assert comparison.entries[0].transition == expected_transition


def test_mismatched_content_hash_raises_before_any_entry_is_built() -> None:
    run_a = _run("a", "hash1", {1: "matched"})
    run_b = _run("b", "hash2", {1: "matched"})
    store = InMemoryRunStore({"a": run_a, "b": run_b})

    with pytest.raises(IncompatibleRunsError):
        compare_runs("a", "b", store=store)


# --- 006 US3: retry policies are shown, never compared on -------------------------------


def test_each_runs_retry_policy_is_reported_without_affecting_transitions() -> None:
    run_a = _run("a", "hash1", {1: "matched", 2: "errored"}).model_copy(
        update={"retry_policy": RetryPolicy(max_attempts=1)}
    )
    run_b = _run("b", "hash1", {1: "matched", 2: "errored"}).model_copy(
        update={"retry_policy": RetryPolicy(max_attempts=3)}
    )
    store = InMemoryRunStore({"a": run_a, "b": run_b})

    comparison = compare_runs("a", "b", store=store)

    assert comparison.retry_policy_a == RetryPolicy(max_attempts=1)
    assert comparison.retry_policy_b == RetryPolicy(max_attempts=3)
    assert [e.transition for e in comparison.entries] == ["still_passing", "unchanged_other"]


def test_a_pre_006_run_compares_against_a_new_run_of_the_same_testset(tmp_path: Path) -> None:
    store = JsonFileRunStore(tmp_path)
    new = run_testset(
        MINI_TESTSET, TargetConfiguration(model_name="new"), answerer=ConstantAnswerer(), store=store
    )

    comparison = compare_runs(PRE_006_RUN, tmp_path / f"{new.run_id}.json", store=store)

    assert comparison.retry_policy_a is None
    assert comparison.retry_policy_b == RetryPolicy()
    assert len(comparison.entries) == len(new.results)


# --- 008 US4: prompt versions and briefing fingerprints in the comparison ---------------


def _versioned(run: TestRun, version: str | None, fingerprints: list[str] | None) -> TestRun:
    return run.model_copy(
        update={
            "target": TargetConfiguration(model_name="fake", prompt_version=version),
            "briefing_fingerprints": fingerprints,
        }
    )


def _compare_runs(run_a: TestRun, run_b: TestRun):
    store = InMemoryRunStore({"a": run_a, "b": run_b})
    return compare_runs("a", "b", store=store)


_STATUSES_A = {1: "matched", 2: "not_matched", 3: "matched", 4: "needs_review"}
_STATUSES_B = {1: "matched", 2: "matched", 3: "not_matched", 4: "needs_review"}


def test_008_us4_5_comparison_shows_versions_and_fingerprints() -> None:
    comparison = _compare_runs(
        _versioned(_run("a", "hash1", _STATUSES_A), "v1", ["aaa"]),
        _versioned(_run("b", "hash1", _STATUSES_B), "v2", ["bbb"]),
    )

    assert comparison.run_a.prompt_version == "v1"
    assert comparison.run_b.prompt_version == "v2"
    assert comparison.briefing_fingerprints_a == ["aaa"]
    assert comparison.briefing_fingerprints_b == ["bbb"]
    assert comparison.briefing_fingerprints_differ is True


def test_008_us4_5_transitions_unchanged() -> None:
    plain = _compare_runs(_run("a", "hash1", _STATUSES_A), _run("b", "hash1", _STATUSES_B))
    versioned = _compare_runs(
        _versioned(_run("a", "hash1", _STATUSES_A), "v1", ["aaa"]),
        _versioned(_run("b", "hash1", _STATUSES_B), "v2", ["bbb"]),
    )

    assert versioned.entries == plain.entries
    assert versioned.summary == plain.summary


def test_008_both_none_fingerprints_do_not_differ() -> None:
    comparison = _compare_runs(_run("a", "hash1", _STATUSES_A), _run("b", "hash1", _STATUSES_B))
    assert comparison.briefing_fingerprints_a is None
    assert comparison.briefing_fingerprints_b is None
    assert comparison.briefing_fingerprints_differ is False


# --- 011: briefing configuration carried into the comparison (US2-5) ---------------------


def _compare_briefings(briefing_a, briefing_b):
    from testset_runner.comparator import compare_runs as compare

    run_a = _run("a", "hash1", {1: "matched"}).model_copy(update={"briefing": briefing_a})
    run_b = _run("b", "hash1", {1: "not_matched"}).model_copy(update={"briefing": briefing_b})
    return compare("a", "b", store=InMemoryRunStore({"a": run_a, "b": run_b}))


def test_011_briefing_configs_are_copied_from_each_run() -> None:
    from qa_agent.models import BriefingConfig

    markdown = BriefingConfig(source="markdown", renderer=None, root="data/briefings_markdown")
    structured = BriefingConfig(source="structured", renderer="yaml", root="data/briefings")
    comparison = _compare_briefings(markdown, structured)
    assert (comparison.briefing_a, comparison.briefing_b) == (markdown, structured)


@pytest.mark.parametrize(
    "changed",
    [{"source": "structured"}, {"renderer": "markdown"}, {"root": "data/other"}],
    ids=["source", "renderer", "root"],
)
def test_011_briefing_config_differ_when_any_part_differs(changed: dict) -> None:
    from qa_agent.models import BriefingConfig

    base = BriefingConfig(source="markdown", renderer="yaml", root="data/briefings")
    comparison = _compare_briefings(base, base.model_copy(update=changed))
    assert comparison.briefing_config_differ is True
    assert len(comparison.entries) == 1  # never incompatible


def test_011_equal_or_unrecorded_briefing_configs_do_not_differ() -> None:
    from qa_agent.models import BriefingConfig

    base = BriefingConfig(source="structured", renderer="yaml", root="data/briefings")
    assert _compare_briefings(base, base.model_copy()).briefing_config_differ is False
    assert _compare_briefings(None, None).briefing_config_differ is False
    assert _compare_briefings(base, None).briefing_config_differ is True
