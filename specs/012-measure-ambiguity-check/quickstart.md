# Quickstart: Validating Feature 012

**Feature**: `012-measure-ambiguity-check` · Contracts:
- [ambiguity check](./contracts/ambiguity-check.md)
- [check resources](./contracts/check-resources.md)
- [paths and records](./contracts/paths-and-records.md)
- [hyphen matching](./contracts/hyphen-matching.md)

## Prerequisites

```bash
. .venv/bin/activate
pip install -e ".[dev]"
curl -s http://localhost:8000/v1/models        # must list qwen3-8b-nothink (seed 0 by default)
export QA_AGENT_MODEL=qwen3-8b-nothink
export QA_AGENT_BASE_URL=http://localhost:8000/v1
export QA_AGENT_API_KEY=EMPTY
unset QA_AGENT_PROMPT_VERSION QA_AGENT_CONVERSATION_PROMPT_VERSION QA_AGENT_AMBIGUITY_CHECK
```

## 1. Deterministic gate (CI)

```bash
pytest tests/contract tests/unit -v
pyright src/
```

Expected: all green, with no model called. The gate includes:
- the rule cases;
- byte-parity of the rendered check calls with the frozen prototype (`test_ambiguity_resources`);
- templated reply without an agent call, failure falls through, and check off;
- **SC-010** path equality over all 50 standalone questions (`test_path_equality`);
- the hyphen cases;
- the one-version settings and env aliases;
- `--no-ambiguity-check` recorded in both run files;
- the FR-015 test-set expectations;
- **SC-008**: every stored run and log line loads (`test_old_records_load`).

Also check that the frozen files are unchanged:

```bash
git diff main -- src/qa_agent/prompts/ data/testsets/orcamentos-aeb-csv.json \
  data/testsets/orcamentos-aeb-csv-10.json src/testset_runner/matcher.py
```

Expected: empty (FR-013, FR-015).

## 2. Parity pre-check (information; before acceptance)

This compares the product check's decisions with frozen v3's on the same inputs (research
R2, R14). It runs the product under `rule="v3"`: the default rule v4 differs from frozen v3
by design (see `evidence/rule-v4-results.txt`).

```bash
python - <<'EOF'
import json, sys
sys.path.insert(0, "specs/012-measure-ambiguity-check/evidence")
from frozen_rule_v3 import decide as frozen_decide
from qa_agent.answerer import QaAgentQuestionAnswerer
from qa_agent.ambiguity import AmbiguityCheckConfig
from qa_agent.ambiguity_check import run_check
from qa_agent.conversation import ConversationTurn
from dataset_selector.capabilities import select_dataset

a = QaAgentQuestionAnswerer("qwen3-8b-nothink", "http://localhost:8000/v1", api_key="EMPTY")
v3 = a._settings.model_copy(update={"ambiguity_check": AmbiguityCheckConfig(rule="v3")})
def product(hist, msg):
    sel = select_dataset(msg, a._selector, a._selection_logger)
    turns = [ConversationTurn(question=q, answer=r or None) for q, r in hist]
    return run_check(msg, history=turns, selection=sel,
                     vocabulary_source=a._vocabulary_source, settings=v3).decision
cases = [([], q["question"], f"#{q['n']}") for q in json.load(open("data/testsets/orcamentos-aeb-csv.json"))]
run = json.load(open("data/conversation_runs/20261211T094901983341Z.json"))
ts = {c["id"]: c for c in json.load(open("data/testsets/conversations/orcamentos-aeb-csv-conversations.json"))}
for conv in run["results"]:
    hist = []
    for t, st in zip(ts[conv["conversation_id"]]["turns"], conv["turns"]):
        cases.append((list(hist), t["message"], f"{conv['conversation_id']} t{st['turn_index']}"))
        hist.append((t["message"], st["actual_answer"] or ""))
for k in json.load(open("specs/012-measure-ambiguity-check/evidence/entity-heldout-3.json"))["cases"]:
    cases.append(([tuple(h) for h in k["history"]], k["message"], k["id"]))
diff = 0
for hist, msg, label in cases:
    f, p = frozen_decide(hist, msg)[0], product(hist, msg)
    if f != p:
        diff += 1; print(f"DIFF {label}: frozen={f} product={p} | {msg[:70]}")
print(f"{diff} differing decisions of {len(cases)}")
EOF
```

