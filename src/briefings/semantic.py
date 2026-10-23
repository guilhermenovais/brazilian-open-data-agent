"""The model's output: the semantic part of a briefing, and nothing else (011 data-model §4, R9).

These are the `output_type`s of the generator's structured-output calls. No field here holds
a profiled value: counts, types, ranges, file names and keys are computed by
`briefings.profile` and set by `briefings.merge`, never taken from the model (FR-020,
SC-008; checked by tests/unit/briefings/test_schema_classification.py). Names that appear
here (`dataset`, `name`, `anomaly_id`, `period_field`, `question_terms[].field`, the keys of
`roles` and `relationship_notes`) are *references* to profiled things, re-checked by the merge.

The `description`s are in Portuguese because the model reads them in the JSON schema.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from briefings.schema import AIContext, Ambiguity, QuestionTerm

_FORBID = ConfigDict(extra="forbid")


class QualityNote(BaseModel):
    model_config = _FORBID

    anomaly_id: str = Field(description="O id de uma anomalia listada no perfil (campo `anomalies`).")
    note: str = Field(
        min_length=1,
        description="Interpretação curta da anomalia. Não repita os números: o fato já é escrito pelo código.",
    )


class FieldSemantics(BaseModel):
    model_config = _FORBID

    name: str = Field(description="Nome exato de uma coluna do arquivo, como no perfil.")
    description: str | None = Field(default=None, description="O que a coluna significa, em português.")
    unit: str | None = Field(default=None, description="Unidade dos valores (ex.: reais, valores nominais), se houver.")
    synonyms: list[str] = Field(
        default=[],
        description="Palavras que um cidadão usaria para esta coluna: siglas, termos do dia a dia, terminologia oficial.",
    )
    instructions: str | None = Field(default=None, description="Como usar a coluna ao responder perguntas.")
    examples: list[str] = Field(default=[], description="Perguntas de exemplo que usam esta coluna.")
    value_synonyms: dict[str, list[str]] = Field(
        default={},
        description=(
            "Valor armazenado (copiado exatamente da lista `values` do perfil) → palavras que um "
            "cidadão usaria para ele (siglas, nomes antigos)."
        ),
    )


class FileSemantics(BaseModel):
    model_config = _FORBID

    dataset: str = Field(description="O nome (`name`) do arquivo no perfil.")
    description: str | None = Field(default=None, description="O que o arquivo contém, em português.")
    ai_context: str | None = Field(default=None, description="Quando usar este arquivo ao responder perguntas.")
    fields: list[FieldSemantics] = Field(default=[], description="Uma entrada por coluna descrita.")


class DatasetLevelSemantics(BaseModel):
    model_config = _FORBID

    title: str = Field(min_length=1, description="Título curto do dataset, em português.")
    description: str = Field(min_length=1, description="O que o dataset contém e o que não contém.")
    ai_context: AIContext | None = Field(
        default=None, description="Instruções gerais, sinônimos do dataset e perguntas de exemplo."
    )
    grain: str = Field(min_length=1, description="O que uma linha representa.")
    entities: list[str] = Field(
        default=[], description="Entidades cobertas, copiadas exatamente de valores armazenados do perfil."
    )
    answers: list[str] = Field(default=[], description="Tipos de pergunta que o dataset consegue responder.")
    cannot_answer: list[str] = Field(default=[], description="Tipos de pergunta que o dataset não consegue responder.")
    period_field: str | None = Field(
        default=None, description="A coluna de tempo, escolhida entre as colunas com `temporal: true` no perfil."
    )
    roles: dict[str, Literal["primary", "secondary"]] = Field(
        default={},
        description="Nome do arquivo → `primary` (o arquivo a usar por padrão; no máximo um) ou `secondary`.",
    )
    relationship_notes: dict[str, str] = Field(
        default={}, description="Nome de um relacionamento do perfil → observação sobre como usá-lo."
    )
    question_terms: list[QuestionTerm] = Field(
        default=[], description="Palavras de uma pergunta → a coluna numérica (medida) que elas pedem."
    )
    ambiguities: list[Ambiguity] = Field(
        default=[], description="Palavras com mais de uma leitura e como tratá-las, em vez de adivinhar."
    )
    quality_notes: list[QualityNote] = Field(default=[], description="Interpretações de anomalias do perfil.")
