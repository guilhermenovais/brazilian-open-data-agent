"""Typed exceptions raised across the dataset selector capability boundary.

Raised rather than encoded into a success response model (research.md §8), mirroring
data_access.exceptions.DataAccessError's pattern.
"""

from pathlib import Path


class DatasetSelectorError(Exception):
    """Base class for all dataset selector errors."""


class DatasetNotFoundError(DatasetSelectorError):
    def __init__(self, key: str) -> None:
        self.key = key
        super().__init__(f"Dataset not found: {key!r}")


class BriefingNotFoundError(DatasetSelectorError):
    def __init__(self, key: str) -> None:
        self.key = key
        super().__init__(f"Briefing not found: {key!r}")


class NoBriefingsAvailableError(DatasetSelectorError):
    def __init__(self) -> None:
        super().__init__("No briefings are available")


class BriefingConflictError(DatasetSelectorError):
    """`<key>.md` and `<key>.yaml`/`.yml` are both under one briefings root (011 FR-008).

    Raised instead of picking one of the files: which format a run uses must be a setting,
    never a side effect of what happens to be on disk.
    """

    def __init__(self, key: str, root: Path, paths: list[Path]) -> None:
        self.key = key
        self.root = root
        self.paths = paths
        names = ", ".join(path.name for path in paths)
        super().__init__(f"Conflicting briefings for {key!r} in {str(root)!r}: {names}")