Expected: 0 differences. A difference only in `ask_entity`/`answer` on a case that also
flipped between the two frozen runs (see `evidence/frozen-v3-results-run*.txt`) is
reference-call variance. Record it in results.md and continue. Any other difference stops
acceptance: compare the raw requests (system text, tool schema) before going on. Never
change the rule or resources to remove the difference.

## 3. Conversation acceptance pair (SC-001 – SC-007, SC-013)

```bash
T=data/testsets/conversations/orcamentos-aeb-csv-conversations.json
python -m testset_runner.cli run-conversations --testset $T --no-ambiguity-check   # → OFF id
python -m testset_runner.cli run-conversations --testset $T                        # → ON id
export COFF=<off run id> CON=<on run id>
```

Expected: both summaries show `prompt: v4`. One says `Ambiguity check: off`, and the other
says `Ambiguity check: on (rule v4, prompts v1, words pt_v1)` with a decision count line.

Then run the judging helper. It keeps 011's per-run criteria and pairs the runs by check
on/off (research R14):

```bash
python - "$COFF" "$CON" <<'EOF'
import json, re, sys
label = re.compile(r"\b(full|partial|none|needs_clarification)\b|Classifica[çc][ãa]o\s*:", re.I)
amount = re.compile(r"R\$\s*-?\d|\d[.,]\d|\d\s*%")
asks = {"ask_subject", "ask_measure", "ask_entity"}
expect_clar = {("clarification-03", 1), ("clarification-follow-up-01", 2),
               ("fresh-chat-follow-up-01", 1), ("fresh-chat-follow-up-02", 1),
               ("clarification-01", 1), ("clarification-ignored-01", 1),
               ("clarification-insufficient-01", 1), ("clarification-insufficient-01", 2)}
no_clar_cats = ("follow-up-", "standalone-after-unrelated", "long-conversation")
runs = {}
for rid in sys.argv[1:]:
    run = json.load(open(f"data/conversation_runs/{rid}.json"))
    on = bool(run.get("ambiguity_check") and run["ambiguity_check"]["enabled"])
    turns = {(c["conversation_id"], t["turn_index"]): (c["category"], t)
             for c in run["results"] for t in c["turns"]}
    runs[on] = turns
    print(rid, "check", "on" if on else "off", run["prompt_version"], run["testset"]["content_hash"][:12],
          f"match {run['summary']['match_rate']:.1%}", run["summary"]["by_status"])
    print("  clarification-03 t1:", turns[("clarification-03", 1)][1]["agent_outcome"],
          turns[("clarification-03", 1)][1]["status"])
off, on = runs[False], runs[True]
dec = lambda t: (t.get("ambiguity") or {}).get("decision")
print("SC-001 (on)  c-03 t1 matched:", on[("clarification-03", 1)][1]["status"] == "matched")
print("SC-002 (off) c-03 t1 not_matched:", off[("clarification-03", 1)][1]["status"] == "not_matched")
print("SC-003 asks in no-clarification categories:",
      [k for k, (cat, t) in on.items() if cat.startswith(no_clar_cats)
       and (dec(t) in asks or t["agent_outcome"] == "needs_clarification")])
print("SC-004 matched off, not on (excl. expected clarifications):",
      [k for k, (_, t) in off.items() if t["scored"] and t["status"] == "matched"
       and t.get("expected_outcome") != "needs_clarification" and on[k][1]["status"] != "matched"])
print("SC-005 clarification-* amount turns not matched (on):",
      [(k, t["status"]) for k, (cat, t) in on.items()
       if cat.startswith("clarification") and t["expected"] and t["scored"] and t["status"] != "matched"])
print("SC-006 targeted turns not matched (on):",
      [(k, on[k][1]["status"], dec(on[k][1])) for k in sorted(expect_clar) if on[k][1]["status"] != "matched"])
print("SC-007 label hits (on):", [k for k, (_, t) in on.items() if label.search(t["actual_answer"])])
print("SC-007 clarifying replies with an amount (on):",
      [k for k, (_, t) in on.items() if dec(t) in asks and amount.search(t["actual_answer"])])
print("SC-013 ask_entity outside clarification-insufficient-01 (on):",
      [k for k, (_, t) in on.items() if dec(t) == "ask_entity" and k[0] != "clarification-insufficient-01"])
print("check_failed turns (on):", [k for k, (_, t) in on.items() if dec(t) == "check_failed"])
EOF
```

