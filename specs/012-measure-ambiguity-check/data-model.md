# Data Model: Ambiguity Check Before Answering

**Feature**: `012-measure-ambiguity-check` · See [research.md](./research.md) for the
reasons behind each shape.

All new fields on stored models are optional with a default, so every record written
before this feature loads unchanged (SC-008).

## New models (`qa_agent/models.py`)

### `CheckDecision`

`Literal["ask_subject", "ask_measure", "ask_entity", "answer", "check_failed"]`. These are
FR-010's five decisions, in the order the rule tries them; `check_failed` is outside that
order.

### `MeasureReading`

The measure call's validated output. The field names are fixed in code. The descriptions
come from the check prompt file (R3).

| Field | Type | Read by the rule? |
|---|---|---|
| `termos_de_medida` | `list[str]` | yes: the measure words found |
| `assunto_na_mensagem` | `bool` | no, recorded only |
| `contexto_suficiente` | `bool` | yes: rule 1 |
| `medida` | `Literal["indicada", "herdada", "ambigua", "nao_se_aplica"]` | no, recorded only (the model's own label, 11/13 reliable) |

### `ReferenceReading`

| Field | Type |
|---|---|
| `mencoes` | `list[str]`: the references, copied as written |

### `ReferenceResolution`

How one reference was resolved (FR-016).

| Field | Type | Meaning |
|---|---|---|
| `reference` | `str` | as extracted |
| `kind` | `Literal["not_literal", "bare", "indefinite", "exact", "matches"]` | see below |
| `match_count` | `int \| None` | distinct names matched; set only for `matches` |
| `fields` | `list[str]` | checked fields with ≥ 1 match (`matches`), or whose nouns appear (`indefinite`); else `[]` |

The values of `kind`:
- `not_literal`: not in the current message, so it is ignored.
- `bare`: no content word and no leading indefinite ("qual ação", "nesse programa").
- `indefinite`: no content word, and the first word is an indefinite article.
- `exact`: equals a name in the counted rows.
- `matches`: `match_count` distinct names contain it.

Derived properties:
- `identified`: `kind == "exact"`, or `matches` with `match_count == 1`;
- `several`: `matches` with `match_count > 1`.

### `AmbiguityCheckResult`

One per checked turn (FR-010).

| Field | Type | Notes |
|---|---|---|
| `decision` | `CheckDecision` | |
| `measure_reading` | `MeasureReading \| None` | `None` only if the measure call failed |
| `counted_measure_words` | `list[str]` | normalized; those literally in the message (FR-004) |
| `references` | `list[ReferenceResolution] \| None` | `None` when the reference call did not run (rule 1 or 2 decided, no checked fields, or failure) |
| `failure` | `FailureDetail \| None` | set only with `check_failed` |

The context flag is `measure_reading.contexto_suficiente`, so it isn't stored twice.

## Changed models

### `qa_agent.models`

- `QuestionAnsweringResult.ambiguity: AmbiguityCheckResult | None = None`.
- `AgentRunLogEntry.ambiguity: AmbiguityCheckResult | None = None`. It is `None` when the
  check is off, when dataset selection failed, and on pre-012 lines.
- `AgentRunLogEntry.prompt_version: str | None = None`. It is set on both paths from 012
  on, and `None` on older lines. `ConversationLogContext.prompt_version` is unchanged and
  still set.

### `qa_agent.settings.AgentSettings`

| Field | Change |
|---|---|
| `prompt_version` | default `"v4"`; env `QA_AGENT_PROMPT_VERSION` or `QA_AGENT_CONVERSATION_PROMPT_VERSION` (AliasChoices, first wins) |
| `conversation_prompt_version` | **removed** |
| `ambiguity_check` | **new**, `AmbiguityCheckConfig`, `default_factory=AmbiguityCheckConfig` |

### `AmbiguityCheckConfig` (`qa_agent/ambiguity.py`, frozen)

| Field | Type | Default | Validation |
|---|---|---|---|
| `enabled` | `bool` | `True` | |
| `rule` | `Literal["v3", "v4"]` | `"v4"` | A stored config without it loads as `"v3"` (it predates v4) |
| `prompts` | `str` | `"v1"` | `ambiguity_resources/check_prompts_<name>.json` exists |
| `words` | `str` | `"pt_v1"` | `ambiguity_resources/words_<name>.json` exists |

### `data_access.text_matching.TextMatchingConfig`

- `join_hyphens: bool = True` (FR-017).

### `testset_runner.models`

- `QuestionResult.ambiguity: AmbiguityCheckResult | None = None`.
- `TestRun.ambiguity_check: AmbiguityCheckConfig | None = None`. `None` means a pre-012
  run, and the check was off.
- `TestRun.text_matching`: a before-validator fills `join_hyphens: false` when a stored
  dict lacks it.
- `TargetConfiguration.prompt_version`: unchanged shape. New standalone runs record
  `"v4"` by default.
- `RunComparison.ambiguity_check_a/_b: AmbiguityCheckConfig | None = None`. These are for
  information only and never affect transitions.

### `testset_runner.conversation_models`

- `TurnResult.ambiguity: AmbiguityCheckResult | None = None`.
- `ConversationRun.ambiguity_check: AmbiguityCheckConfig | None = None`.
- `ConversationRun.text_matching`: the same before-validator as `TestRun`.

## Resource files

### Dataset vocabulary: `data/briefings/<key>.ambiguity.json` → `CheckVocabulary`

```json
{
  "measure_section_heading": "Qual medida a pergunta pede",
  "ambiguous_wordings": ["orçamento", "valor do orçamento", "recursos"],
  "measure_names": ["valor autorizado (dotação)", "valor empenhado", "valor liquidado", "valor pago"],
  "measure_wordings": ["gasto", "gastou", "pago", "pagamento", "desembolso", "orçamento previsto",
                       "dotação", "autorizado", "empenhado", "empenho", "liquidado", "liquidação"],
  "names_source": "dados_gerais/tb_geral.csv",
  "period_field": "data_ano",
  "entity_fields": [
    {"field": "nome_acao", "label": "ação",
     "nouns": ["ação", "ações", "atividade", "projeto", "iniciativa"]},
    {"field": "nome_programa", "label": "programa",
     "nouns": ["programa", "programas"]}
  ],
  "prompt_slots": {
    "longest_wording_example": "\"orçamento previsto\" e não só \"orçamento\"",
    "subject_parts": "de qual órgão, ação ou programa e de qual período",
    "domain_summary": "execução orçamentária organizada em ações e programas",
    "reference_scope": "a uma ação ou a um programa",
    "reference_examples": "\"uma ação\" ou \"aquela do satélite\"",
    "reference_exclusions": "órgãos (AEB, MCTIC), anos nem medidas"
  }
}
```

Validation (pydantic, `extra="forbid"`):
- `measure_names` has at least 2 items when `ambiguous_wordings` is non-empty.
- `entity_fields` may be empty. Then the reference call never runs and `ask_entity` is
  never decided.
- `names_source` and `period_field` are required only when `entity_fields` is non-empty.
- `prompt_slots` must provide every slot that the selected check prompt file uses. This
  is checked when the check renders, and a missing slot is a `check_failed`.

The nouns are the union the frozen rule used: `ação`, `ações`, `programa`, `programas`,
`atividade`, `projeto`, `iniciativa`. "ação"'s nouns come from the briefing's synonyms
column. The plural is added because people write it.

Derived on load (not stored): the normalized ambiguous wordings, and the normalized noun
union.

### Word file: `src/qa_agent/ambiguity_resources/words_pt_v1.json` → `CheckWords`

```json
{
  "indefinite": ["uma", "um", "alguma", "algum"],
  "demonstrative": ["aquela", "aquele", "essa", "esse", "nessa", "nesse", "naquela",
                    "naquele", "dessa", "desse", "daquela", "daquele", "esta", "este"],
  "list_joiner": {"separator": ", ", "last": " ou "},
  "replies": {
    "ask_subject": "Não ficou claro a que sua pergunta se refere. Pode reformulá-la com mais detalhes?",
    "ask_measure": "Sua pergunta pode se referir a valores diferentes: {measures}. Qual deles você quer saber?",
    "ask_entity": "Não ficou claro a qual {labels} você se refere. Pode informar o nome?"
  }
}
```

The word lists are exactly frozen `INDEF` and `DEMONST`.

### Check prompt file: `src/qa_agent/ambiguity_resources/check_prompts_v1.json` → `CheckPrompts`

```json
{
  "measure": {
    "tool_name": "classificar",
    "tool_description": "Classificação da pergunta",
    "system": "Você classifica perguntas sobre uma base de dados. Não responda à pergunta. Use a descrição abaixo para decidir qual medida de valor a pergunta pede.\n\n{measure_section}",
    "fields": {
      "termos_de_medida": "As palavras da MENSAGEM ATUAL (não das anteriores) que aparecem na tabela de redações acima, copiadas como estão, incluindo a expressão mais longa que corresponder (por exemplo, {longest_wording_example}). Lista vazia se não houver nenhuma.",
      "assunto_na_mensagem": "true se a mensagem atual diz sozinha {subject_parts} ela fala.",
      "contexto_suficiente": "<frozen text, no slot>",
      "medida": "<frozen text, no slot>"
    }
  },
  "reference": {
    "tool_name": "extrair",
    "tool_description": "Referências da mensagem",
    "system": "Você analisa perguntas sobre uma base de dados de {domain_summary}. Não responda à pergunta. Copie da mensagem atual os trechos que se referem {reference_scope}.",
    "fields": {
      "mencoes": "Os trechos da MENSAGEM ATUAL (não das anteriores) que se referem {reference_scope}, copiados como estão, inclusive referências vagas como {reference_examples}. Não inclua {reference_exclusions}. Lista vazia se não houver nenhum."
    }
  }
}
```

`<frozen text>` means the string is copied verbatim from `frozen_rule_v2.py`.

Slot substitution replaces each literal `{name}` with its value. It is not `str.format`,
so a brace in the briefing or a slot value is safe.

`{measure_section}` is the briefing text after the line `## <measure_section_heading>` up
to the next `\n## `, exactly as the frozen regex cut it. If the heading is missing, the
result is `check_failed`.

## State: one turn through the check

```text
select_dataset ──fail──▶ finalize(none, errored)                      [ambiguity = None]
      │
  check off? ──yes──▶ _answer_with_selection                          [ambiguity = None]
      │ no
  load vocabulary + words + prompts, cut section ──fail──▶ check_failed ─▶ agent
      │
  measure call ──fail──▶ check_failed ─▶ agent
      │
  ¬contexto_suficiente ─▶ ask_subject ─▶ templated reply (needs_clarification, no steps)
  counted words ≠ ∅ and all ambiguous ─▶ ask_measure ─▶ templated reply
      │
  no entity fields ─▶ answer ─▶ agent
  reference call ──fail──▶ check_failed ─▶ agent
  read names source ──fail──▶ check_failed ─▶ agent
  any indefinite, or (any several and none identified) ─▶ ask_entity ─▶ templated reply
      │
  answer ─▶ _answer_with_selection
```

A templated reply is finalized with `outcome="needs_clarification"`, `steps=[]`,
`errored=False` and the briefing fingerprint. It writes one usage-log line, like any
other turn.

## Test-set edits (FR-015)

File: `data/testsets/conversations/orcamentos-aeb-csv-conversations.json`.

| Conversation | Turn | Before | After |
|---|---|---|---|
| `clarification-01` | 1 "Me fale sobre o orçamento." | `expected_outcome: "none"`, `scored: false` | `expected_outcome: "needs_clarification"` (`scored` removed) |
| `clarification-ignored-01` | 1 "Me fale sobre o orçamento." | `scored: false` | `expected_outcome: "needs_clarification"` (`scored` removed) |
| `clarification-insufficient-01` | 1 "Quero saber quanto foi gasto em uma ação." | `scored: false` | `expected_outcome: "needs_clarification"` (`scored` removed) |
| `clarification-insufficient-01` | 2 "aquela do satélite" | `expected_outcome: "needs_clarification"` | unchanged (its text already reads as the reply to a clarification) |
| `clarification-02` | 1 | unscored | unchanged |

The descriptions of `clarification-01`, `clarification-ignored-01` and
`clarification-insufficient-01` are rewritten to state the expected clarification. No
other conversation or expectation changes. The content hash changes, which is why the
acceptance pair uses new runs.

`data/testsets/orcamentos-aeb-csv.json` and `orcamentos-aeb-csv-10.json` don't change.
