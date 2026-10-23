"""CLI: `python -m briefing_generator.cli profile|generate <dataset_key>` (011 contracts/generator-cli.md).

`profile` prints the profile JSON, then its fingerprint on the last line. No model call.

`generate` runs profile → semantic calls → merge → validate, then writes:

| Situation                                          | Exit | Files                          | Log result             |
|----------------------------------------------------|------|--------------------------------|------------------------|
| valid briefing (target absent, unreviewed, --force)| 0    | `<out>/<key>.yaml` (+ diff)    | `ok`                   |
| target has `reviewed_by`, no `--force`             | 3    | none, and no model call        | `skipped_reviewed`     |
| violations after the merge                         | 1    | `<out>/<key>.failed.yaml`      | `violations`           |
| output retries exhausted / endpoint unreachable    | 1    | none                           | `model_output_invalid` / `model_unreachable` |
| unknown dataset key / unreadable data              | 2    | none                           | `error`                |

Every flag falls back to its `BRIEFING_GEN_*` env var. Every outcome prints the dropped
items and a summary line, and appends one `GenerationLogEntry` (in a `finally` block, so
failures are logged too). The API key is never printed, logged or written.
"""

import argparse
import difflib
import hashlib
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError
from pydantic_ai.models import Model

from briefing_generator import GENERATOR_VERSION
from briefing_generator.inference import (
    ModelOutputInvalidError,
    ModelUnreachableError,
    build_model,
    generate_semantics,
)
from briefing_generator.log import GenerationLogEntry, JsonlGenerationLogger, ValidationResult
from briefing_generator.prompt_loader import UnknownGenerationPromptError, sections
from briefing_generator.settings import GeneratorSettings
from briefings.cli import format_violation
from briefings.loader import BriefingLoadError, load_briefing
from briefings.merge import merge
from briefings.profile import ProfileError, profile_dataset
from briefings.schema import Provenance
from briefings.serialize import to_yaml
from qa_agent.failures import describe_failure, never_transient, redact

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_ERROR = 2
EXIT_REVIEWED = 3

_SETTING_FLAGS = {
    "model": "model_name",
    "base_url": "base_url",
    "api_key": "api_key",
    "prompt_version": "prompt_version",
    "seed": "seed",
    "temperature": "temperature",
    "max_output_retries": "max_output_retries",
    "output_root": "output_root",
    "datasets_root": "datasets_root",
}


def _settings(args: argparse.Namespace) -> GeneratorSettings:
    """Flags that were given, over `BRIEFING_GEN_*` env vars, over the defaults."""
    given = {setting: getattr(args, flag) for flag, setting in _SETTING_FLAGS.items()
             if getattr(args, flag, None) is not None}
    return GeneratorSettings(**given)


def _profile(args: argparse.Namespace) -> int:
    try:
        profile = profile_dataset(Path(args.datasets_root) / args.dataset_key)
    except ProfileError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(profile.model_dump_json(indent=2))
    print(profile.fingerprint)
    return EXIT_OK


class _Run:
    """The state of one `generate` run, which becomes its log entry."""

    def __init__(self, key: str, settings: GeneratorSettings) -> None:
        self.settings = settings
        self.started_at = datetime.now(timezone.utc)
        self._t0 = time.monotonic()
        self.entry = GenerationLogEntry(
            dataset_key=key, model_name=settings.model_name, base_url=settings.base_url,
            prompt_version=settings.prompt_version, generator_version=GENERATOR_VERSION,
            seed=settings.seed, temperature=settings.temperature, duration_seconds=0.0,
            validation_result="error", started_at=self.started_at,
        )

    def fail(self, result: ValidationResult, exc: BaseException, code: int) -> int:
        self.entry.validation_result = result
        self.entry.error = describe_failure(exc, secrets=[self.settings.api_key], classify=never_transient)
        print(f"Error: {redact(str(exc), [self.settings.api_key])}", file=sys.stderr)
        return code

    def finish(self) -> None:
        entry = self.entry
        entry.duration_seconds = round(time.monotonic() - self._t0, 3)
        entry.model_calls = sum(c.requests for c in entry.calls)
        entry.retries = sum(c.retries for c in entry.calls)
        entry.input_tokens = sum(c.input_tokens for c in entry.calls)
        entry.output_tokens = sum(c.output_tokens for c in entry.calls)
        for dropped in entry.dropped:
            print(f"dropped {dropped.kind} at {dropped.location}: {dropped.reason}")
        print(
            f"{entry.validation_result}: calls={entry.model_calls} retries={entry.retries} "
            f"tokens={entry.input_tokens}+{entry.output_tokens} duration={entry.duration_seconds:.1f}s "
            f"profile={(entry.profile_fingerprint or '-')[:12]} output={(entry.output_fingerprint or '-')[:12]}"
        )
        JsonlGenerationLogger(self.settings.log_path).append(entry)


