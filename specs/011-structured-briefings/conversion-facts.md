# Conversion facts: `orcamentos-aeb-csv.md` → `orcamentos-aeb-csv.yaml`

**Feature**: 011-structured-briefings | **Covers**: SC-001, FR-012, research.md R12

Every sentence, table row and list item of `data/briefings_markdown/orcamentos-aeb-csv.md`, with
the location in `data/briefings/orcamentos-aeb-csv.yaml` that holds it. Locations use the
validator's notation: list index plus item name. `datasets[0](tb_geral).fields[k](…)` uses the
field order `id_orcamento`, `data_ano`, `nome_unidade`, `nome_programa`, `nome_acao`,
`dotacao_atual`, `empenhado`, `liquidado`, `pago` (k = 0…8).

Marks: **=** same fact, **+** stated more precisely than in the Markdown (checked against the
data), **→** the fact is now structure rather than text (a key or a relationship).

Every numeric fact below was rechecked against `data/datasets/orcamentos-aeb-csv` during the
conversion (438 rows, 0 blank cells, 0 duplicate ids, 0 negatives, 36 `pago = 0`, 8
`empenhado > dotacao_atual`, 0 `liquidado > empenhado`, 0 `pago > liquidado`, AEB 11
programs / MCTIC 7, 34 of 116 actions in more than one program, AEB 2005 dotação R$
206,805,295 / pago R$ 131,995,537). `python -m briefings.cli validate` reports 0 violations.

## Resumo

| Markdown wording | YAML location | Mark |
|---|---|---|
| "Dados de **execução orçamentária federal** (Orçamento da União) de **2000 a 2019**" | `description`; `title`; `coverage.period` (`data_ano`, 2000–2019, `year`) | = → |
| "restritos a **dois órgãos**: AEB, MCTIC" | `description`; `coverage.entities[0]`, `coverage.entities[1]` (stored values, checked by `entity_not_stored`) | = → |
| "Não há dados de outros ministérios, órgãos, estados ou municípios neste dataset." | `description` (last sentence); `coverage.cannot_answer[0]` | = |
| "Perguntas sobre orçamento de outras áreas de governo (saúde, educação, segurança etc.) **não podem ser respondidas**" | `ai_context.instructions` (first sentence) | = |
| "Granularidade: cada linha representa o valor orçamentário de uma ação, dentro de um programa, de uma unidade, em um ano" | `coverage.grain` | = |
| "(não há granularidade mensal/diária, nem por credor/fornecedor, nem por empenho individual)" | `coverage.grain` (parenthesis); `coverage.cannot_answer[2]` | = |

## Estrutura de diretórios e arquivos

