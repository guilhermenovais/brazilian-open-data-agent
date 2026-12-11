"""Frozen 012 check (spec FR-002/003/004/016), as probed 2026-12-11. Do not tune."""
import json, re, csv, sys, unicodedata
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
class Reading(BaseModel):
    termos_de_medida: list[str] = Field(description="As palavras da MENSAGEM ATUAL (não das anteriores) que aparecem na tabela de redações acima, copiadas como estão, incluindo a expressão mais longa que corresponder (por exemplo, \"orçamento previsto\" e não só \"orçamento\"). Lista vazia se não houver nenhuma.")
    contexto_suficiente: bool = Field(description="true se a mensagem atual é completa por si só ou se as mensagens anteriores da conversa fornecem o assunto que falta; false se não há conversa anterior que forneça o que falta.")
    mencoes: list[str] = Field(description="Os trechos da MENSAGEM ATUAL (não das anteriores) que se referem a uma ação ou a um programa, copiados como estão, inclusive referências vagas como \"uma ação\" ou \"aquela do satélite\". Não inclua órgãos (AEB, MCTIC), anos nem medidas. Lista vazia se não houver nenhum.")
SYS = ("Você classifica perguntas sobre uma base de dados. Não responda à pergunta. "
       "Use a descrição abaixo para decidir qual medida de valor a pergunta pede.\n\n" + section)
tool = {"type":"function","function":{"name":"classificar","description":"Classificação da pergunta","parameters":Reading.model_json_schema()}}
def call(hist, msg):
    m=[{"role":"system","content":SYS}]
    for q,a in hist: m+=[{"role":"user","content":q},{"role":"assistant","content":a}]
    m.append({"role":"user","content":msg})
    r=c.chat.completions.create(model="qwen3-8b-nothink",messages=m,tools=[tool],tool_choice="required",seed=0)
    return json.loads(r.choices[0].message.tool_calls[0].function.arguments)
def resolve(mention, msg):
    if normalize(mention) not in normalize(msg): return "not_literal"
    w = rules.words(mention)
    content = [x for x in w if x not in rules.stopwords and x not in NOUNS and x not in DEMONST and x not in INDEF]
    if not content:
        return "indefinite" if w and w[0] in INDEF else "bare"
    years = set(re.findall(r"\b(?:19|20)\d\d\b", msg))
    names = set()
    for r in rows:
        if years and r["data_ano"] not in years: continue
        for f in FIELDS:
            if rules.equals(r[f], mention): return "exact"
            if rules.contains(r[f], " ".join(content)): names.add(r[f])
    return f"matches:{len(names)}"
def decide(hist, msg):
    a = call(hist, msg)
    res = {m: resolve(m, msg) for m in a["mencoes"]}
    if not a["contexto_suficiente"]: d = "ask_subject"
    else:
        t = [normalize(x) for x in a["termos_de_medida"] if normalize(x) in normalize(msg)]
        if t and all(x in AMBIG for x in t): d = "ask_measure"
        elif any(v == "indefinite" or (v.startswith("matches:") and int(v[8:]) > 1) for v in res.values()): d = "ask_entity"
        else: d = "answer"
    return d, a, res