def _generate(args: argparse.Namespace, model: Model | str | None) -> int:
    try:
        settings = _settings(args)
        sections(settings.prompt_version)
    except (ValidationError, UnknownGenerationPromptError) as exc:
        print(f"Error: {redact(str(exc), [args.api_key])}", file=sys.stderr)
        return EXIT_ERROR
    run = _Run(args.dataset_key, settings)
    try:
        return _pipeline(args, settings, run, model)
    finally:
        run.finish()


def _pipeline(args: argparse.Namespace, settings: GeneratorSettings, run: _Run, model: Model | str | None) -> int:
    key = args.dataset_key
    target = settings.output_root / f"{key}.yaml"
    old_text = target.read_text(encoding="utf-8") if target.exists() else None
    if old_text is not None and not args.force and _reviewed_by(target):
        run.entry.validation_result = "skipped_reviewed"
        print(f"{target} was reviewed by {_reviewed_by(target)!r}; not replaced (use --force).", file=sys.stderr)
        return EXIT_REVIEWED

    dataset_root = settings.datasets_root / key
    try:
        profile = profile_dataset(dataset_root, settings.profiler)
    except ProfileError as exc:
        return run.fail("error", exc, EXIT_ERROR)
    run.entry.profile_fingerprint = profile.fingerprint

    try:
        semantics = generate_semantics(profile, settings, model if model is not None else build_model(settings))
    except ModelOutputInvalidError as exc:
        run.entry.calls = exc.calls
        return run.fail("model_output_invalid", exc, EXIT_FAILED)
    except ModelUnreachableError as exc:
        run.entry.calls = exc.calls
        return run.fail("model_unreachable", exc, EXIT_FAILED)
    run.entry.calls = semantics.calls

    provenance = Provenance(
        generated_by=settings.model_name, generator_version=GENERATOR_VERSION,
        prompt_version=settings.prompt_version, generator_seed=settings.seed,
        profile_fingerprint=profile.fingerprint, profiled_at=run.started_at, reviewed_by=None,
    )
    result = merge(profile, semantics.dataset, semantics.files, dataset_root, provenance)
    run.entry.dropped = result.dropped
    text = to_yaml(result.briefing)
    settings.output_root.mkdir(parents=True, exist_ok=True)

    if not result.report.ok:
        failed = settings.output_root / f"{key}.failed.yaml"
        failed.write_text(text, encoding="utf-8")
        run.entry.validation_result = "violations"
        run.entry.violations = result.report.violations
        run.entry.written_path = _shown(failed)
        run.entry.output_fingerprint = _sha256(text)
        for violation in result.report.violations:
            print(format_violation(violation))
        print(f"{len(result.report.violations)} violations; draft written to {failed}")
        return EXIT_FAILED

    if old_text is not None:
        sys.stdout.writelines(difflib.unified_diff(
            old_text.splitlines(keepends=True), text.splitlines(keepends=True),
            fromfile=f"{target} (old)", tofile=f"{target} (new)",
        ))
    target.write_text(text, encoding="utf-8")
    run.entry.validation_result = "ok"
    run.entry.written_path = _shown(target)
    run.entry.output_fingerprint = _sha256(text)
    print(f"Wrote {target}")
    return EXIT_OK


def _reviewed_by(path: Path) -> str | None:
    """The file's `provenance.reviewed_by`; `None` when unset or the file does not load."""
    try:
        return load_briefing(path).provenance.reviewed_by
    except BriefingLoadError:
        return None


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _shown(path: Path) -> str:
    """`path` relative to the working directory when it lies inside it."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="briefing_generator")
    subparsers = parser.add_subparsers(dest="command", required=True)

    profile_parser = subparsers.add_parser("profile", help="print a dataset's profile (no model call)")
    profile_parser.add_argument("dataset_key")
    profile_parser.add_argument("--datasets-root", default=str(GeneratorSettings.model_fields["datasets_root"].default))

    generate_parser = subparsers.add_parser("generate", help="generate a briefing for a dataset")
    generate_parser.add_argument("dataset_key")
    generate_parser.add_argument("--model")
    generate_parser.add_argument("--base-url")
    generate_parser.add_argument("--api-key")
    generate_parser.add_argument("--prompt-version")
    generate_parser.add_argument("--seed", type=int)
    generate_parser.add_argument("--temperature", type=float)
    generate_parser.add_argument("--max-output-retries", type=int)
    generate_parser.add_argument("--output-root")
    generate_parser.add_argument("--datasets-root")
    generate_parser.add_argument("--force", action="store_true")
    return parser


def main(argv: list[str] | None = None, *, model: Model | str | None = None) -> int:
    """`model` replaces the configured model (a test seam for a scripted `FunctionModel`)."""
    args = build_parser().parse_args(argv)
    if args.command == "profile":
        return _profile(args)
    return _generate(args, model)


if __name__ == "__main__":
    raise SystemExit(main())
