# Formato estruturado para os *briefings* do agente de dados abertos

Levantamento feito em 23/10/2026 como continuação de *"Como o mercado privado responde perguntas sobre grandes volumes de dados"* (`pesquisa-mercado-privado.md`). O objetivo é escolher um formato e uma estrutura para substituir os *briefings* em Markdown de `brazilian-open-data-agent/data/briefings/`.

## 1. A pergunta

O *briefing* atual (`orcamentos-aeb-csv.md`) é um texto livre em Markdown, escrito à mão, injetado no prompt de sistema (`system_v3.md`, placeholder `{briefing}`). Ele funciona: levou a acurácia do testset de 68,7% para 92,0%. Mas tem dois problemas:

1. **Não escala.** O portal tem 19.385 conjuntos, e cada *briefing* é escrito por uma pessoa.
2. **É difícil de gerar e validar automaticamente.** Um texto livre não tem campos que se possam conferir contra o CSV.

O levantamento de mercado mostrou que quase todos os players descrevem os dados num **modelo semântico em YAML** (Snowflake, Ossie/OSI, dbt). A pergunta é qual formato e qual estrutura devem ser usados, com dois critérios:

- **dar contexto ao modelo de forma eficiente** (acurácia e tokens);
- **ser fácil de gerar automaticamente com LLMs**, inclusive modelos pequenos como o Qwen3-8B.

## 2. Recomendação

Guardar o *briefing* em **YAML, com um esquema próprio cujas chaves seguem o Apache Ossie** (o novo nome do OSI), mais alguns campos que o Ossie não tem e de que o agente precisa. Gerar com **saída estruturada (Pydantic)**, nunca pedindo ao modelo que escreva YAML. Decidir com o testset se o modelo recebe o YAML direto ou uma versão renderizada em Markdown.

## 3. Padrões existentes

### 3.1 Apache Ossie (ex-Open Semantic Interchange, OSI)

- Lançado em setembro de 2025 por Snowflake, Salesforce, dbt Labs, BlackRock e RelationalAI. Licença Apache 2.0. Entrou na incubadora da Apache Software Foundation com o nome **Apache Ossie**, o que resolve a dúvida registrada na seção 3.6 do levantamento de mercado.
- **Versões:** 0.1.1 (11/12/2025, primeira publicação) e **0.2.0.dev0** (rascunho atual), que já quebra compatibilidade: remove o array `semantic_model` e passa a referenciar campos em vez de colunas.
- **Estrutura:** um modelo por arquivo, com `version`, `name`, `description`, `ai_context`, `datasets` (com `source`, `primary_key`, `unique_keys`, `fields`, `metrics`), `relationships` (`from`, `to`, `from_columns`, `to_columns`), `metrics` e `custom_extensions`.
- **`ai_context`** é o campo mais útil para LLMs: aceita um texto ou um objeto com `instructions`, `synonyms` e `examples`, em qualquer nível (modelo, dataset, campo, relação, métrica).
- **Limite para a pesquisa:** cada campo e métrica exige uma expressão SQL (`expression.dialects`). O agente da pesquisa não gera SQL; usa ferramentas tipadas. Adotar o Ossie ao pé da letra obrigaria a preencher expressões que ninguém usa.

### 3.2 Snowflake (Cortex Analyst e *semantic views*)

- YAML com `tables`, `dimensions`, `time_dimensions`, `facts`, `metrics`, `filters`, `relationships`, `verified_queries` e `module_custom_instructions` (separando instruções de geração de SQL e de classificação da pergunta).
- Contribui três campos que o Ossie não tem e que importam aqui:
  - `sample_values`: valores reais da coluna;
  - `is_enum`: a coluna tem um conjunto fechado de valores;
  - `verified_queries`: pares pergunta → consulta verificada por uma pessoa.

### 3.3 dbt MetricFlow

- YAML com `semantic_models`, `entities`, `dimensions` e `measures`, compilado em SQL. Útil como referência de nomes, mas pensado para um pipeline dbt, não para CSV de portal.

### 3.4 Frictionless Table Schema / Data Package

- Padrão da Open Knowledge para dados abertos (a mesma organização que criou o CKAN). Um `datapackage.json` descreve os arquivos; o Table Schema descreve campos, tipos, restrições e chaves.
- Bom para a parte **estrutural**, mas não tem campos para sinônimos, instruções ou cobertura, que são o que mais ajuda o LLM. Não confirmei se o dados.gov.br publica Table Schema.

