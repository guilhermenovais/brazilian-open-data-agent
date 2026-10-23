"""Maintainer CLI: `python -m briefings.cli validate <briefing.yaml> [--datasets-root PATH]`.

Prints one line per violation, `<kind> at <location>: <message> (expected …, actual …)`,
then `<N> violations`. Exit code 0 when the report is empty, 1 on violations, 2 when the
file cannot be loaded (contracts/validator.md). The dataset checked is
`<datasets-root>/<briefing name>`.
"""

import argparse
import sys
from pathlib import Path

from briefings.loader import BriefingLoadError, load_briefing
from briefings.validator import Violation, validate

DEFAULT_DATASETS_ROOT = "data/datasets"


def format_violation(violation: Violation) -> str:
    return (
        f"{violation.kind} at {violation.location}: {violation.message} "
        f"(expected {_show(violation.expected)}, actual {_show(violation.actual)})"
    )


def _show(value: str | int | None) -> str:
    return "—" if value is None else repr(value) if isinstance(value, str) else str(value)


def _validate(args: argparse.Namespace) -> int:
    try:
        briefing = load_briefing(Path(args.briefing))
    except (BriefingLoadError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    report = validate(briefing, Path(args.datasets_root) / briefing.name)
    for violation in report.violations:
        print(format_violation(violation))
    print(f"{len(report.violations)} violations")
    return 0 if report.ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="briefings")
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate_parser = subparsers.add_parser("validate", help="check a briefing against its data")
    validate_parser.add_argument("briefing")
    validate_parser.add_argument("--datasets-root", default=DEFAULT_DATASETS_ROOT)
    validate_parser.set_defaults(func=_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
