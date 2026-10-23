"""Versioned generation prompts (011 contracts/generator-cli.md "Prompt file")."""

import pytest

from briefing_generator.prompt_loader import (
    UnknownGenerationPromptError,
    available_versions,
    render_dataset,
    render_file,
    sections,
)


def test_versions_are_discovered_from_file_names() -> None:
    assert "generate_v1" in available_versions()


def test_unknown_version_lists_the_known_ones() -> None:
    with pytest.raises(UnknownGenerationPromptError) as info:
        sections("generate_v99")
    assert "generate_v1" in info.value.available


def test_the_file_splits_into_dataset_and_file_sections() -> None:
    dataset, file = sections("generate_v1")
    assert "{profile}" in dataset and "{hints}" in dataset and "{samples}" not in dataset
    assert "{profile}" in file and "{hints}" in file and "{samples}" in file
    assert "<!--" not in dataset and "<!--" not in file


def test_rendering_fills_the_placeholders() -> None:
    dataset = render_dataset("generate_v1", '{"dataset":"x"}', "HINT")
    file = render_file("generate_v1", '{"name":"f"}', "HINT", '[{"a":"1"}]')
    assert '{"dataset":"x"}' in dataset and "HINT" in dataset
    assert '{"name":"f"}' in file and '[{"a":"1"}]' in file and "HINT" in file
    assert "{profile}" not in dataset + file


def test_hints_block_is_labelled_as_source_text_that_may_be_wrong() -> None:
    dataset, file = sections("generate_v1")
    for section in (dataset, file):
        assert "## Textos de origem (podem estar errados)" in section
        assert "texto de origem que pode estar errado" in section
