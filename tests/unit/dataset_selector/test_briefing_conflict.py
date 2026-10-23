"""A Markdown and a YAML briefing for one key under one root is an error for both sources,
never a silent preference (011 FR-008, US2-3)."""

import shutil
from pathlib import Path

import pytest

from briefings.render import YamlRenderer
from dataset_selector.briefing import FileBriefingSource, StructuredBriefingSource
from dataset_selector.exceptions import BriefingConflictError

REPO_ROOT = Path(__file__).parent.parent.parent.parent
KEY = "orcamentos-aeb-csv"
MARKDOWN = REPO_ROOT / "data" / "briefings_markdown" / f"{KEY}.md"
YAML = REPO_ROOT / "data" / "briefings" / f"{KEY}.yaml"


@pytest.fixture(params=[".yaml", ".yml"])
def conflicting_root(request, tmp_path: Path) -> Path:
    shutil.copy(MARKDOWN, tmp_path / f"{KEY}.md")
    shutil.copy(YAML, tmp_path / f"{KEY}{request.param}")
    return tmp_path


@pytest.mark.parametrize(
    "make_source",
    [FileBriefingSource, lambda root: StructuredBriefingSource(root, YamlRenderer())],
    ids=["markdown_source", "structured_source"],
)
def test_both_sources_refuse_a_conflicting_root(conflicting_root: Path, make_source) -> None:
    with pytest.raises(BriefingConflictError) as info:
        make_source(conflicting_root).get(KEY)
    assert info.value.key == KEY
    assert info.value.root == conflicting_root
    assert {p.suffix for p in info.value.paths} >= {".md"}
    assert len(info.value.paths) == 2


def test_markdown_only_root_behaves_as_before(tmp_path: Path) -> None:
    shutil.copy(MARKDOWN, tmp_path / f"{KEY}.md")
    source = FileBriefingSource(tmp_path)
    assert source.list_keys() == [KEY]
    assert source.get(KEY) == MARKDOWN.read_text()


def test_each_source_lists_only_its_own_extension(conflicting_root: Path) -> None:
    assert FileBriefingSource(conflicting_root).list_keys() == [KEY]
    assert StructuredBriefingSource(conflicting_root, YamlRenderer()).list_keys() == [KEY]
