"""Versioned generation prompts: `prompts/generate_v<N>.md` (Engineering Principle 8).

As `qa_agent.prompt_loader`: versions are discovered from the file names, and a new wording
is a new file, never an edit. Each file has two sections, after the fixed markers
`<!-- dataset -->` (the dataset-level call: `{profile}`, `{hints}`) and `<!-- file -->`
(one call per data file or field group: `{profile}`, `{hints}`, `{samples}`).
"""

import re
from pathlib import Path

_PROMPTS_DIR = Path(__file__).parent / "prompts"
_VERSION_FILE = re.compile(r"(generate_v(\d+))\.md")
DATASET_MARKER = "<!-- dataset -->"
FILE_MARKER = "<!-- file -->"


class UnknownGenerationPromptError(Exception):
    def __init__(self, version: str, available: list[str]) -> None:
        self.version = version
        self.available = available
        super().__init__(f"Unknown generation prompt version {version!r}; available: {available}")


def available_versions() -> list[str]:
    """The version names found in `prompts/`, ordered by number."""
    found: list[tuple[int, str]] = []
    for path in _PROMPTS_DIR.iterdir():
        match = _VERSION_FILE.fullmatch(path.name)
        if match is not None:
            found.append((int(match.group(2)), match.group(1)))
    return [name for _, name in sorted(found)]


def sections(version: str) -> tuple[str, str]:
    """The (dataset, file) templates of `version`."""
    available = available_versions()
    if version not in available:
        raise UnknownGenerationPromptError(version, available)
    text = (_PROMPTS_DIR / f"{version}.md").read_text(encoding="utf-8")
    before_file, file_part = text.split(FILE_MARKER, 1)
    dataset_part = before_file.split(DATASET_MARKER, 1)[1]
    return dataset_part.strip(), file_part.strip()


def render_dataset(version: str, profile_json: str, hints: str) -> str:
    return sections(version)[0].format(profile=profile_json, hints=hints)


def render_file(version: str, profile_json: str, hints: str, samples: str) -> str:
    return sections(version)[1].format(profile=profile_json, hints=hints, samples=samples)
