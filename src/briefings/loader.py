"""load_briefing: the only way a YAML briefing enters the program (Engineering Principle 5).

A file that cannot be read as a schema-valid briefing raises, naming the file and every
offending path at once (FR-006): YAML syntax errors as `line:col`, schema errors as the
pydantic location joined as `datasets[0].fields[3].datatype`. Whether the briefing is
*true* of its data is a separate question, answered by `briefings.validator.validate`.

The errors are raised `from None`: the parser's own exception is fully described by
`errors`, and the agent records the root of an exception chain as the failure type, which
must be `BriefingSchemaError` (011 contracts/briefing-sources-and-rendering.md).
"""

from pathlib import Path

import yaml
from pydantic import ValidationError

from briefings.schema import Briefing

KNOWN_VERSIONS: list[str] = ["1"]


class BriefingLoadError(Exception):
    """Base class of the errors `load_briefing` raises."""


class BriefingSchemaError(BriefingLoadError):
    """The file is not valid YAML, or not a valid briefing. `errors` is `[(path, message)]`."""

    def __init__(self, file: Path, errors: list[tuple[str, str]]) -> None:
        self.file = file
        self.errors = errors
        lines = "\n".join(f"  {path}: {message}" for path, message in errors)
        super().__init__(f"{file}: invalid briefing ({len(errors)} error(s))\n{lines}")


class UnknownSchemaVersionError(BriefingLoadError):
    def __init__(self, file: Path, version: str, known: list[str]) -> None:
        self.file = file
        self.version = version
        self.known = known
        super().__init__(f"{file}: unknown briefing schema version {version!r} (known: {known})")


def load_briefing(path: Path) -> Briefing:
    """Reads and schema-validates `path`. Raises `BriefingSchemaError` or
    `UnknownSchemaVersionError`; never returns a partially valid briefing."""
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise BriefingSchemaError(path, [(_yaml_position(exc), _yaml_message(exc))]) from None

    if not isinstance(data, dict):
        raise BriefingSchemaError(path, [("<root>", "the file must hold a mapping")])
    version = data.get("version")
    if isinstance(version, str) and version not in KNOWN_VERSIONS:
        raise UnknownSchemaVersionError(path, version, KNOWN_VERSIONS)

    try:
        briefing = Briefing.model_validate(data)
    except ValidationError as exc:
        raise BriefingSchemaError(
            path, [(_join_loc(err["loc"]), err["msg"]) for err in exc.errors()]
        ) from None

    if briefing.name != path.stem:
        raise BriefingSchemaError(
            path, [("name", f"must equal the file stem {path.stem!r}, found {briefing.name!r}")]
        )
    return briefing


def _join_loc(loc: tuple[int | str, ...]) -> str:
    """`("datasets", 0, "fields", 3, "datatype")` → `datasets[0].fields[3].datatype`."""
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else part
    return out or "<root>"


def _yaml_position(exc: yaml.YAMLError) -> str:
    mark = getattr(exc, "problem_mark", None)
    if mark is None:
        return "<yaml>"
    return f"{mark.line + 1}:{mark.column + 1}"


def _yaml_message(exc: yaml.YAMLError) -> str:
    problem = getattr(exc, "problem", None)
    return f"YAML syntax error: {problem}" if problem else f"YAML syntax error: {exc}"
