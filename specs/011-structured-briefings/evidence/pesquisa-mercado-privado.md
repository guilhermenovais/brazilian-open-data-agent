# Como o mercado privado responde perguntas sobre grandes volumes de dados

Levantamento feito em 16/10/2026 como apoio à pesquisa *"Agente de perguntas sobre dados abertos com modelos pequenos"* (pasta "TCC e IC", documento *Documentação da pesquisa*).

## 1. O problema, nos termos da pesquisa

Para comparar o que as empresas fazem com o que a pesquisa já decidiu, usei o problema na forma em que ele aparece na documentação:

1. **Achar o dado certo** entre milhares de conjuntos heterogêneos e sem documentação (19.385 conjuntos, 124.181 arquivos e 65,3% dos CSV sem dicionário de dados).
2. **Responder com números exatos e auditáveis.** Respostas plausíveis não bastam.
3. **Entender a pergunta como o cidadão a faz** ("AEB" × "Agência Espacial Brasileira", "pensão" × "Pensões").
4. **Rodar com modelo aberto e pequeno**, em hardware comum (RTX 5070 de 12 GB).

As seções 2 a 6 descrevem os players (indústria, plataformas de dados, empresas de tecnologia, dados públicos e saúde). A seção 7 reúne os padrões que se repetem entre eles e os compara com as decisões da pesquisa. A seção 8 lista o que pode ser incorporado.

---

## 2. Setor industrial

### 2.1 Primeiro, um ajuste no enquadramento

A indústria usa IA sobre grandes volumes de dados (séries temporais de sensores, historiadores de processo, alarmes, ordens de manutenção) há mais de uma década. Essa IA é, na maior parte, **aprendizado de máquina clássico**: detecção de anomalias, manutenção preditiva, previsão e otimização. Os modelos de linguagem chegaram depois, como uma **camada de acesso** em cima de dados que já tinham sido organizados e contextualizados.

Esse ponto ajuda a pesquisa. A indústria não coloca os dados nos pesos de um LLM. O padrão dominante é **contextualizar os dados num modelo semântico (grafo de conhecimento ou ontologia) e dar ao LLM ferramentas para consultá-lo**. A pesquisa chegou a esse mesmo desenho (seção 2 da documentação).

### 2.2 Siemens: Industrial Copilot e agentes

- **O que é:** uma família de copilotos. O Engineering Copilot gera código de automação no TIA Portal a partir de linguagem natural. O Operations Copilot (no Insights Hub) dá uma visão da planta inteira. O Simatic eaSie, para a indústria de processos, dá acesso por chat ou voz a dados da planta e dos equipamentos. A Siemens também anunciou um Operations Copilot para o nível da máquina, em que operadores e técnicos **consultam dados da máquina em linguagem natural** e recebem orientação para resolver erros.
- **Arquitetura anunciada (Automate, maio de 2025):** um **orquestrador** que aciona uma "caixa de ferramentas" de **agentes especializados**, com o usuário escolhendo quais tarefas delega. A Siemens prevê um marketplace de agentes no Siemens Xcelerator.
- **Relação com a pesquisa:** a Siemens divide o trabalho entre agentes especializados por tarefa, em vez de um agente generalista. É a mesma lógica das ferramentas tipadas e com papéis bem definidos da pesquisa.
- **Ressalva:** são comunicados da empresa, sem métricas de acurácia publicadas. Não confirmei o estado de cada produto em 2026.

### 2.3 Cognite: Data Fusion + Atlas AI

- **O que é:** a Cognite Data Fusion é uma plataforma de *Industrial DataOps* que integra séries temporais, eventos, documentos, modelos 3D e de engenharia num **grafo de conhecimento industrial**. O Atlas AI (2024) é uma bancada *low-code* para construir agentes sobre esse grafo.
- **Como responde perguntas:** a Cognite chama a técnica de *Context Augmented Generation*. O agente consulta o grafo, que já sabe que o sensor X pertence à bomba Y da linha Z, em vez de buscar texto parecido. A Cognite oferece *templates* prontos para análise de séries temporais e análise de causa raiz.
- **Escolha de modelo:** o recurso "autoLLM" escolhe por agente um modelo grande, pequeno ou customizado. É o reconhecimento comercial de que **modelos pequenos dão conta de parte das tarefas**.
- **Relação com a pesquisa:** o grafo da Cognite faz, em escala industrial, o papel do *briefing* da pesquisa. É uma descrição estruturada do que cada dado significa, construída **antes** da pergunta. A diferença é que a Cognite constrói essa contextualização com pipelines e regras próprias, em vez de escrevê-la à mão por conjunto.
- **Ressalva:** são números e alegações da própria empresa, sem benchmark independente.

### 2.4 AVEVA (Schneider Electric): Industrial AI Assistant

- Em *preview* na plataforma CONNECT. Um LLM interpreta a pergunta em linguagem simples e a **converte em consultas de busca e de dados**. Uma **camada separada de *guardrails*** filtra perguntas inadequadas, e o histórico da sessão é mantido.
- **Relação com a pesquisa:** o desenho é o mesmo da pesquisa: o LLM traduz a pergunta em consulta e o sistema de dados calcula. A camada de *guardrail* separada equivale ao desfecho "não há dados / precisa de esclarecimento".

### 2.5 AspenTech AVA (Emerson)

- Lançado em maio de 2026 como plataforma "agêntica" para a indústria pesada. A cobertura descreve a **normalização** de dados de sensores, historiadores e alarmes pela AspenTech Inmation Data Platform para que o LLM possa consultá-los.
- **Relação com a pesquisa:** de novo, primeiro se padroniza o dado e só depois o LLM consulta. A análise do portal na seção 3.1 da pesquisa ("medir o portal antes de escolher a arquitetura") segue a mesma lógica.
- **Ressalva:** parte da cobertura é promocional. Alegações de autonomia, como alterar *setpoints* sem comando humano, não têm verificação independente.

### 2.6 Palantir: Foundry/AIP e a Ontologia

