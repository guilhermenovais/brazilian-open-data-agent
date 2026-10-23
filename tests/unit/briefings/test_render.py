"""The two briefing renderers (011 FR-009, research.md R8). Golden files make the prompt text
reviewable: regenerating them is an explicit, reviewed step, so on mismatch the test prints
the diff and fails."""

import difflib
from pathlib import Path

import pytest
import yaml

from briefings.loader import load_briefing
from briefings.render import MarkdownRenderer, YamlRenderer, renderer_for
from briefings.schema import Briefing

REPO_ROOT = Path(__file__).parent.parent.parent.parent
AEB = REPO_ROOT / "data" / "briefings" / "orcamentos-aeb-csv.yaml"
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "briefings"
GOLDEN = FIXTURES / "golden"

SECTION_ORDER = [
    "# Estrutura do dataset: orcamentos-aeb-csv",
    "## Resumo",
    "## Arquivos",
    "## Dicionário de campos",
    "## Qual medida a pergunta pede",
    "## Relacionamentos",
    "## Cobertura e limitações",
    "## Qualidade dos dados",
]


def _assert_golden(rendered: str, golden: Path) -> None:
    expected = golden.read_text(encoding="utf-8")
    if rendered != expected:
        diff = "".join(
            difflib.unified_diff(
                expected.splitlines(keepends=True), rendered.splitlines(keepends=True),
                fromfile=str(golden), tofile="rendered",
            )
        )
        pytest.fail(f"rendering differs from {golden.name}:\n{diff}")


@pytest.mark.parametrize(
    ("renderer", "golden"),
    [(YamlRenderer(), "orcamentos-aeb-csv.yaml.txt"), (MarkdownRenderer(), "orcamentos-aeb-csv.md.txt")],
    ids=["yaml", "markdown"],
)
def test_aeb_rendering_matches_golden(renderer, golden: str) -> None:
    _assert_golden(renderer.render(load_briefing(AEB)), GOLDEN / golden)


@pytest.mark.parametrize("name", ["yaml", "markdown"])
def test_renderings_omit_provenance(name: str) -> None:
    briefing = load_briefing(AEB)
    briefing.provenance.profile_fingerprint = "f" * 64
    text = renderer_for(name).render(briefing)  # type: ignore[arg-type]
    assert "provenance" not in text
    assert "profiled_at" not in text
    assert "reviewed_by" not in text and "guilhermenovais" not in text
    assert "f" * 64 not in text


@pytest.mark.parametrize("name", ["yaml", "markdown"])
def test_two_calls_are_byte_identical(name: str) -> None:
    renderer = renderer_for(name)  # type: ignore[arg-type]
    assert renderer.render(load_briefing(AEB)) == renderer.render(load_briefing(AEB))


def test_yaml_rendering_loads_back_to_the_same_content() -> None:
    briefing = load_briefing(AEB)
    data = yaml.safe_load(YamlRenderer().render(briefing))
    assert Briefing.model_validate({**data, "provenance": {"generated_by": "manual", "reviewed_by": "guilhermenovais"}}) == briefing


def test_markdown_sections_appear_in_contract_order() -> None:
    text = MarkdownRenderer().render(load_briefing(AEB))
    positions = [text.index(f"{title}\n") for title in SECTION_ORDER]
    assert positions == sorted(positions)


def test_empty_sections_are_omitted() -> None:
    text = MarkdownRenderer().render(load_briefing(FIXTURES / "briefings" / "single_file.yaml"))
    assert "## Relacionamentos" not in text
    assert "## Qualidade dos dados" not in text
    assert "## Dicionário de campos" in text


def test_same_as_dataset_is_one_line_naming_its_target() -> None:
    text = MarkdownRenderer().render(load_briefing(FIXTURES / "briefings" / "mini.yaml"))
    section = text.split("### `normalizados/fatos.csv` (`fatos`)\n\n", 1)[1].split("\n\n", 1)[0]
    assert section == "Mesmos campos e valores que `geral`; ver o dicionário de `geral`."


def test_table_cells_escape_pipes_and_newlines() -> None:
    briefing = load_briefing(FIXTURES / "briefings" / "mini.yaml")
    briefing.datasets[0].fields[0].description = "um | dois\ntrês"
    text = MarkdownRenderer().render(briefing)
    row = next(line for line in text.splitlines() if line.startswith("| `id_fato`"))
    assert "um \\| dois três" in row
    assert row.count(" | ") == 5
