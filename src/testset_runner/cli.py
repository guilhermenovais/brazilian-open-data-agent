"""CLI: `run`/`compare`/`run-conversations` subcommands (research.md §9).

Every flag has a QA_AGENT_*-prefixed environment-variable fallback, but flags exist
specifically so two different runs in the same shell session never require
re-exporting an environment variable between them (US3).

`run` flags: `--testset`, `--model` (QA_AGENT_MODEL), `--base-url` (QA_AGENT_BASE_URL),
`--api-key` (QA_AGENT_API_KEY), `--max-attempts` (QA_AGENT_MAX_ATTEMPTS, default 3 — the
attempts per question, 1 disables retries; 006 contracts/cli.md), `--prompt-version`
(QA_AGENT_PROMPT_VERSION, default v2; 008 contracts/prompt-version-and-run-record.md),
`--out-dir`.

`run-conversations` (008 contracts/cli.md) takes the same flags, except `--prompt-version`
(conversation turns always use the `v3` prompt), plus `--history-char-limit`
(QA_AGENT_HISTORY_CHAR_LIMIT, default 16000). One value configures both the answerer and
the run record, so the recorded `history_turns_used` is what the model actually received.

Both run commands take `--briefing-source {markdown,structured}`, `--briefing-root PATH` and
`--briefing-renderer {yaml,markdown}` (QA_BRIEFING_SOURCE/_ROOT/_RENDERER; 011
contracts/briefing-sources-and-rendering.md), recorded on the run and printed in its report.
"""

import argparse
import os
import sys

from pydantic import ValidationError

from data_access.text_matching import TextMatchingConfig
from qa_agent.answerer import QaAgentQuestionAnswerer
from qa_agent.exceptions import UnknownPromptVersionError
from qa_agent.models import BriefingConfig
from qa_agent.settings import BriefingSettings, briefing_settings_from
from testset_runner.comparator import compare_runs
from testset_runner.conversation_runner import run_conversations
from testset_runner.exceptions import IncompatibleRunsError, RunLoadError, TestsetLoadError
from testset_runner.models import RetryPolicy, TargetConfiguration
from testset_runner.runner import run_testset
from testset_runner.store import JsonFileConversationRunStore, JsonFileRunStore


def _run(args: argparse.Namespace) -> int:
    model = args.model or os.environ.get("QA_AGENT_MODEL")
    if not model:
        print("Error: --model is required (or set QA_AGENT_MODEL).", file=sys.stderr)
        return 1
    base_url = args.base_url or os.environ.get("QA_AGENT_BASE_URL")
    api_key = args.api_key or os.environ.get("QA_AGENT_API_KEY")
    max_attempts = _parse_max_attempts(
        args.max_attempts or os.environ.get("QA_AGENT_MAX_ATTEMPTS") or _DEFAULT_MAX_ATTEMPTS
    )
    if max_attempts is None:
        print("Error: --max-attempts must be an integer >= 1.", file=sys.stderr)
        return 1
    retry_policy = RetryPolicy(max_attempts=max_attempts)
    prompt_version = args.prompt_version or os.environ.get("QA_AGENT_PROMPT_VERSION")
    briefing = _briefing_settings(args)
    if briefing is None:
        return 1

    # Built before the testset is loaded, so an unknown prompt version fails fast.
    try:
        answerer = QaAgentQuestionAnswerer(
            model, base_url, api_key=api_key, prompt_version=prompt_version, briefing=briefing
        )
    except UnknownPromptVersionError as exc:
        print(f"Error: {exc}.", file=sys.stderr)
        return 1
    target = TargetConfiguration(
        model_name=model, base_url=base_url, prompt_version=answerer.prompt_version
    )
    store = JsonFileRunStore(args.out_dir)

    try:
        run = run_testset(
            args.testset,
            target,
            answerer=answerer,
            store=store,
            retry_policy=retry_policy,
            text_matching=answerer.text_matching,
        )
    except TestsetLoadError as exc:
        print(f"Error: could not load testset — {exc}", file=sys.stderr)
        return 1

    failure_counts = _by_count(run.summary.errored_by_failure_type or {})
    print(f"Run {run.run_id}: {run.summary.total_questions} questions")
    if run.summary.target_unreachable:
        print(
            "WARNING: the target model/URL appears unreachable for the whole run — "
            "the match rate below is not meaningful."
        )
        for failure_type, count in _most_common(failure_counts):
            print(f"Most common failure: {failure_type} ({count} questions)")
    print(f"Match rate: {run.summary.match_rate:.1%}")
    print("By category:")
    for category, cat_summary in sorted(run.summary.by_category.items()):
        print(
            f"  {category}: {cat_summary.match_rate:.1%} "
            f"({cat_summary.total_questions} questions)"
        )
    print(f"Prompt version: {_or_not_recorded(run.target.prompt_version)}")
    print(f"Briefing: {_describe_briefing(run.briefing)}")
    print(f"Briefing fingerprint: {_describe_fingerprints(run.briefing_fingerprints)}")
    print(f"Retry policy: {_describe_policy(run.retry_policy)}")
    print(f"Text matching: {_describe_text_matching(run.text_matching)}")
    print(f"Questions retried: {_or_not_recorded(run.summary.retried_questions)}")
    print(
        "Errored after exhausting retries: "
        f"{_or_not_recorded(run.summary.errored_after_retries)}"
    )
    if failure_counts:
        print("Errored by failure type:")
        for failure_type, count in failure_counts:
            print(f"  {failure_type}: {count}")
    print(f"Saved run to {args.out_dir.rstrip('/')}/{run.run_id}.json")
    return 0