| Markdown wording | YAML location | Mark |
|---|---|---|
| `dados_gerais/tb_geral.csv` "tabela única, já 'achatada' (join completo)" | `datasets[0](tb_geral).source`, `.description` | = → |
| `tb_orcamentos.csv` "tabela fato (valores + chaves estrangeiras)" | `datasets[1](tb_orcamentos).source`, `.description` | = → |
| `tb_acoes.csv` "dimensão: ações orçamentárias" | `datasets[2](tb_acoes).description` | = |
| `tb_programas.csv` "dimensão: programas orçamentários" | `datasets[3](tb_programas).description` | = |
| `tb_unidades_orcamentarias.csv` "dimensão: unidades orçamentárias (órgãos)" | `datasets[4](tb_unidades_orcamentarias).description` | = |
| `tb_anos.csv` "dimensão: anos" | `datasets[5](tb_anos).description` | = |
| `metadados/metadados.csv` "descrição textual dos campos de tb_geral (separador ';')" | `ai_context.instructions` (second sentence: `;`, no header, not data) | = |
| "`tb_geral.csv` é o **join completo** das tabelas de `dados_normalizados/`" | `datasets[0](tb_geral).description` | = |
| "cada linha de `tb_geral.csv` corresponde exatamente a uma linha de `tb_orcamentos.csv` com os nomes já resolvidos" | `datasets[0](tb_geral).description`; `datasets[1](tb_orcamentos).same_as: tb_geral` | = → |
| "São a **mesma informação em dois formatos**, não dados complementares." | `datasets[0](tb_geral).ai_context.instructions`; `datasets[1](tb_orcamentos).same_as` | = → |
| "Para perguntas simples (filtrar/somar/agrupar por unidade, programa, ação ou ano), use `tb_geral.csv` diretamente — é mais simples porque já tem tudo em uma tabela só." | `datasets[0](tb_geral).ai_context.instructions`; `datasets[0](tb_geral).role: primary` | = → |
| "Para perguntas sobre a relação entre entidades (ex.: 'quantos programas uma ação já passou?', 'quantas ações um programa tem?'), pode ser mais direto usar `dados_normalizados/`" | `datasets[1](tb_orcamentos).ai_context.instructions` | = |
| "Todos os arquivos CSV usam vírgula (`,`) como separador e aspas duplas (`"`)" | `datasets[0…5].csv` (`delimiter: ','`, `quote: '"'`, `encoding: utf-8`) | → |
| "exceto `metadados.csv`, que usa ponto e vírgula e não é propriamente um dado, apenas um dicionário de dados textual" | `ai_context.instructions` (second sentence) | = |

## Dicionário de campos: `tb_geral` (tabela achatada)

| Markdown row (Campo / Tipo / Significado / Sinônimos) | YAML location | Mark |
|---|---|---|
| `id_orcamento` / inteiro (PK) / "Identificador único do registro orçamentário (uma combinação ano+unidade+programa+ação)" / id, chave, identificador | `datasets[0](tb_geral).fields[0](id_orcamento)`: `datatype: Integer`, `.description`, `.ai_context.synonyms`; `datasets[0](tb_geral).primary_key` | = → |
| `data_ano` / inteiro (ano) / "Ano/exercício orçamentário a que o registro se refere" / ano, exercício, exercício financeiro, ano fiscal, ano orçamentário | `datasets[0](tb_geral).fields[1](data_ano)` (`datatype`, `.description`, `.ai_context.synonyms`) | = |
| `nome_unidade` / texto / "Nome da unidade orçamentária (órgão) responsável" / órgão, ministério, agência, unidade gestora, UO | `datasets[0](tb_geral).fields[2](nome_unidade)` (`datatype: String`, `.description`, `.ai_context.synonyms`) | = |
| `nome_programa` / texto / "Nome do programa orçamentário ao qual a ação pertence" / programa de governo, programa orçamentário | `datasets[0](tb_geral).fields[3](nome_programa)`; the description adds "naquele ano", from the Relacionamentos section | = |
| `nome_acao` / texto / "Nome da ação orçamentária específica" / ação orçamentária, atividade, projeto, iniciativa | `datasets[0](tb_geral).fields[4](nome_acao)` | = |
| `dotacao_atual` / numérico (R$) / "Valor da dotação orçamentária atual (autorizado) para a ação no ano" / dotação, orçamento previsto, valor autorizado, crédito orçamentário, LOA+créditos | `datasets[0](tb_geral).fields[5](dotacao_atual)` (`datatype: Decimal`, `.unit`, `.description`, `.ai_context.synonyms`) | = |
| `empenhado` / numérico (R$) / "Valor empenhado (reservado/comprometido) para a ação no ano" / empenho, valor comprometido, gasto empenhado | `datasets[0](tb_geral).fields[6](empenhado)` | = |
| `liquidado` / numérico (R$) / "Valor liquidado (bem/serviço já entregue/verificado) para a ação no ano" / liquidação, valor liquidado | `datasets[0](tb_geral).fields[7](liquidado)` | = |
| `pago` / numérico (R$) / "Valor efetivamente pago para a ação no ano" / pagamento, valor pago, desembolso, gasto executado, execução financeira | `datasets[0](tb_geral).fields[8](pago)` | = |
| "Todos os valores monetários estão em **reais (R$)**, em valores nominais (não há campo de valor corrigido/deflacionado)" | `datasets[0](tb_geral).fields[5…8].unit` ("reais (R$), valores nominais"); `coverage.cannot_answer[3]` | = |
| "Não há indicação de que os valores estejam em milhares — os números aparentam ser o valor cheio em reais (ex.: `42750` = R$ 42.750,00)" | `datasets[0](tb_geral).fields[5](dotacao_atual).unit` ("valor cheio, não em milhares (ex.: 42750 = R$ 42.750,00)"), and "valor cheio" in `fields[6…8].unit` | = (restored; the draft had lost it) |
| Observação sobre `metadados.csv`: descriptions "Valor disponível para a realização da ação" (empenhado), "Valor homologado para a ação" (pago) use the source's own wording, not the official terminology | `ai_context.instructions` (third and fourth sentences, with both quoted examples) | = (restored) |
| "A tabela acima usa a terminologia padrão (dotação → empenho → liquidação → pagamento), que é a mais utilizada em perguntas sobre orçamento público." | `ai_context.instructions` (last sentence) | = |
| (the AEB/MCTIC acronyms of the Resumo, used by citizens) | `datasets[0](tb_geral).fields[2](nome_unidade).value_synonyms` (`AEB`; `MCTIC`, `MCTI`, `MCT`, `Ministério da Ciência`) | → (see MCT/MCTI below) |

## Dicionário de campos: `tb_orcamentos` (tabela fato)

| Markdown row | YAML location | Mark |
|---|---|---|
| `id_orcamento` / inteiro (PK) / "Mesmo identificador de `tb_geral.csv`" | `datasets[1](tb_orcamentos).primary_key: [id_orcamento]`; `.description` ("o mesmo de tb_geral") | = → |
| `dotacao_atual`, `empenhado`, `liquidado`, `pago` / numérico / "Igual a `tb_geral.<campo>`" (4 rows) | `datasets[1](tb_orcamentos).same_as: tb_geral` (the field dictionary is not repeated); `.description` ("iguais às de tb_geral") | → |
| `fk_acao` / inteiro (FK) / "Referencia `tb_acoes.id_acao`" | `relationships[0](tb_orcamentos__tb_acoes)` (`from_columns: [fk_acao]`, `to_columns: [id_acao]`) | → |
| `fk_programa` / inteiro (FK) / "Referencia `tb_programas.id_programa`" | `relationships[1](tb_orcamentos__tb_programas)` | → |
| `fk_unidade` / inteiro (FK) / "Referencia `tb_unidades_orcamentarias.id_unidade`" | `relationships[2](tb_orcamentos__tb_unidades_orcamentarias)` | → |
| `fk_ano` / inteiro (FK) / "Referencia `tb_anos.id_ano`" | `relationships[3](tb_orcamentos__tb_anos)` | → |

## Tabelas de dimensão

| Markdown wording | YAML location | Mark |
|---|---|---|
| "`tb_acoes.csv`: `id_acao` (PK), `nome_acao` — 116 ações distintas, todas com nomes únicos." | `datasets[2](tb_acoes)`: `primary_key`, `row_count: 116`, `fields[0…1].distinct_count: 116`, `.description` | = → |
| "`tb_programas.csv`: `id_programa` (PK), `nome_programa` — 13 programas distintos." | `datasets[3](tb_programas)`: `primary_key`, `row_count: 13`, `.description` | = → |
| "`tb_unidades_orcamentarias.csv`: `id_unidade` (PK), `nome_unidade` — apenas 2 registros (AEB e MCTIC)." | `datasets[4](tb_unidades_orcamentarias)`: `row_count: 2`, `.description` | = → |
| "`tb_anos.csv`: `id_ano` (PK), `data_ano` — 20 registros, anos de 2000 a 2019." | `datasets[5](tb_anos)`: `row_count: 20`, `.description` | = → |

## Qual medida a pergunta pede

| Markdown wording | YAML location | Mark |
|---|---|---|
| "Cada registro tem quatro medidas de valor (`dotacao_atual`, `empenhado`, `liquidado`, `pago`). A redação da pergunta indica qual delas é pedida" | `question_terms` (one entry per measure); `ambiguities[0](orçamento…).note` names the four | → |
| "gasto", "gastou", "pago", "pagamento", "desembolso" → `pago` | `question_terms[0]` | = (checked numeric) |
| "orçamento previsto", "dotação", "autorizado" → `dotacao_atual` | `question_terms[1]` | = |
| "empenhado", "empenho" → `empenhado` | `question_terms[2]` | = |
| "liquidado", "liquidação" → `liquidado` | `question_terms[3]` | = |
| "**Redação ambígua:** 'orçamento', 'valor do orçamento' ou 'recursos', sem qualificação, quando a pergunta pede um valor, não indicam nenhuma das quatro medidas." | `ambiguities[0].terms`, `.note` | = |
| "As quatro medidas podem diferir bastante para o mesmo recorte: para a AEB em 2005, o valor autorizado soma cerca de R$ 206,8 milhões e o valor pago cerca de R$ 132,0 milhões." | `ambiguities[0].note` | = |
| "**Perguntas de contagem:** 'quantas ações tiveram execução em ANO' ou 'quantas ações tiveram gastos em ANO' contam os registros daquele ano, quaisquer que sejam os valores das medidas (registros com `pago = 0` incluídos). Isso não é uma escolha de medida." | `ambiguities[1].terms`, `.note` | = |

## Relacionamentos entre as tabelas

| Markdown wording | YAML location | Mark |
|---|---|---|
| Tree `tb_orcamentos (fato)` → 4 FKs | `relationships[0…3]` (validated: every column exists) | → |
| "Todas as chaves estrangeiras em `tb_orcamentos.csv` são válidas (não há FK órfã)." | `quality[2]` | = (restored) |
| "`tb_geral.csv` = `tb_orcamentos` já unida (`JOIN`) com as quatro tabelas de dimensão, substituindo os IDs pelos nomes correspondentes." | `datasets[1](tb_orcamentos).description` (last sentence); `.same_as` | = → |
| "**Uma mesma ação pode estar associada a mais de um programa** ao longo dos anos (34 das 116 ações … reorganizações do Plano Plurianual …)" | `relationships[0](tb_orcamentos__tb_acoes).ai_context.instructions` | = |
| "a relação ação↔programa **não é fixa**: para saber a qual programa uma ação pertenceu em determinado ano, é preciso olhar o registro daquele ano específico, não assumir uma relação 1:1 permanente" | `relationships[0](tb_orcamentos__tb_acoes).ai_context.instructions`; "naquele ano" in `datasets[0](tb_geral).fields[3](nome_programa).description` | = |
| "Cada unidade orçamentária está associada a vários programas (AEB: 11 programas; MCTIC: 7 programas), com alguma sobreposição possível entre unidades (ex.: programas administrativos/de gestão que existem em ambas)." | `relationships[2](tb_orcamentos__tb_unidades_orcamentarias).ai_context.instructions` | = (restored: the draft had lost "11" and "7") |

## Cobertura e limitações

| Markdown wording | YAML location | Mark |
|---|---|---|
| Consegue: "Qual foi a dotação/empenho/liquidação/pagamento de uma unidade, programa ou ação em um ano ou intervalo de anos (2000–2019)." | `coverage.answers[0]` | = |
| Consegue: "Comparações de execução orçamentária (ex.: pago vs. empenhado, taxa de execução) por ano, unidade, programa ou ação." | `coverage.answers[1]` | = |
| Consegue: "Evolução histórica (série temporal 2000–2019) de valores orçamentários para AEB e MCTIC." | `coverage.answers[2]` | = |
| Consegue: "Rankings: quais ações/programas tiveram maior dotação, maior valor pago, etc., dentro do escopo AEB/MCTIC." | `coverage.answers[3]` | = (restored) |
| Consegue: "Quantidade de ações/programas distintos por unidade ou por ano." | `coverage.answers[4]` | = (restored) |
| Não consegue: "Qualquer pergunta sobre órgãos/ministérios diferentes de AEB e MCTIC." | `coverage.cannot_answer[0]` | = |
| Não consegue: "Dados de 2020 em diante, ou anteriores a 2000." | `coverage.cannot_answer[1]`; `coverage.period` | = |
| Não consegue: "Execução orçamentária em granularidade mensal, por empenho individual, por fornecedor/credor, por fonte de recurso, por natureza de despesa (pessoal, custeio, investimento) — o dataset não possui esses campos." | `coverage.cannot_answer[2]` | = |
| Não consegue: "Valores corrigidos pela inflação (todos os valores são nominais, do ano correspondente)." | `coverage.cannot_answer[3]` | = |
| Não consegue: "Motivos/justificativas de variação orçamentária (não há campos textuais explicativos além dos nomes de programa/ação)." | `coverage.cannot_answer[4]` | = |

## Qualidade dos dados / observações

| Markdown wording | YAML location | Mark |
|---|---|---|
| "438 registros no total, sem valores nulos, sem `id_orcamento` duplicado." | `quality[0]`; `datasets[0](tb_geral).row_count: 438`; `fields[0](id_orcamento).distinct_count: 438` | = → ("sem nulos" restored) |
| "Nenhum valor monetário negativo." | `quality[1]` | = |
| "Em 36 registros, `pago = 0` (ação com dotação/empenho mas sem pagamento realizado no ano — comum em obras/projetos plurianuais)." | `quality[3]` | = |
| "Em 8 registros, `empenhado` é maior que `dotacao_atual` (provavelmente reflexo de créditos suplementares/remanejamentos …). Ao comparar dotação com execução, considerar que pequenas inconsistências desse tipo existem nos dados originais." | `quality[4]` | = |
| "Nem sempre vale `dotacao_atual ≥ empenhado ≥ liquidado ≥ pago` (ver ponto acima)" | `quality[5]` (first clause) | = |
| "a relação `liquidado ≥ pago` e `empenhado ≥ liquidado`, por outro lado, se mantém **na amostra observada**." | `quality[5]` (second clause): "valem em **todos os 438 registros**" | **+** (verified on every row: 0 `liquidado > empenhado`, 0 `pago > liquidado`; research.md R12) |

## Facts added during the conversion

| YAML location | Content | Why |
|---|---|---|
| `ambiguities[2](MCTI)` | "MCTI" is also the ministry's name after 2019, which the data does not cover | FR-012 / research.md R12, see below |
| `title`, `ai_context.synonyms`, `ai_context.examples` | Ossie-level summary, synonyms and example questions | From the format study's draft (`evidence/orcamentos-aeb-csv.draft.yaml`); no new data fact |
| `datasets[*].fields[*].distinct_count`, `row_count` | Counts the Markdown did not state for every column (e.g. `data_ano` 20, `nome_programa` 13) | Profiled values, checked against the data by the validator |
| `provenance` | `generated_by: manual`, `reviewed_by: guilhermenovais` (the maintainer's git user) | FR-003 |

## MCT and MCTI

The dataset labels all 20 years (2000–2019) of the ministry's records with one stored value,
"Ministério da Ciência, Tecnologia, Inovações e Comunicações" (MCTIC), even though that name
only existed from 2016. Citizens name the same ministry by its earlier names, so `MCT` and
`MCTI` stay as **value synonyms** of the stored MCTIC value, next to `MCTIC` and
"Ministério da Ciência".

Name history of the ministry:

1. **MCT**, Ministério da Ciência e Tecnologia (1985–2011).
2. **MCTI**, Ministério da Ciência, Tecnologia e Inovação (2011–2016).
3. **MCTIC**, Ministério da Ciência, Tecnologia, Inovações e Comunicações, created by
   **Medida Provisória 726, of 12 May 2016**, converted into **Lei 13.341/2016**, which merged
   the MCTI with the Ministério das Comunicações.
4. **MCTI** again from 2020, when Comunicações was split off and the ministry took back the
   name Ministério da Ciência, Tecnologia e Inovações.

Sources (research.md R12):

- Arquivo Nacional, *Código de Classificação e Tabela de Temporalidade de Documentos do
  MCTI*, section on the institution's history (name sequence MCT → MCTI → MCTIC → MCTI).
- Medida Provisória nº 726, de 12 de maio de 2016, and its conversion law, Lei nº 13.341, de
  29 de setembro de 2016 (creation of the MCTIC).
- MCTI, *Relatório de Gestão 2020* (the ministry under the MCTI name again after the 2020
  split).

Because the last step reuses the name MCTI for a period the data does not cover (2020 on), a
bare "MCTI" in a question can mean either the 2011–2016 ministry (covered, under the MCTIC
value) or the post-2019 ministry (not covered). The value synonym handles the first reading;
`ambiguities[2]` records the second, so a question about the MCTI after 2019 is declared not
covered instead of answered with MCTIC data.
