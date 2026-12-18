"""Rule v4 on held-out set 4, using the product check (`qa_agent.ambiguity_check.run_check`).

Each case runs the check under rule v3 and rule v4. The measure call is the same under
both, and the server is deterministic (per-request seed, no prefix caching), so a
difference between the columns is the rule's alone. It also runs both rules on the 50
standalone questions, the 58 conversation turns (history from run
20261211T094901983341Z, like the frozen runs) and held-out sets 1-3 (information only).

Run from the repo root with the local vLLM server up:
    .venv/bin/python specs/012-measure-ambiguity-check/evidence/run_rule_v4.py
"""

import json
from pathlib import Path

from dataset_selector.capabilities import select_dataset
from qa_agent.ambiguity import AmbiguityCheckConfig
from qa_agent.ambiguity_check import run_check
from qa_agent.answerer import QaAgentQuestionAnswerer
from qa_agent.conversation import ConversationTurn

EVIDENCE = Path("specs/012-measure-ambiguity-check/evidence")
answerer = QaAgentQuestionAnswerer("qwen3-8b-nothink", "http://localhost:8000/v1", api_key="EMPTY")
SETTINGS = {
    rule: answerer._settings.model_copy(update={"ambiguity_check": AmbiguityCheckConfig(rule=rule)})
    for rule in ("v3", "v4")
}


def check(history: list[tuple[str, str]], message: str, rule: str):
    selection = select_dataset(message, answerer._selector, answerer._selection_logger)
    turns = [ConversationTurn(question=q, answer=a or None) for q, a in history]
    return run_check(
        message, history=turns, selection=selection,
        vocabulary_source=answerer._vocabulary_source, settings=SETTINGS[rule],
    )


def both(history, message):
    v3, v4 = check(history, message, "v3"), check(history, message, "v4")
    assert v3.measure_reading == v4.measure_reading, "the measure call must not depend on the rule"
    return v3, v4


def reading(result) -> str:
    m = result.measure_reading
    refs = [(r.reference, r.kind) for r in result.references or []]
    return f"{m.termos_de_medida} {m.medida} ctx={m.contexto_suficiente} refs={refs}" if m else "no reading"


print("== held-out set 4 (labelled before the run) ==")
cases = json.loads((EVIDENCE / "measure-heldout-4.json").read_text())["cases"]
score = {"v3": 0, "v4": 0}
for case in cases:
    v3, v4 = both([tuple(h) for h in case["history"]], case["message"])
    score["v3"] += v3.decision == case["expected"]
    score["v4"] += v4.decision == case["expected"]
    mark = "OK " if v4.decision == case["expected"] else "BAD"
    print(f"{mark} {case['id']} exp={case['expected']:11} v3={v3.decision:11} v4={v4.decision:11} {reading(v4)} | {case['message']}")
print(f"held-out 4: v3 {score['v3']}/{len(cases)}, v4 {score['v4']}/{len(cases)}")

print("== standalone 50 (want: answer, #49 ask_measure) ==")
wrong = {"v3": 0, "v4": 0}
for q in json.loads(Path("data/testsets/orcamentos-aeb-csv.json").read_text()):
    want = "ask_measure" if q.get("expected_outcome") == "needs_clarification" else "answer"
    v3, v4 = both([], q["question"])
    wrong["v3"] += v3.decision != want
    wrong["v4"] += v4.decision != want
    if v3.decision != want or v4.decision != want:
        print(f"#{q['n']} want={want} v3={v3.decision} v4={v4.decision} {reading(v4)} | {q['question'][:80]}")
print(f"standalone wrong decisions: v3 {wrong['v3']}, v4 {wrong['v4']}")

print("== conversations 58 (non-answer decisions; history from run 20261211T094901983341Z) ==")
run = json.loads(Path("data/conversation_runs/20261211T094901983341Z.json").read_text())
testset = {
    c["id"]: c
    for c in json.loads(Path("data/testsets/conversations/orcamentos-aeb-csv-conversations.json").read_text())
}
for conv in run["results"]:
    history: list[tuple[str, str]] = []
    for turn, stored in zip(testset[conv["conversation_id"]]["turns"], conv["turns"]):
        v3, v4 = both(history, turn["message"])
        if v3.decision != "answer" or v4.decision != "answer":
            flag = "" if v3.decision == v4.decision else "  <- changed"
            print(f"{conv['conversation_id']} t{stored['turn_index']} v3={v3.decision} v4={v4.decision}{flag} | {turn['message'][:60]}")
        history.append((turn["message"], stored["actual_answer"] or ""))

print("== held-out sets 1-3 (spent; information only) ==")
for name in ("entity-heldout.json", "entity-heldout-2.json", "entity-heldout-3.json"):
    ok = {"v3": 0, "v4": 0}
    items = json.loads((EVIDENCE / name).read_text())["cases"]
    for case in items:
        v3, v4 = both([tuple(h) for h in case["history"]], case["message"])
        ok["v3"] += v3.decision == case["expected"]
        ok["v4"] += v4.decision == case["expected"]
        if v3.decision != v4.decision:
            print(f"  {name} {case['id']} exp={case['expected']} v3={v3.decision} v4={v4.decision} | {case['message'][:70]}")
    print(f"{name}: v3 {ok['v3']}/{len(items)}, v4 {ok['v4']}/{len(items)}")