def _run_conversations(args: argparse.Namespace) -> int:
    model = args.model or os.environ.get("QA_AGENT_MODEL")
    if not model:
        print("Error: --model is required (or set QA_AGENT_MODEL).", file=sys.stderr)
        return 1
    base_url = args.base_url or os.environ.get("QA_AGENT_BASE_URL")
    api_key = args.api_key or os.environ.get("QA_AGENT_API_KEY")
    max_attempts = _parse_max_attempts(
        args.max_attempts or os.environ.get("QA_AGENT_MAX_ATTEMPTS") or _DEFAULT_MAX_ATTEMPTS
    )
    if max_attempts is None:
        print("Error: --max-attempts must be an integer >= 1.", file=sys.stderr)
        return 1
    history_char_limit = _parse_history_char_limit(
        args.history_char_limit
        or os.environ.get("QA_AGENT_HISTORY_CHAR_LIMIT")
        or _DEFAULT_HISTORY_CHAR_LIMIT
    )
    if history_char_limit is None:
        print("Error: --history-char-limit must be an integer >= 0.", file=sys.stderr)
        return 1
    retry_policy = RetryPolicy(max_attempts=max_attempts)
    briefing = _briefing_settings(args)
    if briefing is None:
        return 1

    target = TargetConfiguration(model_name=model, base_url=base_url)
    answerer = QaAgentQuestionAnswerer(
        target.model_name,
        target.base_url,
        api_key=api_key,
        history_char_limit=history_char_limit,
        briefing=briefing,
    )
    store = JsonFileConversationRunStore(args.out_dir)

    try:
        run = run_conversations(
            args.testset,
            target,
            answerer=answerer,
            store=store,
            history_char_limit=answerer.history_char_limit,
            retry_policy=retry_policy,
            text_matching=answerer.text_matching,
        )
    except TestsetLoadError as exc:
        print(f"Error: could not load testset — {exc}", file=sys.stderr)
        return 1

    summary = run.summary
    print(
        f"Run {run.run_id}: {summary.total_conversations} conversations, "
        f"{summary.total_turns} turns ({summary.scored_turns} scored)"
    )
    if summary.target_unreachable:
        print(
            "WARNING: the target model/URL appears unreachable for the whole run — "
            "the match rate below is not meaningful."
        )
    print(f"Match rate (scored turns): {summary.match_rate:.1%}")
    print("By category:")
    for category, cat_summary in sorted(summary.by_category.items()):
        print(
            f"  {category}: {cat_summary.match_rate:.1%} "
            f"({cat_summary.scored_turns} scored turns)"
        )
    print(f"Turns with ungrounded figures: {summary.turns_with_ungrounded_figures}")
    print(f"Briefing: {_describe_briefing(run.briefing)}")
    print(f"Briefing fingerprint: {_describe_fingerprints(run.briefing_fingerprints)}")
    print(f"Retry policy: {_describe_policy(run.retry_policy)}")
    print(f"Text matching: {_describe_text_matching(run.text_matching)}")
    print(f"History limit: {run.history_char_limit} characters; prompt: {run.prompt_version}")
    print(f"Saved run to {args.out_dir.rstrip('/')}/{run.run_id}.json")
    return 0


_DEFAULT_MAX_ATTEMPTS = "3"
_DEFAULT_HISTORY_CHAR_LIMIT = "16000"


def _briefing_settings(args: argparse.Namespace) -> BriefingSettings | None:
    """The run's `BriefingSettings` (flag > env > default), or `None` after printing why an
    env var value is invalid. Unknown flag values are already rejected by argparse."""
    try:
        return briefing_settings_from(
            source=args.briefing_source, root=args.briefing_root, renderer=args.briefing_renderer
        )
    except ValidationError as exc:
        print(f"Error: invalid briefing setting — {exc}", file=sys.stderr)
        return None


def _describe_briefing(config: BriefingConfig | None) -> str:
    if config is None:
        return "not recorded"
    return f"source={config.source} renderer={config.renderer or 'none'} root={config.root}"


def _parse_max_attempts(raw: str) -> int | None:
    """The value as an int ≥ 1, or `None` when it is anything else."""
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value >= 1 else None