- **O que é:** a Ontologia é uma camada que modela a empresa como **objetos tipados e ligações** (Fábricas, Fornecedores, SKUs, Pedidos) sobre os dados integrados. O LLM não consulta tabelas cruas, e sim objetos com significado de negócio. As ações de escrita passam por validação de governança.
- **Caso relatado por um parceiro:** sete ERPs integrados numa única ontologia de cadeia de suprimentos e perguntas em linguagem natural para análise de impacto. A economia relatada (dezenas de milhões por ano) é alegação de parceiro e não foi verificada.
- **Edge:** a parceria com a Qualcomm leva aplicações AIP para dispositivos em ambientes parcialmente desconectados, um argumento a favor de modelos que rodam localmente.
- **Relação com a pesquisa:** a Ontologia leva ao extremo a ideia de que **o modelo semântico importa mais que o modelo de linguagem**. O ponto fraco é o custo: a ontologia é construída por engenheiros, conjunto por conjunto, e o *briefing* manual da pesquisa tem o mesmo problema de escala.

### 2.7 Brasil: Petrobras

- **ChatPetrobras (2023):** ferramenta interna sobre Azure OpenAI para cerca de 110 mil trabalhadores, voltada a texto (relatórios, resumos), não a consulta de dados numéricos.
- **Petronemo:** assistente de IA generativa para **manutenção industrial**, construído sobre a base de conhecimento da empresa com a Deloitte. A Petrobras projeta R$ 20 milhões de economia até 2029. Estava em fase de certificação.
- **Observação:** os casos brasileiros encontrados atacam **documentos** (manuais, procedimentos) e não **dados tabulares**. Não encontrei relatos públicos de WEG ou Vale sobre perguntas em linguagem natural sobre dados. Isso indica uma lacuna que a pesquisa ocupa.

### 2.8 Modelos pequenos na indústria