| Criterion | Pass |
|---|---|
| SC-001 | `True` |
| SC-002 | `True` |
| SC-003 | `[]` |
| SC-004 | `[]` |
| SC-005 | `[]` |
| SC-006 | `[]`; also read `clarification-insufficient-01` t2's reply by hand: no amount, no action name |
| SC-007 | both `[]` (check any label hit by hand: it may be a plain Portuguese word) |
| SC-013 (conversations) | `[]` |

Both runs must show the same `content_hash`. `check_failed` turns must be `[]`. If one is
not, read its `failure` and fix the cause; a failed check is not an acceptable acceptance
run.

## 4. Standalone acceptance pair (SC-011 – SC-013)

```bash
S=data/testsets/orcamentos-aeb-csv.json
python -m testset_runner.cli run --testset $S --no-ambiguity-check    # → SOFF id
python -m testset_runner.cli run --testset $S                         # → SON id
python -m testset_runner.cli compare $SOFF $SON
```

Expected: both runs show `Prompt version: v4`. `compare` shows `ambiguity check: off` and
`on`, and no `[newly_failing]` line except possibly `n=49`. That covers **SC-012**: #49
under the check-off run is graded however v4 answers it.

```bash
python - "$SON" <<'EOF'
import json, sys
run = json.load(open(f"data/testset_runs/{sys.argv[1]}.json"))
r49 = next(r for r in run["results"] if r["n"] == 49)
print("SC-011 #49:", r49["agent_outcome"], r49["match_status"], (r49.get("ambiguity") or {}).get("decision"))
print("SC-013 ask_entity:", [r["n"] for r in run["results"] if (r.get("ambiguity") or {}).get("decision") == "ask_entity"])
print("all asks:", [(r["n"], r["ambiguity"]["decision"]) for r in run["results"]
                    if r.get("ambiguity") and r["ambiguity"]["decision"] != "answer"])
EOF
```

Expected:
- `SC-011 #49: needs_clarification matched ask_measure`;
- `SC-013 ask_entity: []`;
- `all asks: [(49, 'ask_measure')]`.

If any criterion in steps 3–4 fails, acceptance fails. The fix is a new resource version,
a briefing change or a rule change, followed by new runs. A rule or reference-call change
needs a fourth held-out set first (spec Assumptions). Never re-run or loosen the grader.
Record all four run ids, the parity output and the tables in `results.md`.

## 5. Old records still load (SC-008)

This is covered by `test_old_records_load` in step 1. For a manual spot check:

```bash
python - <<'EOF'
from pathlib import Path
from testset_runner.models import TestRun
from testset_runner.conversation_models import ConversationRun
from qa_agent.models import AgentRunLogEntry
for p in sorted(Path("data/testset_runs").glob("*.json")):
    r = TestRun.model_validate_json(p.read_text())
    print(p.name, r.target.prompt_version, r.ambiguity_check, r.text_matching and r.text_matching.join_hyphens)
for p in sorted(Path("data/conversation_runs").glob("*.json")):
    r = ConversationRun.model_validate_json(p.read_text()); print(p.name, r.prompt_version, r.ambiguity_check)
print("log lines:", sum(1 for l in open("data/logs/qa_agent_runs.jsonl") if AgentRunLogEntry.model_validate_json(l)))
EOF
```

Expected:
- no exception;
- pre-012 standalone runs print `v2` (or `None` before 008), `None`, and `False` or
  `None`;
- the four new runs print `v4`, a config, and `True`.

## 6. Web UI (SC-009)

```bash
python -m web_ui.cli --port 8001     # vLLM holds port 8000; startup prints "Ambiguity check: on"
```

In a new chat:
1. Send "Qual foi o valor do orçamento da Agência Espacial Brasileira em 2005?".
   - Expected: "Sua pergunta pode se referir a valores diferentes: valor autorizado
     (dotação), valor empenhado, valor liquidado ou valor pago. Qual deles você quer
     saber?"
   - The last line of `data/logs/qa_agent_runs.jsonl` has `"outcome":
     "needs_clarification"`, `"prompt_version": "v4"` and `"decision": "ask_measure"`.
2. Reply "o valor pago". Expected: R$ 131.995.537, outcome `full`, decision `answer`.
3. In a new chat, send "Quero saber quanto foi gasto em uma ação."
   - Expected: "Não ficou claro a qual ação você se refere. Pode informar o nome?",
     decision `ask_entity`.