def _parse_history_char_limit(raw: str) -> int | None:
    """The value as an int ≥ 0, or `None` when it is anything else."""
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value >= 0 else None


def _describe_policy(policy: RetryPolicy | None) -> str:
    if policy is None:
        return "not recorded"
    return (
        f"max_attempts={policy.max_attempts}, waits {policy.initial_wait_seconds}s "
        f"x{policy.backoff_multiplier} (cap {policy.max_wait_seconds}s)"
    )


def _describe_text_matching(config: TextMatchingConfig | None) -> str:
    if config is None:
        return "not recorded"
    return (
        f"value_list_threshold={config.value_list_threshold}, "
        f"max_suggestions={config.max_suggestions}, stopwords={config.stopwords}"
    )


def _or_not_recorded(value: object | None) -> str:
    return "not recorded" if value is None else str(value)


_FINGERPRINT_DISPLAY_LENGTH = 12


def _describe_fingerprints(fingerprints: list[str] | None) -> str:
    """The first 12 hex characters of each, comma-separated; `none` for an empty list."""
    if fingerprints is None:
        return "not recorded"
    if not fingerprints:
        return "none"
    return ", ".join(fp[:_FINGERPRINT_DISPLAY_LENGTH] for fp in fingerprints)


def _by_count(counts: dict[str, int]) -> list[tuple[str, int]]:
    """Count descending, then type name — the order every failure-type listing uses."""
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def _most_common(ordered: list[tuple[str, int]]) -> list[tuple[str, int]]:
    return [item for item in ordered if item[1] == ordered[0][1]] if ordered else []


def _compare(args: argparse.Namespace) -> int:
    store = JsonFileRunStore("data/testset_runs")

    try:
        comparison = compare_runs(args.run_a, args.run_b, store=store)
    except RunLoadError as exc:
        print(f"Error: could not load a run — {exc}", file=sys.stderr)
        return 1
    except IncompatibleRunsError as exc:
        print(f"Error: the two runs are not comparable — {exc}", file=sys.stderr)
        return 1

    for label, target, policy, fingerprints in (
        ("A", comparison.run_a, comparison.retry_policy_a, comparison.briefing_fingerprints_a),
        ("B", comparison.run_b, comparison.retry_policy_b, comparison.briefing_fingerprints_b),
    ):
        print(
            f"Run {label}: model={target.model_name} base_url={target.base_url} "
            f"prompt_version={_or_not_recorded(target.prompt_version)}"
        )
        print(f"  retry policy: {_describe_policy(policy)}")
        print(f"  briefing fingerprint: {_describe_fingerprints(fingerprints)}")
    differ = "yes" if comparison.briefing_fingerprints_differ else "no"
    print(f"Briefing fingerprints differ: {differ}")
    for label, briefing in (("A", comparison.briefing_a), ("B", comparison.briefing_b)):
        print(f"Run {label} briefing: {_describe_briefing(briefing)}")
    print(f"Briefing configuration differs: {'yes' if comparison.briefing_config_differ else 'no'}")
    print()
    for transition, count in sorted(comparison.summary.items()):
        print(f"  {transition}: {count}")
    print()
    for entry in comparison.entries:
        if entry.transition in ("newly_passing", "newly_failing"):
            print(f"  [{entry.transition}] n={entry.n}: {entry.question}")
    return 0


def add_briefing_arguments(parser: argparse.ArgumentParser) -> None:
    """`--briefing-source/--briefing-root/--briefing-renderer` (011 contracts)."""
    parser.add_argument("--briefing-source", choices=["markdown", "structured"])
    parser.add_argument("--briefing-root")
    parser.add_argument("--briefing-renderer", choices=["yaml", "markdown"])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="testset_runner")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--testset", required=True)
    run_parser.add_argument("--model")
    run_parser.add_argument("--base-url")
    run_parser.add_argument("--api-key")
    run_parser.add_argument("--max-attempts")
    run_parser.add_argument("--prompt-version")
    add_briefing_arguments(run_parser)
    run_parser.add_argument("--out-dir", default="data/testset_runs")
    run_parser.set_defaults(func=_run)

    conversations_parser = subparsers.add_parser("run-conversations")
    conversations_parser.add_argument("--testset", required=True)
    conversations_parser.add_argument("--model")
    conversations_parser.add_argument("--base-url")
    conversations_parser.add_argument("--api-key")
    conversations_parser.add_argument("--max-attempts")
    conversations_parser.add_argument("--history-char-limit")
    add_briefing_arguments(conversations_parser)
    conversations_parser.add_argument("--out-dir", default="data/conversation_runs")
    conversations_parser.set_defaults(func=_run_conversations)

    compare_parser = subparsers.add_parser("compare")
    compare_parser.add_argument("run_a")
    compare_parser.add_argument("run_b")
    compare_parser.set_defaults(func=_compare)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
