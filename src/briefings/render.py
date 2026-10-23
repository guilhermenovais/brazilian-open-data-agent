"""Renderers: a briefing as prompt text (011 FR-009, research.md R8).

`BriefingRenderer` has two implementations, chosen once by `renderer_for` from settings
(Engineering Principle 3), so no caller branches on the format:

- `YamlRenderer`: the canonical YAML of `briefings.serialize.to_yaml`, without provenance.
- `MarkdownRenderer`: fixed Portuguese sections, in the order of the hand-written briefing.
  The section titles are presentation, not dataset knowledge; every fact comes from the
  briefing.

Both omit `provenance`: its timestamps and fingerprints tell the agent nothing, and would
change the briefing fingerprint on every regeneration even when the content is identical.
Both are deterministic: two calls give byte-identical text.
"""

from typing import Literal, Protocol

from briefings.schema import AIContext, Briefing, DatasetEntry, Field
from briefings.serialize import to_yaml

RendererName = Literal["yaml", "markdown"]

TITLE = "# Estrutura do dataset: {name}"
SUMMARY = "## Resumo"
FILES = "## Arquivos"
FIELDS = "## Dicionário de campos"
MEASURES = "## Qual medida a pergunta pede"
RELATIONSHIPS = "## Relacionamentos"
COVERAGE = "## Cobertura e limitações"
QUALITY = "## Qualidade dos dados"

_ROLE = {"primary": "principal", "secondary": "secundário"}
_GRANULARITY = {"year": "anual", "month": "mensal", "day": "diária", "timestamp": "data e hora"}
_FIELD_COLUMNS = ["Campo", "Tipo", "Significado", "Unidade", "Sinônimos", "Valores e termos"]


class BriefingRenderer(Protocol):
    def render(self, briefing: Briefing) -> str: ...


class YamlRenderer:
    def render(self, briefing: Briefing) -> str:
        return to_yaml(briefing, include_provenance=False)


class MarkdownRenderer:
    def render(self, briefing: Briefing) -> str:
        sections = [
            TITLE.format(name=briefing.name),
            _summary(briefing),
            _files(briefing),
            _fields(briefing),
            _measures(briefing),
            _relationships(briefing),
            _coverage(briefing),
            _quality(briefing),
        ]
        return "\n\n".join(s for s in sections if s) + "\n"


def renderer_for(name: RendererName) -> BriefingRenderer:
    renderers: dict[str, BriefingRenderer] = {"yaml": YamlRenderer(), "markdown": MarkdownRenderer()}
    return renderers[name]


def _summary(briefing: Briefing) -> str:
    lines = [SUMMARY, "", f"**{briefing.title}**", "", briefing.description]
    context = _context_lines(briefing.ai_context)
    if context:
        lines += ["", *context]
    coverage = briefing.coverage
    lines += ["", f"- Granularidade: {coverage.grain}"]
    if coverage.period is not None:
        period = coverage.period
        lines.append(
            f"- Período: `{period.field}` de {period.min} a {period.max} "
            f"({_GRANULARITY[period.granularity]})"
        )
    if coverage.entities:
        lines.append(f"- Entidades: {', '.join(coverage.entities)}")
    return "\n".join(lines)


def _files(briefing: Briefing) -> str:
    lines = [FILES, ""]
    for dataset in briefing.datasets:
        facts = [_ROLE[dataset.role]]
        if dataset.row_count is not None:
            facts.append(f"{dataset.row_count} linhas")
        if dataset.primary_key:
            facts.append(f"chave primária {_codes(dataset.primary_key)}")
        if dataset.csv is not None:
            csv = dataset.csv
            facts.append(
                f"separador `{csv.delimiter}`, aspas `{csv.quote}`, codificação {csv.encoding}"
            )
        line = f"- `{dataset.source}` (`{dataset.name}`): {'; '.join(facts)}."
        if dataset.same_as is not None:
            line += f" Mesma informação que `{dataset.same_as}`, em outro formato."
        if dataset.description:
            line += f" {dataset.description}"
        lines.append(line)
        lines += [f"  {text}" for text in _context_lines(dataset.ai_context)]
    return "\n".join(lines)