## 4. O formato importa para o modelo?

| Estudo | Modelos | Resultado |
|---|---|---|
| ImprovingAgents, dados aninhados (1.000 perguntas por formato) | GPT-5 Nano, Llama 3.2 3B, Gemini 2.5 Flash Lite | YAML venceu no GPT-5 Nano (62,1% contra 50,3% do JSON) e no Gemini (51,9% contra 43,1%). No Llama 3.2 3B as diferenças não foram significativas. Markdown usou 10–12% menos tokens que YAML. XML foi o pior. |
| *Structured Context Engineering* (arXiv 2602.05447) | 11 modelos, de fronteira e abertos | O formato (YAML, Markdown, JSON, TOON) **não mudou a acurácia agregada** em geração de SQL (p = 0,484), mas modelos abertos mostraram sensibilidades individuais. A capacidade do modelo pesou muito mais (21 pontos de diferença). YAML foi o formato mais econômico em tokens. |
| TQA-Bench (arXiv 2411.19504) | Vários LLMs, QA sobre múltiplas tabelas | Markdown foi melhor para **tabelas de dados**, com menos tokens que JSON. |
| *Does Prompt Formatting Have Any Impact?* (arXiv 2411.10541) | GPT-3.5 e GPT-4 | O formato pode mudar muito o resultado, mas o melhor formato depende do modelo e da tarefa. |

**Leitura:** não há um formato que vença sempre. YAML é uma boa escolha padrão para dados aninhados e econômico em tokens; o ganho maior vem da **estrutura** (o que se diz e onde), não da sintaxe. Como o efeito depende do modelo, a decisão final sobre o que vai para o prompt do Qwen3-8B deve sair do testset.

## 5. Geração automática: o que a literatura mostra

- **DataAtlas (JAMIA Open, 2026).** Separa duas etapas: **perfil determinístico** (tipos, padrões de valor, estatísticas, nulos, outliers) feito por código e **inferência semântica** pelo LLM (uma frase por conjunto, tabela e coluna), validada com Pydantic e exportada em JSON e Markdown. Acrescentar o dicionário gerado ao esquema levou a acurácia de text-to-SQL de **0,52 para 0,88** (25 perguntas). O Llama 3.1 8B local foi o pior dos modelos testados, e os autores recomendam que o resultado **complemente** a curadoria humana, sem substituí-la.
- **Synthetic SQL Column Descriptions (arXiv 2408.04691).** Descrições geradas por LLM melhoram o text-to-SQL, mais nos modelos grandes. Colunas ambíguas continuam precisando de um especialista.
- **Automatic database description generation (arXiv 2502.20657).** Ganho pequeno no BIRD (+0,93%) e 37% do desempenho de descrições humanas: gerar descrições ajuda, mas não chega ao nível de um *briefing* bem feito.
- **Mercado (levantamento anterior):** OpenAI, LinkedIn e Pinterest geram as descrições automaticamente e usam o mesmo artefato para **contexto** e para **descoberta** do dado.

### Um teste prático

Ao converter o *briefing* atual para YAML à mão, um `:` dentro de um texto sem aspas (`(ex.: por quantos...)`) quebrou o parse. É o tipo de erro que um modelo pequeno comete com frequência. Por isso a geração deve ser feita com **saída estruturada** e o YAML gravado por código (`yaml.safe_dump`).

## 6. Estrutura proposta

| Bloco | Origem | Conteúdo |
|---|---|---|
| `name`, `title`, `description`, `ai_context` | Ossie | Escopo, sinônimos do conjunto e perguntas de exemplo (servem também para a busca de datasets) |
| `coverage` (`grain`, `period`, `entities`, `answers`, `cannot_answer`) | próprio | O que o conjunto responde e o que não responde |
| `datasets[]` (`source`, `role`, `csv`, `row_count`, `primary_key`) | Ossie + próprio | Arquivos, separadores e qual tabela usar por padrão (`role: primary/secondary`) |
| `datasets[].fields[]` | Ossie e Snowflake | `datatype`, `description`, `ai_context.synonyms`, `distinct_count`, `unit` |
| `fields[].value_synonyms` | próprio | Termo do cidadão → valor armazenado ("AEB" → "Agência Espacial Brasileira") |
| `same_as` | próprio | Evita repetir o dicionário de uma tabela que é a mesma informação de outra |
| `relationships` | Ossie | Chaves estrangeiras, com `ai_context` para nuances |
| `question_terms`, `ambiguities` | próprio | Redação da pergunta → medida, e termos que não indicam nenhuma medida |
| `quality` | próprio | Problemas de qualidade relevantes para consultas |
| `provenance` | próprio | Quando foi feito o perfil, quem gerou (pessoa ou modelo + versão do prompt), quem revisou |

