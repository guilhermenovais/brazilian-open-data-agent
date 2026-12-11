import json, sys
sys.path.insert(0, sys.argv[1]); from frozen_rule_v3 import decide
print("== held-out set 3 ==")
ok=0; cases=json.load(open("specs/012-measure-ambiguity-check/evidence/entity-heldout-3.json"))["cases"]
for k in cases:
    d,a,res=decide([tuple(h) for h in k["history"]], k["message"]); good=d==k["expected"]; ok+=good
    print("OK " if good else "BAD", k["id"], f"exp={k['expected']:10} got={d:11}", res, a["termos_de_medida"], a["contexto_suficiente"], "|", k["message"])
print(f"held-out: {ok}/{len(cases)}")
print("== held-out sets 1 and 2 (tuning, information only) ==")
for k in json.load(open("specs/012-measure-ambiguity-check/evidence/entity-heldout.json"))["cases"] + json.load(open("specs/012-measure-ambiguity-check/evidence/entity-heldout-2.json"))["cases"]:
    d,a,res=decide([tuple(h) for h in k["history"]], k["message"])
    print("OK " if d==k["expected"] else "BAD", k["id"], d, res, "|", k["message"])
print("== standalone 50 ==")
bad=0
for q in json.load(open("data/testsets/orcamentos-aeb-csv.json")):
    d,a,res=decide([], q["question"]); want="ask_measure" if q.get("expected_outcome")=="needs_clarification" else "answer"
    if d!=want: bad+=1; print("BAD", q["n"], d, res, "|", q["question"][:80])
print("standalone wrong decisions:", bad)
print("== conversations 58 ==")
run=json.load(open("data/conversation_runs/20261211T094901983341Z.json"))
ts={x["id"]:x for x in json.load(open("data/testsets/conversations/orcamentos-aeb-csv-conversations.json"))}
for conv in run["results"]:
    hist=[]
    for t,st in zip(ts[conv["conversation_id"]]["turns"],conv["turns"]):
        d,a,res=decide(hist,t["message"])
        if d!="answer": print(f"{d:12} {conv['category']:26} {conv['conversation_id']} t{st['turn_index']} {res} | {t['message'][:50]}")
        hist.append((t["message"], st["actual_answer"] or ""))
