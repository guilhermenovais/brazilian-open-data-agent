"""Frozen 012 check v2 (option 1), 2026-12-11. Do not tune.

Changes from frozen_rule.py, both decided from held-out set 1's misses before set 2 was run:
- Two calls. The measure/context call is 011's `classify2.py` call, unchanged. A separate
  call extracts only the action/program references.
- Hyphen rule: a name matches if it matches in the standard normalized form or with the
  hyphens between letters removed on both sides ("Infra-Estrutura" ~ "infraestrutura").
"""
import json, re, csv, sys
from typing import Literal
from pydantic import BaseModel, Field
from openai import OpenAI
sys.path.insert(0, "src")
from data_access.text_matching import MatchRules, TextMatchingConfig, normalize
rules = MatchRules.from_config(TextMatchingConfig())
c = OpenAI(base_url="http://localhost:8000/v1", api_key="EMPTY")
brief = open("data/briefings/orcamentos-aeb-csv.md").read()
section = re.search(r"## Qual medida a pergunta pede\n(.*?)(?=\n## )", brief, re.S).group(1)
rows = list(csv.DictReader(open("data/datasets/orcamentos-aeb-csv/dados_gerais/tb_geral.csv")))
FIELDS = ["nome_acao", "nome_programa"]
AMBIG = {"orcamento", "valor do orcamento", "recursos"}
NOUNS = {"acao","acoes","programa","programas","atividade","projeto","iniciativa"}
DEMONST = {"aquela","aquele","essa","esse","nessa","nesse","naquela","naquele","dessa","desse","daquela","daquele","esta","este"}
INDEF = {"uma","um","alguma","algum"}

# Call 1: 011 classify2.py, unchanged.
class MeasureReading(BaseModel):
    termos_de_medida: list[str] = Field(description="As palavras da MENSAGEM ATUAL (não das anteriores) que aparecem na tabela de redações acima, copiadas como estão, incluindo a expressão mais longa que corresponder (por exemplo, \"orçamento previsto\" e não só \"orçamento\"). Lista vazia se não houver nenhuma.")
    assunto_na_mensagem: bool = Field(description="true se a mensagem atual diz sozinha de qual órgão, ação ou programa e de qual período ela fala.")
    contexto_suficiente: bool = Field(description="true se a mensagem atual é completa por si só ou se as mensagens anteriores da conversa fornecem o assunto que falta; false se não há conversa anterior que forneça o que falta.")
    medida: Literal["indicada", "herdada", "ambigua", "nao_se_aplica"] = Field(
        description="indicada: termos_de_medida contém uma redação que indica uma medida; ambigua: termos_de_medida contém só redação ambígua, mesmo que uma medida tenha sido definida antes na conversa; herdada: termos_de_medida está vazia e a medida vem de uma pergunta anterior da conversa; nao_se_aplica: a pergunta não pede um valor.")
SYS1 = ("Você classifica perguntas sobre uma base de dados. Não responda à pergunta. "
        "Use a descrição abaixo para decidir qual medida de valor a pergunta pede.\n\n" + section)
TOOL1 = {"type":"function","function":{"name":"classificar","description":"Classificação da pergunta","parameters":MeasureReading.model_json_schema()}}

# Call 2: references only.
class ReferenceReading(BaseModel):
    mencoes: list[str] = Field(description="Os trechos da MENSAGEM ATUAL (não das anteriores) que se referem a uma ação ou a um programa, copiados como estão, inclusive referências vagas como \"uma ação\" ou \"aquela do satélite\". Não inclua órgãos (AEB, MCTIC), anos nem medidas. Lista vazia se não houver nenhum.")
SYS2 = ("Você analisa perguntas sobre uma base de dados de execução orçamentária organizada em "
        "ações e programas. Não responda à pergunta. Copie da mensagem atual os trechos que se "
        "referem a uma ação ou a um programa.")
TOOL2 = {"type":"function","function":{"name":"extrair","description":"Referências da mensagem","parameters":ReferenceReading.model_json_schema()}}

def _call(sys_prompt, tool, hist, msg):
    m=[{"role":"system","content":sys_prompt}]
    for q,a in hist: m+=[{"role":"user","content":q},{"role":"assistant","content":a}]
    m.append({"role":"user","content":msg})
    r=c.chat.completions.create(model="qwen3-8b-nothink",messages=m,tools=[tool],tool_choice="required",seed=0)
    return json.loads(r.choices[0].message.tool_calls[0].function.arguments)

_HYPHEN = re.compile(r"(?<=\w)-(?=\w)")
def _dehyphen(text): return _HYPHEN.sub("", text)
def _equals(stored, value): return rules.equals(stored, value) or rules.equals(_dehyphen(stored), _dehyphen(value))
def _contains(stored, value): return rules.contains(stored, value) or rules.contains(_dehyphen(stored), _dehyphen(value))

def resolve(mention, msg):
    if normalize(mention) not in normalize(msg): return "not_literal"
    w = rules.words(mention)
    content = [x for x in w if x not in rules.stopwords and x not in NOUNS and x not in DEMONST and x not in INDEF]
    if not content:
        return "indefinite" if w and w[0] in INDEF else "bare"
    query = " ".join(x for x in mention.split() if normalize(x) not in NOUNS | DEMONST | INDEF)
    years = set(re.findall(r"\b(?:19|20)\d\d\b", msg))
    names = set()
    for r in rows:
        if years and r["data_ano"] not in years: continue
        for f in FIELDS:
            if _equals(r[f], mention): return "exact"
            if _contains(r[f], query): names.add(r[f])
    return f"matches:{len(names)}"

def decide(hist, msg):
    a = _call(SYS1, TOOL1, hist, msg)
    if not a["contexto_suficiente"]: return "ask_subject", a, {}
    t = [normalize(x) for x in a["termos_de_medida"] if normalize(x) in normalize(msg)]
    if t and all(x in AMBIG for x in t): return "ask_measure", a, {}
    b = _call(SYS2, TOOL2, hist, msg)
    res = {m: resolve(m, msg) for m in b["mencoes"]}
    if any(v == "indefinite" or (v.startswith("matches:") and int(v[8:]) > 1) for v in res.values()):
        return "ask_entity", a, res
    return "answer", a, res