def _fields(briefing: Briefing) -> str:
    blocks: list[str] = []
    for dataset in briefing.datasets:
        title = f"### `{dataset.source}` (`{dataset.name}`)"
        if dataset.same_as is not None and not dataset.fields:
            blocks.append(
                f"{title}\n\nMesmos campos e valores que `{dataset.same_as}`; "
                f"ver o dicionário de `{dataset.same_as}`."
            )
            continue
        rows = [_field_row(field) for field in dataset.fields]
        blocks.append(f"{title}\n\n{_table(_FIELD_COLUMNS, rows)}")
    return f"{FIELDS}\n\n" + "\n\n".join(blocks) if blocks else ""


def _field_row(field: Field) -> list[str]:
    meaning = " ".join(
        text for text in (field.description, field.ai_context and field.ai_context.instructions) if text
    )
    synonyms = ", ".join(field.ai_context.synonyms) if field.ai_context else ""
    values: list[str] = []
    if field.distinct_count is not None:
        values.append(f"{field.distinct_count} valores distintos")
    for stored, terms in field.value_synonyms.items():
        values.append(f"`{stored}`: {', '.join(terms)}")
    if field.ai_context and field.ai_context.examples:
        values.append(f"exemplos: {', '.join(field.ai_context.examples)}")
    return [f"`{field.name}`", field.datatype, meaning, field.unit or "", synonyms, "; ".join(values)]


def _measures(briefing: Briefing) -> str:
    if not briefing.question_terms and not briefing.ambiguities:
        return ""
    lines = [MEASURES]
    if briefing.question_terms:
        rows = [
            [_quoted(term.terms), f"`{term.field}`"]
            for term in briefing.question_terms
        ]
        lines += ["", _table(["Redação na pergunta", "Campo"], rows)]
    if briefing.ambiguities:
        lines += ["", "**Redação ambígua:**", ""]
        lines += [
            f"- {_quoted(ambiguity.terms)}: {ambiguity.note}"
            for ambiguity in briefing.ambiguities
        ]
    return "\n".join(lines)


def _relationships(briefing: Briefing) -> str:
    if not briefing.relationships:
        return ""
    by_name: dict[str, DatasetEntry] = {d.name: d for d in briefing.datasets}
    lines = [RELATIONSHIPS, ""]
    for relationship in briefing.relationships:
        source = by_name.get(relationship.from_)
        target = by_name.get(relationship.to)
        line = (
            f"- `{relationship.from_}`.{_codes(relationship.from_columns)} → "
            f"`{relationship.to}`.{_codes(relationship.to_columns)}"
        )
        if source is not None and target is not None:
            line += f" (`{source.source}` → `{target.source}`)"
        lines.append(line)
        lines += [f"  {text}" for text in _context_lines(relationship.ai_context)]
    return "\n".join(lines)


def _coverage(briefing: Briefing) -> str:
    coverage = briefing.coverage
    if not coverage.answers and not coverage.cannot_answer:
        return ""
    lines = [COVERAGE]
    if coverage.answers:
        lines += ["", "**Consegue responder:**", "", *(f"- {a}" for a in coverage.answers)]
    if coverage.cannot_answer:
        lines += ["", "**Não consegue responder:**", "", *(f"- {a}" for a in coverage.cannot_answer)]
    return "\n".join(lines)


def _quality(briefing: Briefing) -> str:
    if not briefing.quality:
        return ""
    return "\n".join([QUALITY, "", *(f"- {item}" for item in briefing.quality)])


def _context_lines(context: AIContext | None) -> list[str]:
    if context is None:
        return []
    lines: list[str] = []
    if context.instructions:
        lines.append(context.instructions)
    if context.synonyms:
        lines.append(f"Sinônimos: {', '.join(context.synonyms)}.")
    if context.examples:
        lines.append(f"Exemplos de perguntas: {' / '.join(context.examples)}")
    return lines


def _quoted(terms: list[str]) -> str:
    return ", ".join(f'"{term}"' for term in terms)


def _codes(names: list[str]) -> str:
    return ", ".join(f"`{name}`" for name in names)


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    lines += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _cell(text: str) -> str:
    """A table cell: `|` escaped, line breaks as spaces, so a cell never breaks the table."""
    return " ".join(text.replace("|", "\\|").split())