O argumento para modelos pequenos e locais (*edge*/*on-premise*) é forte: soberania do dado ("o dado de produção não sai da planta"), latência, operação com conectividade ruim e custo. Mas **não encontrei estudos de caso independentes com métricas medidas** de SLMs fazendo perguntas e respostas sobre dados industriais. O que existe é material de fornecedores. A comparação de modelos locais da pesquisa (seção 3.8) produz justamente o tipo de evidência que falta nessa literatura comercial.

---

## 3. Plataformas de dados (perguntas sobre dados corporativos)

Este é o segmento mais próximo do problema da pesquisa: são produtos cujo objetivo explícito é **deixar qualquer pessoa perguntar aos dados em linguagem natural**.

### 3.1 Snowflake Cortex Analyst

Entre todos os players, é o que tem a arquitetura mais documentada e mais próxima da pesquisa.

- **Modelo semântico em YAML:** nomes descritivos, **sinônimos**, descrições de tabelas e colunas, instruções e métricas e filtros predefinidos. O modelo semântico também **expõe só as colunas relevantes**. É o equivalente direto do *briefing*.
- **Pipeline de agentes:**
  1. **Classificação:** separa perguntas ambíguas, que não são sobre dados ou que não se respondem com SQL. **Só as perguntas inequívocas seguem**. Nas demais, o sistema recusa e sugere perguntas parecidas que ele sabe responder.
  2. **Extração de características:** identifica se a pergunta envolve série temporal, comparação entre períodos, ranking etc., e ajusta os prompts seguintes.
  3. **Enriquecimento de contexto:** (a) **consultas verificadas** por humanos, recuperadas por similaridade; (b) **literais relevantes**, uma busca semântica que liga o vocabulário do usuário aos valores armazenados (o exemplo dado é "USA" → "United States of America").
  4. **Geração de SQL** por vários agentes com LLMs diferentes, primeiro sobre um esquema lógico simplificado e depois traduzida para o esquema físico.
  5. **Correção de erros** com o compilador SQL, que detecta entidades e funções alucinadas.
  6. **Síntese** da resposta final.
- **Modelos:** usa vários LLMs, incluindo Llama e Mistral, porque modelos diferentes são melhores em tipos diferentes de pergunta.
- **Números (da própria Snowflake):** mais de 90% de acurácia em casos reais, quase 2× a geração de SQL em uma etapa com GPT-4o. Um número citado de segunda mão (BIRD) mostra o mesmo LLM indo de 57% sem modelo semântico para 78% com ele.
- **Relação com a pesquisa:**
  - O passo de **literais relevantes** resolve exatamente a falha "AEB" × "Agência Espacial Brasileira" da seção 3.7. A pesquisa chegou a uma solução parecida (comparação tolerante e sugestão de valores próximos), mas dentro da ferramenta, depois da falha. A Snowflake resolve **antes** da geração da consulta.
  - A **classificação inicial** é uma versão mais estruturada do desfecho "precisa de esclarecimento", que na pesquisa não funcionou só com regra no prompt (seção 3.7). A Snowflake usa um **passo dedicado** para isso, o que é coerente com a conclusão da pesquisa de que o que pode sair do prompt deve sair.
  - O salto de 57% para 78% com modelo semântico tem a mesma ordem de grandeza do salto de 68,7% para 92,0% com *briefing*.

### 3.2 Databricks AI/BI Genie

- O administrador cria um *Genie space* com tabelas selecionadas, instruções e exemplos.
- **Trusted assets:** consultas SQL parametrizadas e funções registradas no Unity Catalog, revisadas por especialistas. Quando a resposta usa uma delas, o Genie **sinaliza que a resposta é verificada**. A própria Databricks avisa que essas consultas não são reaproveitadas para perguntas vizinhas.
- **Benchmarks** separados das instruções: um conjunto de perguntas de teste serve para **medir** a acurácia, não para ensinar o sistema. É o mesmo princípio do testset com hash da pesquisa.
- Recomendações explícitas: incluir **só** as tabelas e colunas necessárias e declarar chaves primárias e estrangeiras para o Genie entender as junções.
- **Relação com a pesquisa:** os *trusted assets* equivalem a **funções prontas para as perguntas frequentes**. É uma ideia a considerar para o portal, onde algumas perguntas ("quanto foi pago a X no ano Y") se repetem muito.

### 3.3 Microsoft Fabric data agents e Power BI Copilot

- O agente consulta um **modelo semântico do Power BI**. A configuração *Prep for AI* (esquema simplificado, nomes limpos, instruções sobre termos de negócio) fica **no modelo semântico** e serve a todos os agentes e ao Copilot.
- **Verified Answers:** perguntas frequentes ficam ligadas a visuais validados.
- A documentação diz que a geração de DAX **ignora as instruções do agente** e usa só os metadados e o *Prep for AI*. Ou seja, o contexto que importa fica junto do dado, não no prompt do agente.
- **Relação com a pesquisa:** reforça que o *briefing* deve ser um **artefato do conjunto de dados**, versionado com ele, e não parte do prompt do agente.

### 3.4 Google BigQuery: análise conversacional e agentes de dados

- Perguntas em linguagem natural sobre o BigQuery, com resposta em texto, código e gráfico e com o raciocínio exibido.
- A documentação diz que conversar direto com uma fonte de dados, **sem um agente de dados configurado com contexto e instruções, é menos preciso**. Também alerta para custos inesperados quando as tabelas são grandes.

### 3.5 ThoughtSpot Spotter

- Abordagem diferente: o LLM **não gera SQL**. Ele traduz a pergunta para *search tokens* de um motor de busca relacional próprio, e o motor gera o SQL de forma determinística. A ThoughtSpot argumenta que "LLMs são bons em tradução, não em geração de SQL". Cada mapeamento pergunta → tokens fica guardado para revisão.
- **Relação com a pesquisa:** é a versão comercial da escolha por **ferramentas tipadas em vez de código livre** (seção 3.2 da documentação). O modelo só preenche uma estrutura validada e o cálculo é determinístico.
- **Ressalva:** a alegação de "SQL 100% correto se os tokens estiverem certos" é da empresa.

### 3.6 Camada semântica aberta: dbt MetricFlow e Open Semantic Interchange (OSI)

- Em setembro de 2025, Snowflake, Salesforce, dbt Labs, BlackRock e RelationalAI lançaram o **OSI**, uma especificação aberta em YAML para trocar definições de métricas, dimensões e relações entre ferramentas de BI e **agentes de IA**.
- O dbt abriu o **MetricFlow** (Apache 2.0), que compila definições de métricas no código que as calcula, o que é mais explicável do que gerar SQL livre.
- **Relação com a pesquisa:** se o *briefing* virar um formato estruturado, vale considerar alinhá-lo a um padrão aberto como esse. Isso conversa com o objetivo da proposta de TCC sobre padrões de interoperabilidade (FAIR, DCAT).
- **Ressalva:** as fontes são quase todas da dbt Labs. Há sessões que usam o nome "Apache Ossie", e não confirmei se o projeto foi renomeado.

---

## 4. Empresas de tecnologia: agentes de dados internos

Aqui o problema é o mais parecido com o do portal: **milhares de tabelas, pouca documentação e usuários que não sabem onde está o dado**.

### 4.1 OpenAI: agente de dados interno (2026)

- **Escala:** cerca de 90 mil conjuntos de dados e 1,5 EB, com cerca de 4 mil usuários internos (números de fontes secundárias, que divergem entre si).
- **Principal lição relatada:** o gargalo **não era escrever SQL, era achar a tabela certa e entender o que ela significa**.
- **Seis camadas de contexto** por tabela: histórico de uso (consultas de *dashboards* populares pesam mais que consultas exploratórias), anotações dos donos, **descrições geradas automaticamente a partir do código dos pipelines** (Codex roda à noite em lotes de 100 a 200 tabelas), conhecimento institucional (documentos, conversas), memória de correções anteriores e consultas em tempo de execução.
- Um processo diário **funde as camadas numa única descrição por tabela e gera o *embedding***. Na hora da pergunta, a busca combina **similaridade semântica e correspondência exata de texto**.
- **Curadoria de ferramentas:** cerca de 40 ferramentas levavam a escolhas erradas e respostas conflitantes. Reduziram para **13 ferramentas sem sobreposição**.
- Orientações de alto nível no prompt funcionaram melhor que instruções passo a passo.
- **Relação com a pesquisa:** este é o caso mais relevante para o problema de escala do *briefing*. A OpenAI **gera a descrição de cada tabela automaticamente** com um modelo, a partir de evidências (código, uso, anotações), e a usa tanto para **descoberta** quanto para **contexto**. Ver a seção 7.
- **Ressalva:** não consegui abrir o post original (o acesso foi bloqueado). Os detalhes vêm de resumos de terceiros (ZenML, ByteByteGo), e o post não descreve métricas formais de avaliação.

### 4.2 Uber: QueryGPT

- **Versão 1:** RAG simples (*embedding* da pergunta → tabelas e exemplos de SQL parecidos → LLM). **A acurácia caiu à medida que entravam mais tabelas**, e a busca por similaridade trazia resultados irrelevantes. Esquemas com mais de 200 colunas estouravam o contexto.
- **Versão atual**, com agentes especializados:
  - ***Intent agent*:** classifica a pergunta em um domínio de negócio (*workspace*) e reduz o espaço de busca.
  - ***Table agent*:** propõe as tabelas e **o usuário confirma ou edita**.
  - ***Column prune agent*:** remove colunas irrelevantes para caber no contexto.
- **Avaliação:** um conjunto *golden* de perguntas reais, rodado de duas formas: ponta a ponta e **desacoplado**, em que a intenção e as tabelas corretas são fornecidas para medir cada componente isoladamente. Variações de cerca de 5% entre execuções são tratadas como ruído.
- **Resultados:** cerca de 300 usuários ativos por dia no lançamento limitado, 78% relatando economia de tempo, e o tempo de escrita de uma consulta estimado em cerca de 10 minutos à mão contra cerca de 3 com o QueryGPT.
- **Lições:** LLMs vão melhor em tarefas estreitas. Tabelas e colunas alucinadas continuam sem solução. Perguntas vagas precisam de uma etapa de enriquecimento.
- **Relação com a pesquisa:** a v1 da Uber confirma a decisão da pesquisa de **não usar RAG puro**. A avaliação desacoplada é uma ferramenta útil para quando a seleção de dataset virar um componente real (seção 3.6 da documentação).

### 4.3 LinkedIn: SQL Bot

- Multiagente (LangGraph), com um **grafo de conhecimento** construído a partir de metadados, **logs de consultas históricas**, wikis e código, atualizado periodicamente. Usa clusterização para achar as tabelas relevantes de cada time e um agente "pesquisador" que corrige tabelas e colunas alucinadas.
- **Números honestos:** o artigo técnico (arXiv 2507.14372) relata **53% de respostas corretas ou quase corretas** segundo avaliação de especialistas, enquanto o blog fala em "95% de satisfação". São métricas diferentes, e a diferença entre elas é uma lição de método por si só.

### 4.4 Pinterest: seleção de tabelas por RAG

- Índice vetorial com **resumos gerados para as tabelas** (esquema + consultas recentes) e resumos de consultas históricas. Só as tabelas de "primeira linha" (*top-tier*), já padronizadas, são indexadas. A busca devolve candidatas, um LLM escolhe e **o usuário valida antes da geração de SQL**.
- **Ressalva:** só encontrei resumos de terceiros, não o post original.

---

## 5. Dados públicos: Google Data Commons

É o caso mais parecido em **tipo de dado**: estatísticas públicas de governos e organismos internacionais.

- **DataGemma (2024):** modelos Gemma abertos ligados ao Data Commons por duas técnicas:
  - **RIG** (*Retrieval Interleaved Generation*): o modelo marca cada afirmação estatística e a confere no Data Commons enquanto escreve.
  - **RAG:** busca os números antes e os passa ao modelo.
- **Resultados relatados:** a factualidade subiu de 5–17% para cerca de 58% com RIG. Quando o Data Commons devolvia um número, ele estava certo em cerca de 99% dos casos, **mas as inferências feitas a partir dele estavam erradas em 6–20%**, e **em cerca de 75% dos casos o sistema não conseguiu recuperar dado útil**, às vezes porque o modelo escreveu a consulta errada. O Google tratou os resultados como preliminares.
- **Data Commons MCP Server (set/2025; hospedado no Google Cloud desde fev/2026):** em vez de afinar um modelo, o Google passou a **expor os dados públicos como ferramentas** via MCP, para qualquer agente consultar. A ONE Campaign construiu sobre ele o "ONE Data Agent", para dados de financiamento em saúde.
- **Relação com a pesquisa:** é o argumento externo mais forte para a mudança de rumo da pesquisa. O Google **começou** com modelos ajustados (DataGemma) e **migrou** para "dados como ferramenta" (MCP). Os números do DataGemma também confirmam dois pontos da documentação: (a) o dado recuperado é confiável, mas o modelo erra ao **raciocinar** sobre ele, o que reforça que "o que pode ser calculado por código não fica a cargo do modelo"; (b) o maior gargalo é **achar o dado**.

---

## 6. Saúde

A saúde é o setor em que o problema mais se parece com o do portal e, ao mesmo tempo, o mais regulado. Os dados são tabulares e enormes (prontuários, internações, exames, faturamento), cheios de **códigos** (CID-10, SNOMED, LOINC, códigos de procedimento) que o usuário não conhece. As respostas precisam ser exatas, e o dado de paciente **não pode vazar**. Nessa área há bem mais **avaliação publicada e revisada por pares** do que na indústria.

Há duas famílias de problema, e só a primeira interessa diretamente à pesquisa:

- **Perguntas sobre populações** ("quantas internações por dengue em SP em 2024?"). É o mesmo problema da pesquisa.
- **Perguntas sobre um paciente** ("qual foi a última creatinina deste paciente?"). É um assistente dentro do prontuário: Stanford ChatEHR, Oracle Health Clinical AI Agent. Esse tipo é mencionado só como contexto.

### 6.1 Atropos Health: ChatRWD (evidência de mundo real sob demanda)

- **O que é:** o médico faz uma pergunta clínica em linguagem natural ("pacientes com X tratados com A têm menos Y que os tratados com B?") e o sistema **monta e executa um estudo observacional** sobre bases de prontuários e de faturamento, devolvendo a resposta em minutos. A empresa relata cerca de 5 minutos da pergunta ao estudo no beta.
- **Arquitetura e privacidade:** segundo a empresa, a plataforma (GENEVA OS) **executa as consultas localmente**, onde estão os dados, e **o LLM nunca vê dados de paciente**: ele só ajuda a montar a consulta e o desenho do estudo.
- **Resultado relatado:** num estudo da própria empresa (*preprint* de 2024), LLMs genéricos (ChatGPT, Gemini, Claude) responderam de forma confiável a só **2% a 10%** das perguntas dos médicos. O sistema que consulta os dados respondeu muito mais e com evidência melhor avaliada.
- **Relação com a pesquisa:** é a mesma separação da pesquisa: **o modelo decide o que consultar, o código calcula e o modelo não vê o dado bruto**. Também é a evidência mais direta de que um LLM "respondendo de memória" não serve para perguntas quantitativas, que é o motivo 2 da seção 2 da documentação.
- **Ressalva:** avaliação feita pela própria empresa.

### 6.2 OMOP: um "modelo semântico" padronizado para a saúde inteira

- O **OMOP CDM** (*Common Data Model* da comunidade OHDSI) é um esquema comum e aberto em que hospitais e empresas convertem seus prontuários, com vocabulários padronizados. Uma consulta escrita para o OMOP roda em qualquer instituição que adote o modelo. Empresas como IQVIA, Truveta e Oracle e muitos hospitais trabalham com ele ou com formatos parecidos.
- **LLMs sobre OMOP:**
  - Um estudo no *JMIR Medical Informatics* (2025) converteu critérios de elegibilidade de ensaios clínicos em SQL sobre o OMOP com oito LLMs. **O Llama 3 8B, aberto e pequeno, teve a maior taxa de SQL efetivo (75,8%), acima do GPT-4 (45,3%)**, por alucinar menos. As taxas de alucinação no estudo ficaram entre 21% e 50%.
  - Um trabalho da Bayer (arXiv 2502.21107) gera coortes em **duas etapas**: primeiro o LLM estrutura a lógica de inclusão e exclusão, depois gera o SQL com exemplos recuperados.
  - A Amazon mantém um projeto aberto de *NL2SQL* para OMOP (`amazon-science/nl2sql-omop-cdm`).
- **Relação com a pesquisa:**
  - O OMOP mostra que um **esquema comum** permite reaproveitar consultas e exemplos entre instituições. O portal não tem isso, e cada conjunto é diferente. É um argumento para que o guia do TCC recomende aos publicadores formatos e dicionários padronizados (DCAT, FAIR), porque isso torna os dados **consultáveis por agentes**, não só "abertos".
  - O resultado do Llama 3 8B mostra que, **com um esquema padronizado e conhecido, um modelo pequeno compete com um grande**.

### 6.3 Truveta e Flatiron Health: LLM para *preparar* o dado, não para responder

- **Truveta:** usa o *Truveta Language Model*, construído sobre LLMs abertos com treino adicional em dados clínicos, para **normalizar** dados de prontuário (diagnósticos, medicamentos, exames e notas em texto livre) em dados limpos e codificados. A empresa relata mais de 90% de acurácia. O modelo é treinado para **organizar o dado**, não para responder perguntas.
- **Flatiron Health (oncologia):** usa LLMs para extrair variáveis de prontuários e publicou o **framework VALID** (*Journal of Clinical Oncology Clinical Cancer Informatics*, abr/2026) para validar dados extraídos por IA em três frentes:
  1. métricas por variável contra abstratores humanos;
  2. checagens automáticas de inconsistência interna (por exemplo, eventos fora de ordem);
  3. replicação de resultados clínicos conhecidos.

  Num conjunto de 373 mil pacientes com câncer de próstata, o F1 do LLM ficou cerca de 2% abaixo do dos abstratores humanos.
- **Relação com a pesquisa:**
  - O treino aparece aqui no papel que a seção 2 da documentação previu: **ensinar o modelo a fazer uma tarefa** (normalizar, extrair), não a memorizar o dado.
  - O VALID serve de **modelo de validação para *briefings* gerados automaticamente** (seção 8): conferir campo a campo contra *briefings* feitos à mão, checar inconsistências automaticamente e verificar se o testset continua com a mesma acurácia.

### 6.4 Plataformas e grandes fornecedores

- **IQVIA.ai (com NVIDIA, lançado em março de 2026):** catálogo de agentes sobre os dados da IQVIA, construído com modelos Nemotron e o NeMo Agent Toolkit da NVIDIA. O foco é em processos clínicos e comerciais da indústria farmacêutica. Não encontrei detalhe técnico sobre perguntas em linguagem natural.
- **Oracle Health:** o Clinical AI Agent responde perguntas sobre **um paciente**, dentro do prontuário. Para pesquisa, a Oracle anunciou uma plataforma de dados de 120 milhões de registros longitudinais. Não encontrei um recurso de perguntas sobre populações.
- **ClinQueryAgent (NHS, Reino Unido; arXiv 2605.18768, 2026):** é acadêmico, mas está em uso real dentro de uma plataforma de saúde populacional. Traduz perguntas sobre populações em consultas executáveis, com **subagente dedicado à recuperação de informação** para evitar a degradação em conversas longas. Permite usar LLMs na nuvem **sem que dados de paciente saiam do ambiente seguro**. Tem 128 usuários em 15 unidades e cobre 148 mil pacientes.

### 6.5 Benchmarks da área

- **MedAgentBench (Stanford, 2025):** 300 tarefas escritas por médicos num ambiente de prontuário virtual (FHIR). O melhor modelo (Claude 3.5 Sonnet) teve cerca de 70% de sucesso. Os autores concluem que os agentes **ainda não são confiáveis o suficiente** para operar sozinhos. Um ranking de terceiros lista o Qwen2.5 com 51%.
- **EHRAgent (EMNLP 2024)** e **EHRNavigator (2026, 86% em revisão de prontuário validada por médicos)** são agentes de pesquisa que geram e executam código sobre prontuários.

### 6.6 Brasil

- **DATASUS: UFMG + Dadosfera (2025, em desenvolvimento).** O projeto *"Modelo de Linguagem Natural Brasileiro para Análise de Dados Tabulares do DATASUS"* quer permitir que qualquer cidadão pergunte em português ("quantas internações por dengue em SP em 2024?") e receba resposta estruturada. É **coordenado pelo Prof. Marcos André Gonçalves (DCC/UFMG)**, com subcoordenação do Prof. Altigran Soares da Silva (IComp/UFAM). Tem apoio da Embrapii e do Sebrae, prazo de 12 meses e equipe de 13 pesquisadores. **É o projeto mais parecido com a sua pesquisa que encontrei, e é na mesma universidade.** Pode valer conversar com o grupo, porque os objetivos são quase iguais (dados públicos tabulares, cidadão comum, português). A matéria não diz se o modelo será aberto, pequeno ou treinado.
- **DATASUS: PUCRS/UFRGS (ERAMIA-RS 2025).** É acadêmico, mas muito próximo: um agente em LangGraph com **Llama 3.1-8B** traduz perguntas em português sobre internações do DATASUS para SQL. Teve **82,9% de acurácia de execução** num benchmark de 52 perguntas, caindo para **58,3% nas perguntas complexas**, com raciocínio em várias etapas e várias tabelas.
  - **Contraste com a seção 3.8 da documentação:** no agente da pesquisa, o mesmo Llama 3.1-8B acertou só 6%. A diferença não indica que um dos trabalhos esteja errado. Ela reforça a conclusão da própria pesquisa: com uma interface que o modelo conhece bem (SQL sobre uma tabela única e conhecida), um 8B vai bem. O gargalo é **o formato da interface**, ou seja, os esquemas de ferramenta com uniões discriminadas e referências internas. O preço do SQL é a execução de código livre, que a pesquisa descartou por segurança e auditabilidade.
- **Grupo Fleury:** usa IA generativa (GPT-4o + biblioteca interna de PLN) no *chatbot* do aplicativo, para resumir laudos e para **padronizar e enriquecer bases de dados**. A CEO afirma que a IA mais usada na empresa há dez anos é preditiva (aprendizado de máquina clássico), não generativa. É o mesmo enquadramento da indústria (seção 2.1).
- **Einstein:** IA generativa desenvolvida com médicos da atenção primária na Amazônia para identificar riscos no pré-natal.
- **LGPD:** todos os casos brasileiros citam a LGPD como restrição. É um argumento a favor de **modelos locais**, que deixa a restrição de hardware da pesquisa mais relevante para o setor privado.

### 6.7 O que a saúde acrescenta ao levantamento

1. **"O LLM nunca vê o dado" é uma exigência regulatória, não só uma escolha técnica** (Atropos, ClinQueryAgent). O desenho da pesquisa, em que o modelo só vê resultados de ferramentas, é exatamente o que a saúde precisa.
2. **Padronizar o esquema e os vocabulários deixa o problema mais fácil para modelos pequenos** (OMOP: Llama 3 8B acima do GPT-4).
3. **Códigos são o "AEB × Agência Espacial Brasileira" da saúde.** Ninguém pergunta "CID A90", pergunta "dengue". Mapear termos para códigos é uma etapa central em todos esses sistemas.
4. **Há frameworks maduros de validação** (VALID) que podem ser adaptados para validar o que a pesquisa gerar automaticamente.
5. **Existe um projeto quase igual na UFMG** (DATASUS + Dadosfera), uma oportunidade de diálogo e um trabalho relacionado obrigatório para o TCC.

---

## 7. Padrões que se repetem e onde a pesquisa está

| Padrão do mercado | Quem faz | Situação na pesquisa |
|---|---|---|
| LLM como tradutor/orquestrador; o cálculo fica num sistema determinístico | Todos (Snowflake, ThoughtSpot, AVEVA, Data Commons MCP, OpenAI) | **Já adotado** (ferramentas tipadas, seção 3.2) |
| Não colocar os dados nos pesos do modelo | Google migrou do DataGemma para o MCP; nenhum player de dados tabulares faz *fine-tuning* com os dados | **Já adotado** (seção 2) |
| Camada semântica / contexto por conjunto (modelo semântico, ontologia, grafo) | Snowflake, Microsoft, Cognite, Palantir, Databricks | **Adotado manualmente** (*briefing*); o mercado também começa manual, mas as big techs **automatizam** |
| Geração automática da descrição de cada tabela | OpenAI (Codex sobre o código), LinkedIn (grafo a partir de metadados e logs), Pinterest (resumos por LLM) | **Não adotado**; é a resposta ao "briefing não escala" |
| Seleção de dataset como etapa separada, com busca híbrida (semântica + exata) | OpenAI, Uber, Pinterest, LinkedIn | **Interface criada, implementação pendente** (seção 3.6) |
| Ligar o vocabulário do usuário aos valores armazenados antes de consultar | Snowflake ("relevant literals"), sinônimos no modelo semântico | **Parcial**: comparação tolerante e sugestões *após* falha (seção 3.7) |
| Classificar a pergunta antes (ambígua / sem dados / respondível) num passo dedicado | Snowflake, AVEVA (*guardrail* separado) | **Tentado só via prompt; não passou** (seção 3.7) |
| Respostas verificadas para perguntas frequentes | Databricks (*trusted assets*), Microsoft (*Verified Answers*), Snowflake (*verified queries*) | **Não adotado** |
| Poucas ferramentas, sem sobreposição | OpenAI (de 40 para 13) | **Já adotado** (4 ferramentas), mas a seção 3.8 mostra que **o esquema** delas é o gargalo para modelos pequenos |
| Avaliação com conjunto fixo, separada das instruções, e avaliação por componente | Databricks (benchmarks), Uber (avaliação desacoplada) | **Já adotado** (testset com hash); falta avaliação desacoplada da seleção de dataset |
| Usuário confirma a escolha da tabela | Uber, Pinterest | **Não adotado**; útil quando houver muitos conjuntos |
| Vários modelos ou o modelo certo por tarefa | Snowflake (vários LLMs), Cognite (autoLLM) | Não se aplica à restrição de hardware, mas sugere usar o modelo pequeno só nas etapas em que ele vai bem |
| LLM nunca vê o dado bruto (por privacidade) | Atropos, ClinQueryAgent | **Já adotado** (o modelo só vê resultados de ferramentas) |
| Esquema e vocabulários padronizados entre fontes | OMOP (saúde), OSI (dados corporativos) | Fora do controle da pesquisa (o portal não é padronizado); vira **recomendação do guia** |
| Mapear termos do usuário para códigos ("dengue" → CID A90) | Sistemas sobre OMOP e DATASUS | **Parcial** (mesma lacuna dos "literais relevantes") |
| LLM treinado para *preparar* o dado, com framework de validação | Truveta, Flatiron (VALID) | **Não adotado**; base para gerar e validar *briefings* |

**Conclusão geral:** nenhum player relevante resolve esse problema treinando o modelo com os dados. O consenso do mercado é **dado organizado + camada semântica + LLM como tradutor + cálculo determinístico**. A pesquisa chegou a esse desenho por evidência própria, e as diferenças estão na **escala da camada semântica** e na **descoberta do dado**. Há também um ponto em que a pesquisa vai além do mercado: quase todos os players usam **modelos grandes e proprietários na nuvem**, e não encontrei evidência pública e medida de modelos pequenos e locais fazendo esse trabalho. Os resultados da seção 3.8 (só o Qwen3-8B funciona com o agente; os esquemas de ferramenta são o gargalo) são uma contribuição que o material comercial não oferece. A saúde é a exceção parcial: lá aparecem modelos abertos de 8B com bons resultados (OMOP, DATASUS/PUCRS), sempre com interfaces simples e esquemas padronizados.

---

## 8. O que a pesquisa pode incorporar

Em ordem de relação custo/benefício, considerando o cronograma do TCC:

1. **Gerar o *briefing* automaticamente** (inspirado em OpenAI, LinkedIn e Pinterest). Um modelo, mesmo o próprio Qwen3-8B, lê os metadados do portal, uma amostra das linhas e a distribuição dos valores de cada coluna e escreve o *briefing*. A validação pode ser feita com o testset: comparar a acurácia com o *briefing* manual e com o gerado. Isso ataca diretamente a limitação registrada na seção 3.4.
2. **Usar o *briefing* também para descobrir datasets.** Indexar os *briefings* gerados com busca híbrida (*embedding* + palavra-chave), como OpenAI e Pinterest, resolve a seleção de dataset em escala de portal com o mesmo artefato.
3. **Fazer a ligação entre termos e valores antes de filtrar** (Snowflake). Antes de chamar a ferramenta de filtro, procurar nos valores distintos das colunas categóricas os termos da pergunta ("AEB" → "Agência Espacial Brasileira") e entregar as correspondências ao modelo. É código, não prompt, o que segue o princípio que a pesquisa já adotou.
4. **Classificar a pergunta num passo próprio** (Snowflake/AVEVA), em vez de usar uma regra no prompt principal. É uma chamada curta e estreita ("respondível / ambígua / fora do escopo"), o tipo de tarefa em que até modelos pequenos vão melhor (lição da Uber).
5. **Simplificar os esquemas das ferramentas para modelos pequenos.** O mercado não ajuda aqui porque usa modelos grandes, mas a lição da OpenAI (menos ferramentas e sem sobreposição) e a do Snowflake (esquema lógico simplificado, depois traduzido) apontam para trocar as uniões discriminadas por ferramentas mais planas. A própria seção 3.8 já sugere isso.
6. **Expor o agente ou as ferramentas via MCP** (Google Data Commons). Isso permite que outros clientes e agentes usem os dados do portal e é um bom argumento de soberania e reuso para o guia final.
7. **Medir a seleção de dataset de forma desacoplada** (Uber) quando ela existir: avaliar "achou o conjunto certo?" separadamente de "respondeu certo dado o conjunto certo?".
8. **Validar os *briefings* gerados à maneira do VALID** (Flatiron): comparar campo a campo com uma amostra de *briefings* manuais, checar inconsistências automaticamente (tipos, intervalos, valores que não existem no arquivo) e verificar se a acurácia no testset se mantém.
9. **Usar as tabelas de código como ferramentas.** Muitos conjuntos do portal usam códigos (ação orçamentária, órgão, município IBGE). Quando o conjunto tiver tabela de códigos, uma ferramenta "buscar código por descrição" resolve o mapeamento termo → código no código, como fazem os sistemas de saúde com CID e SNOMED.
10. **Conversar com o projeto DATASUS da UFMG/Dadosfera** (Prof. Marcos André Gonçalves, DCC) e citar o trabalho da PUCRS (Llama 3.1-8B + SQL) como trabalho relacionado. O contraste entre os 82,9% deles e os 6% do Llama no agente da pesquisa é um bom argumento empírico sobre o peso do formato da interface.

---

## 9. Limitações deste levantamento

- A maior parte das fontes é **material das próprias empresas** (blogs, comunicados, documentação). Os números de acurácia são internos e não comparáveis entre si: cada um usa um conjunto de perguntas e um critério próprios. O caso do LinkedIn (53% na avaliação de especialistas contra 95% de "satisfação") mostra como a métrica muda o número.
- O post original da OpenAI não pôde ser lido diretamente. Os detalhes vêm de resumos de terceiros que divergem em alguns números. O mesmo vale para a Pinterest.
- No setor industrial, as alegações sobre agentes e autonomia não têm verificação independente, e não confirmei o estado de cada produto da Siemens em 2026.
- Na indústria, não encontrei casos brasileiros de perguntas em linguagem natural sobre **dados tabulares** (só sobre documentos, como na Petrobras). A ausência pode refletir pouca divulgação, não pouca atividade. Na saúde, os casos brasileiros encontrados (DATASUS) são acadêmicos ou estão em desenvolvimento.
- Saúde: os números da Atropos, da Truveta e da Fleury são das próprias empresas. Do artigo da PUCRS e do ClinQueryAgent li só os resumos, então detalhes de arquitetura (mapeamento de códigos, hardware, modelos usados) não foram verificados. Não consegui confirmar recursos de IA do Epic Cosmos, por isso ele ficou de fora.

---

## 10. Fontes

**Indústria**
- Siemens: [Siemens introduces AI agents for industrial automation (ARC Advisory)](https://www.arcweb.com/blog/siemens-introduces-ai-agents-industrial-automation); [Automation.com](https://www.automation.com/article/siemens-ai-agents-industrial-automation); [Process Excellence Network](https://www.processexcellencenetwork.com/ai/news/siemens-unveils-ai-agents-for-industrial-automation)
- Cognite: [Cognite Atlas AI (produto)](https://www.cognite.com/en/product/atlas); [From Aging to Agent-ing (blog Cognite)](https://resources.cognite.com/blog/from-aging-to-agent-ing-with-cognites-atlas-ai); [Automation.com: major release](https://www.automation.com/article/cognite-major-release-cognite-atlas-ai)
- AVEVA: [AVEVA Industrial AI Assistant (descrição de serviço, PDF)](https://www.aveva.com/content/dam/aveva/documents/legal/service-documents/AVEVA-Industrial-AI-Assistant.pdf); [Documentação](https://docs.aveva.com/bundle/engineering/page/1549950.html)
- AspenTech/Emerson: [Verdict: Emerson launches AspenTech AVA](https://www.verdict.co.uk/emerson-launches-aspentech-ava-ai/); [Processing Magazine](https://www.processingmagazine.com/products/product/55376683/emerson-emerson-introduces-new-industrial-ai-platform)
- Palantir: [Industry AI (blog Palantir)](https://blog.palantir.com/industry-ai-8cd003a81be1); [AIPCon 8 demos](https://blog.palantir.com/inside-the-aipcon-8-demos-transforming-manufacturing-insurance-and-construction-2ef01d53ea96); [Qualcomm e Palantir no edge (ARC)](https://www.arcweb.com/blog/qualcomm-palantir-collaborate-extend-ai-ontology-capabilities-industrial-edge); [Revisão crítica (Lokad)](https://www.lokad.com/review-of-palantir-com)
- Petrobras: [Microsoft News: ferramenta de IA generativa](https://news.microsoft.com/source/latam/company-news-pt-br/petrobras-cria-ferramenta-com-inteligencia-artificial-generativa-para-apoiar-mais-de-100-mil-trabalhadores/?lang=pt-br); [Gartner: Petronemo](https://www.gartner.com/en/conferences/la/cio-brazil/sessions/detail/5969363-Executive-Story-QA-Petrobras-Petronemo--Generative-AI-for-Excellence-in-Industrial-Maintenance)
- SLMs na indústria: [IIoT World](https://www.iiot-world.com/artificial-intelligence-ml/artificial-intelligence/small-language-models-the-factory-ai-infrastructure-for-the-modern-plant-floor/); [TechTarget](https://www.techtarget.com/ai/tip/Why-small-language-models-are-on-the-rise)

**Plataformas de dados**
- Snowflake: [Cortex Analyst: behind the scenes](https://snowflake.com/engineering-blog/snowflake-cortex-analyst-behind-the-scenes); [Evaluating text-to-SQL accuracy](https://snowflake.com/en/engineering-blog/cortex-analyst-text-to-sql-accuracy-bi); [Atlan: Cortex Analyst vs text-to-SQL](https://atlan.com/know/snowflake/cortex-analyst-vs-text-to-sql/)
- Databricks: [What is an AI/BI Genie space](https://docs.databricks.com/genie/index.html); [Trusted assets](https://docs.databricks.com/aws/en/genie/trusted-assets)
- Microsoft: [Fabric data agent + semantic model](https://learn.microsoft.com/fabric/data-science/data-agent-semantic-model); [How to create a data agent](https://learn.microsoft.com/en-us/fabric/data-science/how-to-create-data-agent)
- Google BigQuery: [Análise conversacional](https://docs.cloud.google.com/bigquery/docs/conversational-analytics?hl=pt-br); [Criar agentes de dados](https://docs.cloud.google.com/bigquery/docs/create-data-agents?hl=pt-br)
- ThoughtSpot: [Introducing Spotter](https://www.thoughtspot.com/blog/introducing-spotter-ai-analyst); [Spotter Semantics](https://www.thoughtspot.com/press-releases/thoughtspot-introduces-spotter-semantics-to-bring-trust-and-context-to-enterprise-ai)
- dbt/OSI: [dbt open-sources MetricFlow](https://www.getdbt.com/blog/dbt-labs-affirms-commitment-to-open-semantic-interchange-by-open-sourcing-metricflow); [The OSI spec updates](https://www.getdbt.com/blog/the-osi-spec-updates)

**Empresas de tecnologia**
- OpenAI: [Inside our in-house data agent](https://openai.com/index/inside-our-in-house-data-agent/) (original, não acessado); [ZenML](https://zenml.io/llmops-database/building-a-production-data-agent-for-90000-tables-at-scale); [ByteByteGo](https://blog.bytebytego.com/p/how-openai-built-its-data-agent)
- Uber: [QueryGPT](https://www.uber.com/en-us/blog/query-gpt/)
- LinkedIn: [Text-to-SQL for Enterprise Data Analytics (arXiv 2507.14372)](https://arxiv.org/abs/2507.14372v1); [ZenML](https://www.zenml.io/llmops-database/building-a-production-text-to-sql-assistant-with-multi-agent-architecture)
- Pinterest: [ZenML](https://www.zenml.io/llmops-database/text-to-sql-system-with-rag-enhanced-table-selection); [Wren AI](https://getwren.ai/post/deep-dive-into-how-pinterest-built-its-text-to-sql-solution)

**Dados públicos**
- Google: [DataGemma (blog Google)](https://blog.google/technology/ai/google-datagemma-ai-llm/); [VentureBeat](https://venturebeat.com/ai/datagemma-googles-open-ai-models-mitigate-hallucination-on-statistical-queries); [AIwire](https://aiwire.net/2024/09/18/googles-datagemma-tackles-ai-hallucination); [Data Commons MCP hospedado](https://developers.googleblog.com/access-public-data-insights-faster-data-commons-mcp-is-now-hosted-on-google-cloud/); [InfoQ](https://www.infoq.com/news/2025/10/data-commons-mcp-server)

**Saúde**
- Atropos Health: [Fierce Healthcare: ChatRWD na HLTH24](https://www.fiercehealthcare.com/ai-and-machine-learning/hlth24-atropos-health-unveils-chat-based-ai-co-pilot-real-world-evidence); [Fierce Healthcare: comparação com LLMs](https://www.fiercehealthcare.com/ai-and-machine-learning/atropos-compares-how-well-leading-llms-generate-clinical-evidence); [Business Wire: estudo ChatRWD](https://www.businesswire.com/news/home/20240702832027/en)
- OMOP + LLMs: [JMIR Med Inform 2025: critérios de ensaios → SQL OMOP](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12530336/); [Ziletti et al.: geração de coortes em duas etapas (arXiv 2502.21107)](https://arxiv.org/html/2502.21107v2); [UC Davis: LLaMA 3 8B ajustado](https://escholarship.org/uc/item/0qd3098m); [amazon-science/nl2sql-omop-cdm](https://science.ecosyste.ms/projects/106513)
- Truveta: [Truveta Language Model (anúncio)](https://www.truveta.com/blog/announcement/truveta-language-model/); [Whitepaper (PDF)](https://www.truveta.com/wp-content/uploads/2023/04/Truveta-Language-Model.pdf)
- Flatiron Health: [Publicação do framework VALID no JCO CCI](https://resources.flatiron.com/press/flatiron-health-publishes-first-peer-reviewed-validation-framework-for-ai-extracted-real-world-oncology-data-in-journal-of-clinical-oncology); [Pôster ISPOR 2026 (câncer de próstata)](https://www.ispor.org/heor-resources/presentations-database/presentation-cti/ispor-2026/poster-session-2-4/assessing-quality-of-a-large-language-model-llm-derived-prostate-cancer-pc-real-world-dataset-an-application-of-the-validation-of-accuracy-for-llm-ml-extracted-information-and-data-valid-framework)
- IQVIA: [IQVIA e NVIDIA (press release)](https://www.businesswire.com/news/home/20250113713508/en/IQVIA-and-NVIDIA-Collaborate-to-Transform-Healthcare-and-Life-Sciences-Through-Advanced-Agentic-AI-Solutions); [IQVIA.ai](https://letsdatascience.com/news/iqvia-launches-iqviaai-agentic-ai-platform-with-nvidia-b1ca210d)
- Oracle Health: [Fierce Healthcare](https://www.fiercehealthcare.com/ai-and-machine-learning/oracle-ramps-healthcare-ai-tech-unveils-new-features-patients-prior-auth); [Clinical AI Agent para enfermagem (set/2026)](https://www.oracle.com/news/announcement/oracle-health-clinical-ai-agent-helps-nurses-alleviate-documentation-burden-and-streamline-care-2026-09-14/)
- ClinQueryAgent (NHS): [arXiv 2605.18768](https://arxiv.org/abs/2605.18768)
- Stanford: [ChatEHR (Healthcare IT News)](https://www.healthcareitnews.com/news/new-chatehr-tool-enables-clinical-conversation-stanford); [MedAgentBench (arXiv 2501.14654)](https://arxiv.org/abs/2501.14654); [EHRNavigator (arXiv 2601.10020)](https://arxiv.org/abs/2601.10020v1)
- Brasil: [Saúde Business: UFMG + Dadosfera e DATASUS](https://www.saudebusiness.com/ti-e-inovao/plataforma-de-ia-simplifica-acesso-aos-dados-do-datasus/); [Hoje em Dia](https://www.hojeemdia.com.br/saudeebemestar/ufmg-e-startup-mineira-v-o-criar-ia-para-simplificar-acesso-a-dados-do-sus-1.1090307); [Moraes et al., ERAMIA-RS 2025: interface em linguagem natural para o DATASUS](https://sol.sbc.org.br/index.php/eramiars/article/view/39440); [TI Inside: GenAI no Grupo Fleury](https://tiinside.com.br/14/01/2026/genai-gera-economia-de-r-45-milhoes-e-reduz-falhas-logisticas-no-grupo-fleury/); [InfoMoney: CEO do Fleury](https://www.infomoney.com.br/onde-investir/a-ia-nao-substitui-o-medico-diz-ceo-do-fleury-mas-pode-atuar-de-forma-preditiva/); [Relatório anual Einstein 2024 (PDF)](https://www.einstein.br/DocumentosAcessoLivre/EIN-Relan24-digital-PT-140525_GH2.pdf)

**Benchmark de referência**
- [Spider 2.0 (arXiv 2411.07763)](https://www.arxiv.org/pdf/2411.07763): em tarefas corporativas reais, agentes de ponta resolviam cerca de 17–21% dos problemas, contra mais de 90% no Spider 1.0. Isso mostra a distância entre benchmarks acadêmicos e dados do mundo real.