Cada bloco fica marcado como **[perfil]** (calculado por código) ou **[llm]** (inferido pelo modelo e revisável).

### Exemplo (trecho do *briefing* de `orcamentos-aeb-csv` convertido)

```yaml
version: "1"
name: orcamentos-aeb-csv
title: Execução orçamentária federal da AEB e do MCTIC, 2000–2019
description: >-
  Valores anuais de dotação, empenho, liquidação e pagamento das ações
  orçamentárias da Agência Espacial Brasileira e do MCTIC, de 2000 a 2019.
ai_context:
  synonyms: [orçamento da AEB, orçamento federal de ciência e tecnologia, execução orçamentária]
  examples:
    - Quanto a AEB pagou em 2010?
    - Qual programa teve a maior dotação no MCTIC em 2015?

coverage:
  grain: uma linha = valor de uma ação, em um programa, de uma unidade, em um ano
  period: {field: data_ano, min: 2000, max: 2019, granularity: ano}
  cannot_answer:
    - outros órgãos, ministérios, estados ou municípios
    - anos fora de 2000–2019
    - valores corrigidos pela inflação (todos são nominais)

datasets:
  - name: tb_geral
    source: dados_gerais/tb_geral.csv
    role: primary
    csv: {delimiter: ",", quote: '"'}
    row_count: 438
    primary_key: [id_orcamento]
    fields:
      - name: nome_unidade
        datatype: String
        description: Unidade orçamentária (órgão) responsável.
        distinct_count: 2
        ai_context: {synonyms: [órgão, ministério, agência, unidade gestora, UO]}
        value_synonyms:
          Agência Espacial Brasileira: [AEB]
          "Ministério da Ciência, Tecnologia, Inovações e Comunicações": [MCTIC, MCTI, MCT]
      - name: pago
        datatype: Decimal
        unit: BRL nominal
        description: Valor efetivamente pago para a ação no ano.
        ai_context: {synonyms: [gasto, gastou, pagamento, desembolso, execução financeira]}
  - name: tb_orcamentos
    source: dados_normalizados/tb_orcamentos.csv
    role: secondary
    same_as: tb_geral
    ai_context:
      instructions: "Use só para perguntas sobre relação entre entidades (ex.: por quantos programas uma ação passou)."

relationships:
  - name: orcamento_acao
    from: tb_orcamentos
    to: tb_acoes
    from_columns: [fk_acao]
    to_columns: [id_acao]
    ai_context: "A relação ação↔programa muda com os anos: 34 das 116 ações aparecem em mais de um programa."

question_terms:
  - {terms: [gasto, gastou, pago, pagamento, desembolso], field: pago}
  - {terms: [orçamento previsto, dotação, autorizado], field: dotacao_atual}

ambiguities:
  - terms: [orçamento, valor do orçamento, recursos]
    note: >-
      Sem qualificação, não indicam nenhuma das quatro medidas
      (AEB 2005: autorizado ≈ R$ 206,8 mi; pago ≈ R$ 132,0 mi).

quality:
  - 36 registros com pago = 0 (comum em projetos plurianuais).
  - 8 registros com empenhado > dotacao_atual.
  - empenhado ≥ liquidado ≥ pago vale em todos os registros.

provenance:
  profiled_at: 2026-09-18
  generated_by: manual
  reviewed_by: null
```

### Tamanho

| Versão | Caracteres | Tokens (aprox.) |
|---|---|---|
| `orcamentos-aeb-csv.md` (atual) | 10.863 | ~2.800 |
| YAML completo, comentado | 8.566 | ~2.100 |
| YAML completo, sem comentários | 6.595 | ~1.900 |

A versão YAML mantém todo o conteúdo do *briefing* atual. A economia vem de não repetir o dicionário de `tb_orcamentos` (`same_as`) e de trocar prosa por listas. O tokenizador do Qwen dá números um pouco diferentes.

## 7. Como gerar automaticamente

