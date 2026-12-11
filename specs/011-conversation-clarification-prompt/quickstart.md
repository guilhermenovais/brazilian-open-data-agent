# Quickstart: Validating Feature 011

**Feature**: `011-conversation-clarification-prompt` · Contracts:
- [prompt v4](./contracts/prompt-v4.md)
- [conversational prompt version](./contracts/conversation-prompt-version.md)
- [conversation grading](./contracts/conversation-grading.md)

## Prerequisites

```bash
. .venv/bin/activate
pip install -e ".[dev]"
# Local vLLM target used for the 2026-10-23 evidence runs (seed 0 → deterministic):
curl -s http://localhost:8000/v1/models        # must list qwen3-8b-nothink
export QA_AGENT_MODEL=qwen3-8b-nothink
export QA_AGENT_BASE_URL=http://localhost:8000/v1
export QA_AGENT_API_KEY=EMPTY
unset QA_AGENT_CONVERSATION_PROMPT_VERSION      # so the default is what gets tested
```

## 1. Deterministic gate (CI)

```bash
pytest tests/contract tests/unit -v
pyright src/
```

Expected: all green. This includes:
- the v4 rule-provenance tests;
- `conversation_prompt_version` default, validation and env tests;
- `answer_turn` renders and logs v4 by default and v3 when chosen;
- `grade_outcome` and the conversation amount-check cases;
- `run-conversations --prompt-version` and the unknown-version error;
- `test_standalone_unchanged` and the v1 SHA pin, both unchanged (FR-013, SC-007).

No model is called.

## 2. Unknown version fails fast (US4 AC5)

```bash
python -m testset_runner.cli run-conversations \
  --testset data/testsets/conversations/orcamentos-aeb-csv-conversations.json --prompt-version v9
echo $?
```

Expected: `Error: unknown prompt version 'v9' (available: v1, v2, v3, v4).`, exit 1, and no
new file in `data/conversation_runs/`.

## 3. Acceptance runs (SC-001 – SC-006)

Run v3 first, then v4, on the **edited** test set with the same model:

```bash
T=data/testsets/conversations/orcamentos-aeb-csv-conversations.json
python -m testset_runner.cli run-conversations --testset $T --prompt-version v3   # → V3 run id
python -m testset_runner.cli run-conversations --testset $T                       # → V4 run id
export V3=<v3 run id> V4=<v4 run id>
```

Expected: each summary ends with `prompt: v3` or `prompt: v4`.

Then run the judging helper:

```bash
python - "$V3" "$V4" <<'EOF'
import json, re, sys
label = re.compile(r"\b(full|partial|none|needs_clarification)\b|Classifica[çc][ãa]o\s*:", re.I)
changed = {("clarification-03", 1), ("clarification-insufficient-01", 2),
           ("fresh-chat-follow-up-01", 1), ("fresh-chat-follow-up-02", 1),
           ("clarification-follow-up-01", 2)}
no_clar_cats = ("follow-up-", "standalone-after-unrelated", "long-conversation")
runs = {}
for rid in sys.argv[1:]:
    run = json.load(open(f"data/conversation_runs/{rid}.json"))
    turns = {(c["conversation_id"], t["turn_index"]): (c["category"], t)
             for c in run["results"] for t in c["turns"]}
    runs[run["prompt_version"]] = (run, turns)
    print(rid, run["prompt_version"], run["testset"]["content_hash"][:12],
          f"match {run['summary']['match_rate']:.1%}", run["summary"]["by_status"])
    _, c3 = turns[("clarification-03", 1)]
    print("  SC-001/002 clarification-03 t1:", c3["agent_outcome"], c3["status"])
    print("  SC-003 clarifications in follow-up cats:",
          [k for k, (cat, t) in turns.items()
           if cat.startswith(no_clar_cats) and t["agent_outcome"] == "needs_clarification"])
    print("  SC-005 clarification-* amount turns:",
          [(k, t["status"]) for k, (cat, t) in turns.items()
           if cat.startswith("clarification") and t["expected"] and t["scored"]])
    print("  SC-006 label hits:", [k for k, (_, t) in turns.items() if label.search(t["actual_answer"])])
(_, t3), (_, t4) = runs["v3"], runs["v4"]
print("SC-004 matched under v3, not under v4 (unchanged turns):",
      [k for k, (_, a) in t3.items()
       if a["scored"] and k not in changed and a["status"] == "matched"
       and t4[k][1]["status"] != "matched"])
EOF
```

| Criterion | Read from the helper | Pass |
|---|---|---|
| SC-001 | v4 `clarification-03 t1` | `needs_clarification matched` |
| SC-002 | v3 `clarification-03 t1` | `not_matched` |
| SC-003 | v4 clarifications in follow-up categories | `[]` |
| SC-004 | matched under v3, not under v4 | `[]` |
| SC-005 | v4 clarification-* amount turns | every one `matched` |
| SC-006 | v4 label hits | `[]` (check any hit by hand: it may be a plain Portuguese word) |

Both runs must show the same `content_hash`. If any criterion fails, acceptance fails. The
fix is a new prompt version (or a briefing change) and a new pair of runs. Never loosen
the grader or re-run until a run passes (spec Assumptions).

Record both run IDs, the table and any notes in `results.md`.

## 4. Standalone path unchanged (SC-007)

```bash
pytest tests/contract/qa_agent/test_standalone_unchanged.py -v
git diff main -- src/qa_agent/prompts/system_v1.md src/qa_agent/prompts/system_v2.md \
  src/qa_agent/prompts/system_v3.md data/testsets/orcamentos-aeb-csv.json \
  data/testsets/orcamentos-aeb-csv-10.json data/briefings/
```

Expected: the test passes and the diff is empty.

## 5. Stored runs still load (SC-008)

```bash
python - <<'EOF'
import json
from pathlib import Path
from testset_runner.conversation_models import ConversationRun
from qa_agent.models import AgentRunLogEntry
for p in sorted(Path("data/conversation_runs").glob("*.json")):
    r = ConversationRun.model_validate_json(p.read_text()); print(p.name, r.prompt_version)
n = sum(1 for line in open("data/logs/qa_agent_runs.jsonl") if AgentRunLogEntry.model_validate_json(line))
print("log lines loaded:", n)
EOF
```

Expected: no exception. The four 2026-10-23 runs print `v3`.

## 6. Web UI spot check (US1)

```bash
python -m web_ui.cli --port 8001     # vLLM holds port 8000
```

In a new chat, send "Qual foi o valor do orçamento da Agência Espacial Brasileira em
2005?".

Expected:
- the reply is a Portuguese question offering valor autorizado / empenhado / liquidado /
  pago, with no amounts;
- the last line of `data/logs/qa_agent_runs.jsonl` has `"outcome": "needs_clarification"`
  and `"prompt_version": "v4"`.

Then reply "o valor pago". Expected: R$ 131.995.537 and outcome `full`.
