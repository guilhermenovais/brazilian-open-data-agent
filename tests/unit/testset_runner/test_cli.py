"""Unit test for cli.py's `run` subcommand flag wiring (US3, research.md §9)."""

from datetime import datetime, timezone
from pathlib import Path

import testset_runner.cli as cli_module
from testset_runner.cli import build_parser
import pytest

from testset_runner.models import (
    RetryPolicy,
    RunComparison,
    RunSummary,
    TargetConfiguration,
    Testset,
    TestRun,
)


def _fake_run(target: TargetConfiguration) -> TestRun:
    return TestRun(
        run_id="20260918T153000000000Z",
        created_at=datetime.now(timezone.utc),
        testset=Testset(path="some/testset.json", content_hash="abc", questions=[]),
        target=target,
        results=[],
        summary=RunSummary(
            total_questions=0,
            match_rate=0.0,
            by_status={},
            by_category={},
            target_unreachable=False,
        ),
    )


def test_run_subcommand_accepts_explicit_flags_without_env_vars(monkeypatch, tmp_path: Path) -> None:
    for var in ("QA_AGENT_MODEL", "QA_AGENT_BASE_URL", "QA_AGENT_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    captured: dict[str, object] = {}

    def fake_run_testset(
        testset_path, target, *, answerer, store, matcher=None, retry_policy=None, text_matching=None
    ):
        captured["testset_path"] = testset_path
        captured["target"] = target
        return _fake_run(target)

    monkeypatch.setattr(cli_module, "run_testset", fake_run_testset)

    parser = build_parser()
    args = parser.parse_args(
        [
            "run",
            "--testset",
            "some/testset.json",
            "--model",
            "gpt-4o-mini",
            "--base-url",
            "http://localhost:8000/v1",
            "--api-key",
            "sk-test",
            "--out-dir",
            str(tmp_path),
        ]
    )

    exit_code = args.func(args)

    assert exit_code == 0
    assert captured["testset_path"] == "some/testset.json"
    target = captured["target"]
    assert isinstance(target, TargetConfiguration)
    assert target.model_name == "gpt-4o-mini"
    assert target.base_url == "http://localhost:8000/v1"


def test_run_subcommand_falls_back_to_env_vars_when_flags_are_omitted(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "env-model")
    monkeypatch.setenv("QA_AGENT_BASE_URL", "http://env-host/v1")
    monkeypatch.delenv("QA_AGENT_API_KEY", raising=False)

    captured: dict[str, object] = {}

    def fake_run_testset(
        testset_path, target, *, answerer, store, matcher=None, retry_policy=None, text_matching=None
    ):
        captured["target"] = target
        return _fake_run(target)

    monkeypatch.setattr(cli_module, "run_testset", fake_run_testset)

    parser = build_parser()
    args = parser.parse_args(
        ["run", "--testset", "some/testset.json", "--out-dir", str(tmp_path)]
    )

    exit_code = args.func(args)

    assert exit_code == 0
    target = captured["target"]
    assert isinstance(target, TargetConfiguration)
    assert target.model_name == "env-model"
    assert target.base_url == "http://env-host/v1"


def test_run_subcommand_requires_a_model(monkeypatch, tmp_path: Path) -> None:
    for var in ("QA_AGENT_MODEL", "QA_AGENT_BASE_URL", "QA_AGENT_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    parser = build_parser()
    args = parser.parse_args(["run", "--testset", "some/testset.json", "--out-dir", str(tmp_path)])

    exit_code = args.func(args)

    assert exit_code == 1


# --- 006: failure-type report lines -----------------------------------------------


def _summary(**overrides) -> RunSummary:
    fields: dict = dict(
        total_questions=6,
        match_rate=0.0,
        by_status={"errored": 4, "matched": 2},
        by_category={},
        target_unreachable=False,
        errored_by_failure_type={"AuthenticationError": 1, "ConnectError": 3},
    )
    fields.update(overrides)
    return RunSummary(**fields)


def _run_cli_with_summary(monkeypatch, tmp_path: Path, capsys, summary: RunSummary) -> str:
    for var in ("QA_AGENT_MODEL", "QA_AGENT_BASE_URL", "QA_AGENT_API_KEY", "QA_AGENT_MAX_ATTEMPTS"):
        monkeypatch.delenv(var, raising=False)

    def fake_run_testset(testset_path, target, *, answerer, store, matcher=None, **kwargs):
        run = _fake_run(target)
        return run.model_copy(update={"summary": summary})

    monkeypatch.setattr(cli_module, "run_testset", fake_run_testset)
    args = build_parser().parse_args(
        ["run", "--testset", "t.json", "--model", "m", "--out-dir", str(tmp_path)]
    )
    assert args.func(args) == 0
    return capsys.readouterr().out


def test_run_prints_errored_counts_per_failure_type_most_common_first(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    out = _run_cli_with_summary(monkeypatch, tmp_path, capsys, _summary())

    lines = out.splitlines()
    header = lines.index("Errored by failure type:")
    assert lines[header + 1 : header + 3] == ["  ConnectError: 3", "  AuthenticationError: 1"]
    assert "Most common failure" not in out


def test_run_names_the_most_common_failure_after_the_unreachable_warning(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    out = _run_cli_with_summary(
        monkeypatch, tmp_path, capsys, _summary(target_unreachable=True)
    )

    lines = out.splitlines()
    warning = next(i for i, line in enumerate(lines) if line.startswith("WARNING"))
    assert lines[warning + 1] == "Most common failure: ConnectError (3 questions)"


def test_run_omits_the_failure_type_block_when_nothing_errored(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    out = _run_cli_with_summary(
        monkeypatch,
        tmp_path,
        capsys,
        _summary(by_status={"matched": 6}, errored_by_failure_type={}),
    )

    assert "Errored by failure type:" not in out


def test_run_prints_retried_and_exhausted_question_counts(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    out = _run_cli_with_summary(
        monkeypatch, tmp_path, capsys, _summary(retried_questions=4, errored_after_retries=1)
    )

    lines = out.splitlines()
    assert "Questions retried: 4" in lines
    assert "Errored after exhausting retries: 1" in lines
    assert lines.index("Errored after exhausting retries: 1") < lines.index(
        "Errored by failure type:"
    )


def test_run_prints_not_recorded_for_missing_retry_counts(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    out = _run_cli_with_summary(monkeypatch, tmp_path, capsys, _summary())

    assert "Questions retried: not recorded" in out
    assert "Errored after exhausting retries: not recorded" in out



# --- 006 US3: --max-attempts and the recorded policy ------------------------------------


def _invoke_run(monkeypatch, tmp_path: Path, extra: list[str]) -> tuple[int, dict]:
    for var in ("QA_AGENT_BASE_URL", "QA_AGENT_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    captured: dict[str, object] = {}

    def fake_run_testset(
        testset_path, target, *, answerer, store, matcher=None, retry_policy=None, text_matching=None
    ):
        captured["retry_policy"] = retry_policy
        captured["text_matching"] = text_matching
        return _fake_run(target).model_copy(
            update={"retry_policy": retry_policy, "text_matching": text_matching}
        )

    monkeypatch.setattr(cli_module, "run_testset", fake_run_testset)
    args = build_parser().parse_args(
        ["run", "--testset", "t.json", "--model", "m", "--out-dir", str(tmp_path), *extra]
    )
    return args.func(args), captured


def test_max_attempts_flag_sets_the_retry_policy(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("QA_AGENT_MAX_ATTEMPTS", raising=False)
    exit_code, captured = _invoke_run(monkeypatch, tmp_path, ["--max-attempts", "5"])
    assert exit_code == 0
    assert captured["retry_policy"] == RetryPolicy(max_attempts=5)


def test_max_attempts_falls_back_to_the_env_var(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QA_AGENT_MAX_ATTEMPTS", "2")
    _, captured = _invoke_run(monkeypatch, tmp_path, [])
    assert captured["retry_policy"] == RetryPolicy(max_attempts=2)


def test_max_attempts_defaults_to_three(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("QA_AGENT_MAX_ATTEMPTS", raising=False)
    _, captured = _invoke_run(monkeypatch, tmp_path, [])
    assert captured["retry_policy"] == RetryPolicy(max_attempts=3)


@pytest.mark.parametrize(
    "flag_value,env_value",
    [("0", None), ("-1", None), ("abc", None), (None, "0")],
    ids=["zero", "negative", "not-a-number", "env-zero"],
)
def test_invalid_max_attempts_is_rejected_before_running(
    monkeypatch, tmp_path: Path, capsys, flag_value: str | None, env_value: str | None
) -> None:
    if env_value is None:
        monkeypatch.delenv("QA_AGENT_MAX_ATTEMPTS", raising=False)
    else:
        monkeypatch.setenv("QA_AGENT_MAX_ATTEMPTS", env_value)
    extra = [f"--max-attempts={flag_value}"] if flag_value is not None else []

    exit_code, captured = _invoke_run(monkeypatch, tmp_path, extra)

    assert exit_code == 1
    assert "Error: --max-attempts must be an integer >= 1." in capsys.readouterr().err
    assert captured == {}


def test_run_prints_the_retry_policy(monkeypatch, tmp_path: Path, capsys) -> None:
    monkeypatch.delenv("QA_AGENT_MAX_ATTEMPTS", raising=False)
    _invoke_run(monkeypatch, tmp_path, [])
    assert "Retry policy: max_attempts=3, waits 2.0s x2.0 (cap 60.0s)" in capsys.readouterr().out


def test_compare_prints_each_runs_retry_policy_or_not_recorded(monkeypatch, capsys) -> None:
    comparison = RunComparison(
        run_a=TargetConfiguration(model_name="a"),
        run_b=TargetConfiguration(model_name="b"),
        entries=[],
        summary={},
        retry_policy_a=None,
        retry_policy_b=RetryPolicy(max_attempts=3),
    )
    monkeypatch.setattr(cli_module, "compare_runs", lambda a, b, *, store: comparison)
    args = build_parser().parse_args(["compare", "a.json", "b.json"])

    assert args.func(args) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("Run A:")
    assert lines[1] == "  retry policy: not recorded"
    assert lines[3].startswith("Run B:")
    assert lines[4] == "  retry policy: max_attempts=3, waits 2.0s x2.0 (cap 60.0s)"


# --- 008 US4: --prompt-version and the recorded version/fingerprint ----------------------

FIXTURES = Path(__file__).parent.parent.parent / "fixtures" / "testset_runner"


def _invoke_with_version(
    monkeypatch, tmp_path: Path, extra: list[str], *, fingerprints: list[str] | None = None
) -> tuple[int, dict]:
    for var in ("QA_AGENT_BASE_URL", "QA_AGENT_API_KEY", "QA_AGENT_PROMPT_VERSION"):
        monkeypatch.delenv(var, raising=False)
    captured: dict[str, object] = {}

    def fake_run_testset(testset_path, target, *, answerer, store, **kwargs):
        captured["target"] = target
        return _fake_run(target).model_copy(update={"briefing_fingerprints": fingerprints})

    monkeypatch.setattr(cli_module, "run_testset", fake_run_testset)
    args = build_parser().parse_args(
        ["run", "--testset", "t.json", "--model", "m", "--out-dir", str(tmp_path), *extra]
    )
    return args.func(args), captured


def test_008_us4_1_run_defaults_to_v2(monkeypatch, tmp_path: Path) -> None:
    exit_code, captured = _invoke_with_version(monkeypatch, tmp_path, [])
    assert exit_code == 0
    target = captured["target"]
    assert isinstance(target, TargetConfiguration)
    assert target.prompt_version == "v2"


def test_008_us4_2_run_with_v1(monkeypatch, tmp_path: Path) -> None:
    exit_code, captured = _invoke_with_version(monkeypatch, tmp_path, ["--prompt-version", "v1"])
    assert exit_code == 0
    target = captured["target"]
    assert isinstance(target, TargetConfiguration)
    assert target.prompt_version == "v1"


def test_008_us4_3_unknown_version_fails_fast(monkeypatch, tmp_path: Path, capsys) -> None:
    def loader_must_not_run(self, path):
        raise AssertionError("the testset must not be loaded for an unknown prompt version")

    monkeypatch.setattr("testset_runner.loader.TestsetLoader.load", loader_must_not_run)
    out_dir = tmp_path / "runs"

    exit_code, captured = _invoke_with_version(
        monkeypatch, out_dir, ["--prompt-version", "v9"]
    )

    assert exit_code == 1
    assert (
        "Error: unknown prompt version 'v9' (available: v1, v2, v3)." in capsys.readouterr().err
    )
    assert captured == {}
    assert not out_dir.exists() or not any(out_dir.iterdir())


@pytest.mark.parametrize(
    "fingerprints,expected_line",
    [
        (["3f5a9c0d12ab" + "0" * 52], "Briefing fingerprint: 3f5a9c0d12ab"),
        (["a" * 64, "b" * 64], f"Briefing fingerprint: {'a' * 12}, {'b' * 12}"),
        ([], "Briefing fingerprint: none"),
        (None, "Briefing fingerprint: not recorded"),
    ],
    ids=["one", "several", "empty", "not-recorded"],
)
def test_008_run_summary_prints_version_and_fingerprint(
    monkeypatch, tmp_path: Path, capsys, fingerprints, expected_line: str
) -> None:
    _invoke_with_version(monkeypatch, tmp_path, [], fingerprints=fingerprints)

    lines = capsys.readouterr().out.splitlines()
    assert "Prompt version: v2" in lines
    assert expected_line in lines


def test_008_us4_4_compare_prints_not_recorded(monkeypatch, capsys) -> None:
    pre_006 = str(FIXTURES / "pre-006-run.json")
    args = build_parser().parse_args(["compare", pre_006, pre_006])

    assert args.func(args) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "Run A: model=pre-006-model base_url=None prompt_version=not recorded"
    assert lines[2] == "  briefing fingerprint: not recorded"
    assert lines[3].startswith("Run B:")
    assert lines[3].endswith("prompt_version=not recorded")
    assert lines[5] == "  briefing fingerprint: not recorded"
    assert lines[6] == "Briefing fingerprints differ: no"


def test_008_compare_prints_versions_and_fingerprints(monkeypatch, capsys) -> None:
    comparison = RunComparison(
        run_a=TargetConfiguration(model_name="a", prompt_version="v1"),
        run_b=TargetConfiguration(model_name="b", prompt_version="v2"),
        entries=[],
        summary={},
        briefing_fingerprints_a=["a" * 64],
        briefing_fingerprints_b=["b" * 64],
        briefing_fingerprints_differ=True,
    )
    monkeypatch.setattr(cli_module, "compare_runs", lambda a, b, *, store: comparison)
    args = build_parser().parse_args(["compare", "a.json", "b.json"])

    assert args.func(args) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "Run A: model=a base_url=None prompt_version=v1"
    assert lines[2] == f"  briefing fingerprint: {'a' * 12}"
    assert lines[3] == "Run B: model=b base_url=None prompt_version=v2"
    assert lines[5] == f"  briefing fingerprint: {'b' * 12}"
    assert lines[6] == "Briefing fingerprints differ: yes"


# --- 008: run-conversations -----------------------------------------------------------


def _fake_conversation_run(target, *, history_char_limit, retry_policy, summary=None):
    from testset_runner.conversation_models import (
        ConversationRun,
        ConversationRunSummary,
        ConversationTestset,
    )

    return ConversationRun(
        run_id="20260925T120000000000Z",
        created_at=datetime.now(timezone.utc),
        testset=ConversationTestset(path="c.json", content_hash="abc", conversations=[]),
        target=target,
        retry_policy=retry_policy,
        history_char_limit=history_char_limit,
        prompt_version="v3",
        results=[],
        summary=summary
        or ConversationRunSummary(
            total_conversations=0,
            total_turns=0,
            scored_turns=0,
            match_rate=0.0,
            by_status={},
            by_category={},
            turns_with_ungrounded_figures=0,
            target_unreachable=False,
        ),
    )


def _invoke_conversations(monkeypatch, tmp_path: Path, extra: list[str], summary=None) -> tuple[int, dict]:
    for var in ("QA_AGENT_BASE_URL", "QA_AGENT_API_KEY", "QA_AGENT_MAX_ATTEMPTS"):
        monkeypatch.delenv(var, raising=False)
    captured: dict[str, object] = {}

    def fake_run_conversations(
        testset_path, target, *, answerer, store, history_char_limit, retry_policy, **kwargs
    ):
        captured.update(
            testset_path=testset_path,
            target=target,
            answerer=answerer,
            history_char_limit=history_char_limit,
            retry_policy=retry_policy,
        )
        return _fake_conversation_run(
            target, history_char_limit=history_char_limit, retry_policy=retry_policy, summary=summary
        )

    monkeypatch.setattr(cli_module, "run_conversations", fake_run_conversations)
    args = build_parser().parse_args(
        ["run-conversations", "--testset", "c.json", "--out-dir", str(tmp_path), *extra]
    )
    return args.func(args), captured


def test_run_conversations_accepts_every_flag(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("QA_AGENT_MODEL", raising=False)
    monkeypatch.delenv("QA_AGENT_HISTORY_CHAR_LIMIT", raising=False)

    exit_code, captured = _invoke_conversations(
        monkeypatch,
        tmp_path,
        [
            "--model", "m",
            "--base-url", "http://localhost:8000/v1",
            "--api-key", "EMPTY",
            "--max-attempts", "2",
            "--history-char-limit", "500",
        ],
    )

    assert exit_code == 0
    assert captured["testset_path"] == "c.json"
    assert captured["target"] == TargetConfiguration(model_name="m", base_url="http://localhost:8000/v1")
    assert captured["retry_policy"] == RetryPolicy(max_attempts=2)
    assert captured["history_char_limit"] == 500
    assert captured["answerer"].history_char_limit == 500  # type: ignore[attr-defined]


def test_run_conversations_history_limit_defaults_and_env_fallback(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "m")
    monkeypatch.delenv("QA_AGENT_HISTORY_CHAR_LIMIT", raising=False)
    _, captured = _invoke_conversations(monkeypatch, tmp_path, [])
    assert captured["history_char_limit"] == 16000

    monkeypatch.setenv("QA_AGENT_HISTORY_CHAR_LIMIT", "700")
    _, captured = _invoke_conversations(monkeypatch, tmp_path, [])
    assert captured["history_char_limit"] == 700


@pytest.mark.parametrize("value", ["-1", "abc", "1.5"])
def test_run_conversations_rejects_an_invalid_history_limit(
    monkeypatch, tmp_path: Path, capsys, value: str
) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "m")

    exit_code, captured = _invoke_conversations(monkeypatch, tmp_path, [f"--history-char-limit={value}"])

    assert exit_code == 1
    assert captured == {}
    assert "Error: --history-char-limit must be an integer >= 0." in capsys.readouterr().err


def test_run_conversations_requires_a_model(monkeypatch, tmp_path: Path, capsys) -> None:
    monkeypatch.delenv("QA_AGENT_MODEL", raising=False)
    exit_code, captured = _invoke_conversations(monkeypatch, tmp_path, [])
    assert exit_code == 1
    assert captured == {}
    assert "Error: --model is required (or set QA_AGENT_MODEL)." in capsys.readouterr().err


def test_run_conversations_report(monkeypatch, tmp_path: Path, capsys) -> None:
    from testset_runner.conversation_models import ConversationRunSummary

    def cat(rate: float, scored: int) -> ConversationRunSummary:
        return ConversationRunSummary(
            total_conversations=1, total_turns=2, scored_turns=scored, match_rate=rate,
            by_status={}, by_category={}, turns_with_ungrounded_figures=0, target_unreachable=False,
        )

    summary = ConversationRunSummary(
        total_conversations=4,
        total_turns=9,
        scored_turns=6,
        match_rate=5 / 6,
        by_status={},
        by_category={"follow-up-year": cat(1.0, 3), "clarification": cat(2 / 3, 3)},
        turns_with_ungrounded_figures=2,
        target_unreachable=True,
    )
    monkeypatch.setenv("QA_AGENT_MODEL", "m")
    monkeypatch.delenv("QA_AGENT_HISTORY_CHAR_LIMIT", raising=False)

    _invoke_conversations(monkeypatch, tmp_path, [], summary=summary)

    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "Run 20260925T120000000000Z: 4 conversations, 9 turns (6 scored)",
        "WARNING: the target model/URL appears unreachable for the whole run — "
        "the match rate below is not meaningful.",
        "Match rate (scored turns): 83.3%",
        "By category:",
        "  clarification: 66.7% (3 scored turns)",
        "  follow-up-year: 100.0% (3 scored turns)",
        "Turns with ungrounded figures: 2",
        "Briefing: not recorded",
        "Briefing fingerprint: not recorded",
        "Retry policy: max_attempts=3, waits 2.0s x2.0 (cap 60.0s)",
        "Text matching: not recorded",
        "History limit: 16000 characters; prompt: v3",
        f"Saved run to {str(tmp_path).rstrip('/')}/20260925T120000000000Z.json",
    ]


# --- 009: text matching passed to the run and reported --------------------------------


def test_009_run_records_and_prints_the_answerers_text_matching(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    from data_access.text_matching import TextMatchingConfig

    _, captured = _invoke_run(monkeypatch, tmp_path, [])

    assert captured["text_matching"] == TextMatchingConfig()
    lines = capsys.readouterr().out.splitlines()
    retry = next(i for i, line in enumerate(lines) if line.startswith("Retry policy:"))
    assert lines[retry + 1] == (
        "Text matching: value_list_threshold=30, max_suggestions=5, stopwords=pt_v1"
    )


def test_009_run_conversations_passes_the_answerers_text_matching(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("QA_AGENT_MODEL", "m")
    captured_kwargs: dict[str, object] = {}

    def fake_run_conversations(testset_path, target, *, answerer, store, **kwargs):
        captured_kwargs.update(kwargs, answerer=answerer)
        return _fake_conversation_run(
            target,
            history_char_limit=kwargs["history_char_limit"],
            retry_policy=kwargs["retry_policy"],
        )

    monkeypatch.setattr(cli_module, "run_conversations", fake_run_conversations)
    args = build_parser().parse_args(
        ["run-conversations", "--testset", "c.json", "--out-dir", str(tmp_path)]
    )

    assert args.func(args) == 0
    answerer = captured_kwargs["answerer"]
    assert captured_kwargs["text_matching"] is answerer.text_matching  # type: ignore[attr-defined]


# --- 011: --briefing-* flags, report and compare lines -----------------------------------


def _invoke_run_capturing_answerer(monkeypatch, tmp_path: Path, extra: list[str]) -> tuple[int, dict]:
    for var in ("QA_AGENT_BASE_URL", "QA_AGENT_API_KEY", "QA_AGENT_MAX_ATTEMPTS"):
        monkeypatch.delenv(var, raising=False)
    captured: dict[str, object] = {}

    def fake_run_testset(testset_path, target, *, answerer, store, **kwargs):
        captured["answerer"] = answerer
        return _fake_run(target).model_copy(update={"briefing": answerer.briefing_config})

    monkeypatch.setattr(cli_module, "run_testset", fake_run_testset)
    args = build_parser().parse_args(
        ["run", "--testset", "t.json", "--model", "m", "--out-dir", str(tmp_path), *extra]
    )
    return args.func(args), captured


BRIEFING_FLAGS = [
    "--briefing-source", "structured", "--briefing-root", "data/briefings", "--briefing-renderer", "markdown",
]


def test_011_run_briefing_flags_configure_the_answerer_and_print_the_briefing_line(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    from qa_agent.models import BriefingConfig

    exit_code, captured = _invoke_run_capturing_answerer(monkeypatch, tmp_path, BRIEFING_FLAGS)

    assert exit_code == 0
    assert captured["answerer"].briefing_config == BriefingConfig(  # type: ignore[attr-defined]
        source="structured", renderer="markdown", root="data/briefings"
    )
    lines = capsys.readouterr().out.splitlines()
    assert "Briefing: source=structured renderer=markdown root=data/briefings" in lines


def test_011_run_briefing_flags_override_env_vars(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QA_BRIEFING_SOURCE", "markdown")
    monkeypatch.setenv("QA_BRIEFING_RENDERER", "yaml")
    _, captured = _invoke_run_capturing_answerer(monkeypatch, tmp_path, ["--briefing-source", "structured"])
    config = captured["answerer"].briefing_config  # type: ignore[attr-defined]
    assert (config.source, config.renderer) == ("structured", "yaml")


def test_011_run_without_flags_uses_env_vars_then_defaults(monkeypatch, tmp_path: Path, capsys) -> None:
    for var in ("QA_BRIEFING_SOURCE", "QA_BRIEFING_ROOT", "QA_BRIEFING_RENDERER"):
        monkeypatch.delenv(var, raising=False)
    _invoke_run_capturing_answerer(monkeypatch, tmp_path, [])
    assert "Briefing: source=markdown renderer=none root=data/briefings_markdown" in capsys.readouterr().out


@pytest.mark.parametrize(
    "extra", [["--briefing-source", "json"], ["--briefing-renderer", "html"]], ids=["source", "renderer"]
)
def test_011_unknown_briefing_flag_value_exits_before_any_question(monkeypatch, tmp_path: Path, extra) -> None:
    with pytest.raises(SystemExit) as info:
        _invoke_run_capturing_answerer(monkeypatch, tmp_path, extra)
    assert info.value.code == 2


def test_011_unknown_briefing_env_value_exits_1_before_any_question(monkeypatch, tmp_path: Path, capsys) -> None:
    monkeypatch.setenv("QA_BRIEFING_SOURCE", "json")
    exit_code, captured = _invoke_run_capturing_answerer(monkeypatch, tmp_path, [])
    assert exit_code == 1
    assert captured == {}
    assert "invalid briefing setting" in capsys.readouterr().err


def test_011_run_conversations_accepts_briefing_flags_and_prints_the_line(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    from qa_agent.models import BriefingConfig

    monkeypatch.setenv("QA_AGENT_MODEL", "m")
    monkeypatch.delenv("QA_AGENT_HISTORY_CHAR_LIMIT", raising=False)
    exit_code, captured = _invoke_conversations(monkeypatch, tmp_path, BRIEFING_FLAGS)

    assert exit_code == 0
    assert captured["answerer"].briefing_config == BriefingConfig(  # type: ignore[attr-defined]
        source="structured", renderer="markdown", root="data/briefings"
    )
    assert "Briefing: not recorded" in capsys.readouterr().out  # the fake run records none


def test_011_compare_prints_each_runs_briefing_and_whether_it_differs(
    monkeypatch, capsys
) -> None:
    from qa_agent.models import BriefingConfig

    structured = BriefingConfig(source="structured", renderer="yaml", root="data/briefings")
    comparison = RunComparison(
        run_a=TargetConfiguration(model_name="a"),
        run_b=TargetConfiguration(model_name="b"),
        entries=[],
        summary={},
        briefing_a=None,
        briefing_b=structured,
        briefing_config_differ=True,
    )
    monkeypatch.setattr(cli_module, "compare_runs", lambda a, b, *, store: comparison)
    args = build_parser().parse_args(["compare", "a.json", "b.json"])

    assert args.func(args) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "Run A briefing: not recorded" in lines
    assert "Run B briefing: source=structured renderer=yaml root=data/briefings" in lines
    assert "Briefing configuration differs: yes" in lines