1. **Perfil por código, sem LLM.** Tipos, `row_count`, `distinct_count`, mínimo e máximo, nulos, duplicatas, chaves estrangeiras órfãs, valores distintos de colunas categóricas e anomalias ("36 registros com pago = 0"). Tudo o que pode ser calculado não fica a cargo do modelo, que é o princípio que a pesquisa já adota.
2. **LLM só para a parte semântica.** O modelo recebe o perfil, uma amostra de linhas e os metadados do portal, e preenche `description`, `synonyms`, `examples`, `value_synonyms`, `coverage`, `question_terms` e `ambiguities`.
3. **Saída estruturada.** Definir o esquema como modelo Pydantic e gerar com a saída estruturada do pydantic-ai (já dependência do projeto). O YAML é gravado por código com `yaml.safe_dump`. Assim o modelo nunca erra aspas ou indentação.
4. **Validação no código** (à maneira do VALID, da Flatiron):
   - todo `field`, `primary_key` e `relationship` referencia uma coluna que existe;
   - todo valor em `value_synonyms` existe na coluna;
   - `period`, `row_count` e `distinct_count` batem com o perfil;
   - `question_terms` aponta para campos numéricos.
5. **Validação com o testset.** Comparar a acurácia com o *briefing* manual e com o gerado, usando os fingerprints e o comparador de execuções que o projeto já tem.

## 8. Integração com o agente

- `FileBriefingSource` passa a ler `*.yaml` em vez de `*.md`.
- Uma função converte o YAML no texto do prompt antes de `render(briefing, …)`. O fingerprint continua sendo calculado sobre o texto final.
- **Teste A/B antes de trocar.** Rodar o testset em três versões: o `.md` atual, o YAML injetado direto e o YAML convertido de volta para Markdown. A versão que vencer vai para o prompt; o YAML continua sendo o arquivo-fonte.
- **Bônus:** `title`, `description`, `ai_context.synonyms` e `ai_context.examples` são exatamente o que indexar para a seleção de dataset com busca híbrida (item 2 da seção 8 do levantamento de mercado).
- **Exportação futura para Ossie:** quando o Ossie estabilizar, um conversor gera o arquivo oficial a partir do esquema próprio, preenchendo `expression` com o nome da coluna e levando os campos extras para `custom_extensions`.

## 9. Limitações e pontos a confirmar

- O Ossie está em rascunho (0.2.0.dev0) e pode mudar de novo.
- Os estudos de formato usam modelos e tarefas diferentes dos da pesquisa; nenhum testou o Qwen3-8B com um *briefing* deste tipo.
- O artigo do DataAtlas tem inconsistências (o ganho de "35,7%" é absoluto; o número de repetições difere entre Métodos e Resultados).
- No exemplo, os sinônimos "MCTI, MCT" para o MCTIC são suposição e precisam de revisão.
- A afirmação "empenhado ≥ liquidado ≥ pago vale em todos os registros" foi conferida nos 438 registros; o *briefing* atual dizia só "na amostra observada".

## 10. Fontes

- Apache Ossie: [site](https://ossie.apache.org/); [especificação (spec.md)](https://github.com/apache/ossie/blob/main/core-spec/spec.md)
- Snowflake: [YAML das semantic views](https://docs.snowflake.com/user-guide/views-semantic/semantic-view-yaml-spec); [modelo semântico do Cortex Analyst](https://docs.snowflake.com/user-guide/snowflake-cortex/cortex-analyst/semantic-model-spec)
- Frictionless: [Data Package / Table Schema](https://www.casrai.org/guides/frictionless-data-package-tabular-data-standard)
- Formato: [ImprovingAgents, best nested data format](https://www.improvingagents.com/blog/best-nested-data-format/); [Structured Context Engineering (arXiv 2602.05447)](https://arxiv.org/abs/2602.05447); [TQA-Bench (arXiv 2411.19504)](https://arxiv.org/pdf/2411.19504); [Does Prompt Formatting Have Any Impact? (arXiv 2411.10541)](https://arxiv.org/pdf/2411.10541)
- Geração automática: [DataAtlas (JAMIA Open)](https://academic.oup.com/jamiaopen/article/9/3/ooag119/8719546); [Synthetic SQL Column Descriptions (arXiv 2408.04691)](https://arxiv.org/abs/2408.04691); [Automatic database description generation (arXiv 2502.20657)](https://arxiv.org/abs/2502.20657)
