"""StructuredBriefingSource: YAML briefings, loaded, validated and rendered (011 FR-007)."""

import shutil
from pathlib import Path

import pytest

from briefings.loader import BriefingSchemaError, load_briefing
from briefings.render import MarkdownRenderer, YamlRenderer
from dataset_selector.briefing import StructuredBriefingSource
from dataset_selector.exceptions import BriefingNotFoundError

FIXTURES = Path(__file__).parent.parent.parent / "fixtures" / "briefings" / "briefings"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    shutil.copy(FIXTURES / "mini.yaml", tmp_path / "mini.yaml")
    shutil.copy(FIXTURES / "single_file.yaml", tmp_path / "single_file.yml")
    (tmp_path / "notes.md").write_text("# not a structured briefing\n")
    shutil.copy(FIXTURES / "mini.yaml", tmp_path / "draft.failed.yaml")
    return tmp_path


def test_list_keys_returns_yaml_and_yml_stems_without_failed_drafts(root: Path) -> None:
    assert StructuredBriefingSource(root, YamlRenderer()).list_keys() == ["mini", "single_file"]


@pytest.mark.parametrize("renderer", [YamlRenderer(), MarkdownRenderer()], ids=["yaml", "markdown"])
def test_get_returns_the_rendered_briefing(root: Path, renderer) -> None:
    source = StructuredBriefingSource(root, renderer)
    assert source.get("mini") == renderer.render(load_briefing(root / "mini.yaml"))
    assert source.get("single_file") == renderer.render(load_briefing(root / "single_file.yml"))


def test_missing_key_raises_briefing_not_found(root: Path) -> None:
    with pytest.raises(BriefingNotFoundError):
        StructuredBriefingSource(root, YamlRenderer()).get("absent")


def test_schema_error_raises_with_file_and_path(root: Path) -> None:
    (root / "mini.yaml").write_text(
        (root / "mini.yaml").read_text(encoding="utf-8").replace("datatype: Decimal", "datatype: Money", 1),
        encoding="utf-8",
    )
    with pytest.raises(BriefingSchemaError) as info:
        StructuredBriefingSource(root, YamlRenderer()).get("mini")
    assert info.value.file == root / "mini.yaml"
    assert any(path.endswith(".datatype") for path, _ in info.value.errors)


def test_a_failed_draft_alone_is_never_loadable(tmp_path: Path) -> None:
    shutil.copy(FIXTURES / "mini.yaml", tmp_path / "mini.failed.yaml")
    source = StructuredBriefingSource(tmp_path, YamlRenderer())
    assert source.list_keys() == []
    for key in ("mini", "mini.failed"):
        with pytest.raises(BriefingNotFoundError):
            source.get(key)


def test_missing_root_lists_nothing(tmp_path: Path) -> None:
    assert StructuredBriefingSource(tmp_path / "absent", YamlRenderer()).list_keys() == []
