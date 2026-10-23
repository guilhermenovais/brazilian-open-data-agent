"""BriefingSource: reads briefing content and enumerates keys (research.md §5).

Two implementations of one protocol (011 research.md R4), chosen once from settings by
`qa_agent.answerer`:

- `FileBriefingSource`: hand-written Markdown, `<root>/<key>.md`, returned verbatim.
- `StructuredBriefingSource`: `<root>/<key>.yaml` (or `.yml`), loaded and schema-validated
  by `briefings.load_briefing`, then rendered to prompt text by a `BriefingRenderer`.
  Failed generator drafts (`<key>.failed.yaml`) are never listed nor loadable.

Both refuse a root holding a Markdown and a YAML briefing for the same key
(`BriefingConflictError`) rather than silently preferring one (011 FR-008).
"""

from pathlib import Path
from typing import Protocol

from briefings.loader import load_briefing
from briefings.render import BriefingRenderer
from dataset_selector.exceptions import BriefingConflictError, BriefingNotFoundError

_STRUCTURED_SUFFIXES = (".yaml", ".yml")
_FAILED_MARKER = "failed"


class BriefingSource(Protocol):
    def list_keys(self) -> list[str]: ...

    def get(self, key: str) -> str: ...


def _check_conflict(root: Path, key: str) -> None:
    """Raises `BriefingConflictError` if more than one briefing file exists for `key`."""
    paths = [root / f"{key}{suffix}" for suffix in (".md", *_STRUCTURED_SUFFIXES)]
    existing = [path for path in paths if path.exists()]
    if len(existing) > 1:
        raise BriefingConflictError(key, root, existing)


class FileBriefingSource:
    def __init__(self, briefings_root: str | Path) -> None:
        self._root = Path(briefings_root)

    def list_keys(self) -> list[str]:
        return sorted(path.stem for path in self._root.glob("*.md"))

    def get(self, key: str) -> str:
        _check_conflict(self._root, key)
        path = self._root / f"{key}.md"
        if not path.exists():
            raise BriefingNotFoundError(key)
        return path.read_text()


class StructuredBriefingSource:
    def __init__(self, briefings_root: str | Path, renderer: BriefingRenderer) -> None:
        self._root = Path(briefings_root)
        self._renderer = renderer

    def list_keys(self) -> list[str]:
        return sorted(
            path.stem
            for path in self._root.iterdir()
            if path.suffix in _STRUCTURED_SUFFIXES and not _is_failed_draft(path.name)
        ) if self._root.is_dir() else []

    def get(self, key: str) -> str:
        """The rendered briefing. Raises `BriefingConflictError`, `BriefingNotFoundError`, or
        `briefings.BriefingSchemaError` / `UnknownSchemaVersionError` for an invalid file."""
        if _is_failed_draft(f"{key}.yaml"):
            raise BriefingNotFoundError(key)
        _check_conflict(self._root, key)
        for suffix in _STRUCTURED_SUFFIXES:
            path = self._root / f"{key}{suffix}"
            if path.exists():
                return self._renderer.render(load_briefing(path))
        raise BriefingNotFoundError(key)


def _is_failed_draft(file_name: str) -> bool:
    """`<key>.failed.yaml`: a generator draft that did not validate (011 FR-026)."""
    return _FAILED_MARKER in file_name.split(".")[1:-1]
