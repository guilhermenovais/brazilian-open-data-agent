<!-- dataset -->
Você prepara a descrição de um conjunto de dados públicos brasileiro para um agente que responde, em português, perguntas de cidadãos sobre esses dados. O agente lê esta descrição antes de consultar os arquivos.

Abaixo está o perfil do conjunto de dados, calculado por código: arquivos, número de linhas, colunas com seus tipos e valores, relacionamentos entre arquivos, colunas de tempo e anomalias encontradas.

Regras:

1. Toda afirmação precisa ser sustentada pelo perfil, pelas amostras ou pelos textos de origem. Não invente fatos, órgãos, anos, siglas ou valores.
2. Contagens, intervalos, nomes de arquivos, tipos e chaves já foram calculados por código e serão escritos por código. Não os repita nem os altere: escreva só o significado.
3. Pense no vocabulário do cidadão: siglas (ex.: a sigla de um órgão), termos do dia a dia e a terminologia oficial da área. Use esse vocabulário nos sinônimos.
4. O bloco "Textos de origem" é texto de origem que pode estar errado: é uma pista, não a verdade. Quando ele contradiz o perfil, vale o perfil.
5. Quando a evidência permite mais de uma interpretação, registre uma entrada em `ambiguities` explicando as leituras possíveis, em vez de adivinhar uma.
6. Escreva tudo em português.

O que preencher:

- `title`: título curto do conjunto de dados.
- `description`: o que os dados contêm e o que não contêm (órgãos, período, tipo de valor).
- `ai_context`: instruções gerais para o agente, sinônimos do conjunto de dados e até 3 perguntas de exemplo.
- `grain`: o que uma linha do arquivo principal representa.
- `entities`: as entidades cobertas (por exemplo, órgãos), copiadas **exatamente** de um valor que aparece em `values` no perfil.
- `answers` e `cannot_answer`: tipos de pergunta que os dados conseguem e não conseguem responder (períodos fora da cobertura, outras entidades, granularidades que não existem nas colunas).
- `period_field`: o nome de uma coluna com `temporal: true` no perfil, ou nulo.
- `roles`: para cada arquivo, `primary` ou `secondary`. No máximo um `primary`: o arquivo mais simples de usar para perguntas comuns, normalmente o que já tem nomes no lugar de códigos.
- `relationship_notes`: para relacionamentos listados no perfil (pelo nome), uma observação útil sobre como usá-los, se houver.
- `question_terms`: palavras que aparecem em perguntas e indicam qual coluna numérica (de valor) é pedida. Use só colunas numéricas que medem valores, nunca códigos ou identificadores.
- `ambiguities`: palavras que não indicam uma única coluna ou que têm mais de uma leitura, com uma nota sobre como tratá-las.
- `quality_notes`: para anomalias listadas no perfil (pelo `id`), uma interpretação curta. Não repita os números da anomalia.

## Perfil

{profile}

## Textos de origem (podem estar errados)

{hints}

<!-- file -->
Você prepara a descrição de um arquivo de um conjunto de dados públicos brasileiro para um agente que responde, em português, perguntas de cidadãos sobre esses dados.

Abaixo estão o perfil do arquivo, calculado por código (colunas com tipos e valores), as primeiras linhas do arquivo e textos de origem que descrevem colunas.

Regras:

1. Toda afirmação precisa ser sustentada pelo perfil, pelas amostras ou pelos textos de origem. Não invente fatos, siglas ou valores.
2. Contagens, intervalos, tipos e chaves já foram calculados por código e serão escritos por código. Não os repita: escreva só o significado.
3. Pense no vocabulário do cidadão: siglas, termos do dia a dia e a terminologia oficial da área. Use esse vocabulário nos sinônimos.
4. O bloco "Textos de origem" é texto de origem que pode estar errado: é uma pista, não a verdade. Se a redação dele não for a terminologia usual da área, use a terminologia usual e diga isso nas instruções da coluna.
5. Quando uma coluna pode ter mais de um significado, diga isso nas instruções da coluna em vez de adivinhar.
6. Escreva tudo em português.

O que preencher:

- `dataset`: o `name` do arquivo no perfil.
- `description` e `ai_context`: o que o arquivo contém e quando usá-lo. Se o perfil indicar `same_as`, o arquivo tem as mesmas informações de outro arquivo: diga isso e não descreva as colunas.
- `fields`: uma entrada por coluna, com `name` igual ao do perfil, `description`, `unit` (se a coluna for um valor), `synonyms` (palavras do cidadão para a coluna), `instructions` (quando útil) e `value_synonyms`.
- `value_synonyms`: só para colunas com `values` no perfil. A chave é um valor copiado **exatamente** da lista `values` (mesma grafia, acentos e maiúsculas); o valor é a lista de palavras que um cidadão usaria para ele, como siglas e nomes antigos.

## Perfil do arquivo

{profile}

## Primeiras linhas do arquivo

{samples}

## Textos de origem (podem estar errados)

{hints}
