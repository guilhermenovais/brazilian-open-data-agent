"""Briefing-configuration analysis for 011 (T050, T081; FR-014–FR-016, FR-030).

Reads only recorded run files (data/testset_runs/, data/conversation_runs/), the briefing
roots and the generation log, so every number in results.md traces to a run id and this
script (Constitution Principle I). Run from the repository root.

Default mode, the three-configuration evaluation (US2):

    .venv/bin/python specs/011-structured-briefings/analyze_runs.py \\
        --standalone <run-id> <run-id> <run-id> --conversations <run-id> <run-id> <run-id>

Without run ids it takes, for each configuration, the newest run that recorded it. It prints
per run: briefing configuration, fingerprint and accuracy (standalone: correct/total;
conversations: matched scored turns/scored turns); per configuration: the rendered briefing's
size in characters (rendered through the real `BriefingSource`) and in tokens (vLLM
`POST /tokenize`, the evaluated model's own tokenizer); then the FR-016 decision.

FR-016 rule, as applied here: a structured configuration qualifies when, on **both** sets,
it is at most the margin below the Markdown configuration (2 questions standalone, 1 scored
turn conversations; FR-015 fixes these margins as an assumption, not a measured spread).
Among qualifying configurations the best is the one with the most correct answers on both
sets together, then the fewest tokens. No qualifying configuration keeps Markdown.

`--generated` mode, the seed variation of the generator (US4):

    .venv/bin/python specs/011-structured-briefings/analyze_runs.py --generated

Loads `generated/seed{1,2,3}/orcamentos-aeb-csv.yaml` and prints, for each kind of term
(ai_context synonyms, field synonyms, value synonyms, question terms, ambiguities,
cannot_answer items), which items appear in 3/3, 2/3 and 1/3 outputs (compared after
`text_matching.normalize`), each output's size, and the log entry of each seed.
"""

import argparse
import json
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from briefings.loader import load_briefing
from briefings.render import YamlRenderer
from briefings.schema import Briefing
from data_access.text_matching import normalize
from qa_agent.answerer import briefing_source_from
from qa_agent.models import BriefingConfig
from qa_agent.settings import BriefingSettings
from testset_runner.conversation_models import ConversationRun
from testset_runner.models import TestRun

REPO_ROOT = Path(__file__).resolve().parents[2]
FEATURE_DIR = Path(__file__).resolve().parent
STANDALONE_DIR = REPO_ROOT / "data" / "testset_runs"
CONVERSATION_DIR = REPO_ROOT / "data" / "conversation_runs"
GENERATION_LOG = REPO_ROOT / "data" / "logs" / "briefing_generations.jsonl"
DATASET_KEY = "orcamentos-aeb-csv"
STANDALONE_MARGIN = 2
CONVERSATION_MARGIN = 1
SEEDS = (1, 2, 3)

CONFIGURATIONS = [
    BriefingConfig(source="markdown", renderer=None, root="data/briefings_markdown"),
    BriefingConfig(source="structured", renderer="yaml", root="data/briefings"),
    BriefingConfig(source="structured", renderer="markdown", root="data/briefings"),
]


def label(config: BriefingConfig | None) -> str:
    if config is None:
        return "not recorded"
    return f"{config.source}/{config.renderer or '-'} @ {config.root}"


def load_standalone(run_id: str) -> TestRun:
    return TestRun.model_validate_json((STANDALONE_DIR / f"{run_id}.json").read_text())


def load_conversations(run_id: str) -> ConversationRun:
    return ConversationRun.model_validate_json((CONVERSATION_DIR / f"{run_id}.json").read_text())


def newest_by_config(directory: Path, load: Callable[[str], TestRun | ConversationRun]) -> list[str]:
    newest: dict[str, str] = {}
    for path in sorted(directory.glob("*.json")):
        run = load(path.stem)
        if run.briefing is not None:
            newest[label(run.briefing)] = path.stem
    return [newest[label(c)] for c in CONFIGURATIONS if label(c) in newest]


def standalone_score(run: TestRun) -> tuple[int, int]:
    return sum(r.match_status == "matched" for r in run.results), len(run.results)


def conversation_score(run: ConversationRun) -> tuple[int, int]:
    scored = [t for c in run.results for t in c.turns if t.scored]
    return sum(t.status == "matched" for t in scored), len(scored)


def rendered_briefing(config: BriefingConfig) -> str:
    settings = BriefingSettings(
        source=config.source,  # type: ignore[arg-type]
        root=REPO_ROOT / config.root,
        renderer=config.renderer or "yaml",  # type: ignore[arg-type]
    )
    return briefing_source_from(settings).get(DATASET_KEY)


def count_tokens(text: str, base_url: str, model: str) -> int | None:
    """Tokens by the served model's tokenizer, or `None` if the server is not reachable."""
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/tokenize",
        data=json.dumps({"model": model, "prompt": text}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return int(json.load(response)["count"])
    except (urllib.error.URLError, KeyError, ValueError):
        return None


def evaluate(args: argparse.Namespace) -> None:
    standalone_ids = args.standalone or newest_by_config(STANDALONE_DIR, load_standalone)
    conversation_ids = args.conversations or newest_by_config(CONVERSATION_DIR, load_conversations)

    scores: dict[str, dict[str, tuple[int, int]]] = {}
    print("## Runs\n")
    for run_id in standalone_ids:
        run = load_standalone(run_id)
        correct, total = standalone_score(run)
        scores.setdefault(label(run.briefing), {})["standalone"] = (correct, total)
        print(
            f"standalone {run_id}: {label(run.briefing)}; model={run.target.model_name} "
            f"prompt={run.target.prompt_version}; fingerprint={_fingerprints(run.briefing_fingerprints)}; "
            f"{correct}/{total} = {correct / total:.1%}"
        )
    for run_id in conversation_ids:
        run = load_conversations(run_id)
        correct, total = conversation_score(run)
        scores.setdefault(label(run.briefing), {})["conversations"] = (correct, total)
        print(
            f"conversations {run_id}: {label(run.briefing)}; model={run.target.model_name} "
            f"prompt={run.prompt_version}; fingerprint={_fingerprints(run.briefing_fingerprints)}; "
            f"{correct}/{total} scored turns = {correct / total:.1%}"
        )

    print("\n## Briefing size per configuration\n")
    tokens: dict[str, int | None] = {}
    for config in CONFIGURATIONS:
        text = rendered_briefing(config)
        tokens[label(config)] = count_tokens(text, args.base_url, args.model)
        shown = tokens[label(config)] if tokens[label(config)] is not None else "n/a (server down)"
        print(f"{label(config)}: {len(text)} characters, {shown} tokens")

    print("\n## FR-016\n")
    baseline = scores.get(label(CONFIGURATIONS[0]), {})
    if set(baseline) != {"standalone", "conversations"}:
        print("Markdown configuration is missing a run on one of the sets; no decision.")
        return
    qualifying: list[tuple[int, int, BriefingConfig]] = []
    for config in CONFIGURATIONS[1:]:
        mine = scores.get(label(config), {})
        if set(mine) != {"standalone", "conversations"}:
            print(f"{label(config)}: missing a run; not considered")
            continue
        gaps = {
            "standalone": mine["standalone"][0] - baseline["standalone"][0],
            "conversations": mine["conversations"][0] - baseline["conversations"][0],
        }
        ok = gaps["standalone"] >= -STANDALONE_MARGIN and gaps["conversations"] >= -CONVERSATION_MARGIN
        print(
            f"{label(config)}: standalone {gaps['standalone']:+d} questions (margin -{STANDALONE_MARGIN}), "
            f"conversations {gaps['conversations']:+d} scored turns (margin -{CONVERSATION_MARGIN}) → "
            f"{'qualifies' if ok else 'does not qualify'}"
        )
        if ok:
            combined = mine["standalone"][0] + mine["conversations"][0]
            qualifying.append((combined, -(tokens[label(config)] or 0), config))
    if qualifying:
        best = max(qualifying, key=lambda item: (item[0], item[1]))[2]
        print(f"\nDefault per FR-016: {label(best)}")
    else:
        print("\nDefault per FR-016: Markdown stays (no structured configuration qualifies)")


def _fingerprints(fingerprints: list[str] | None) -> str:
    return "not recorded" if fingerprints is None else ",".join(f[:12] for f in fingerprints) or "none"


# -- generated mode --------------------------------------------------------------------


def term_kinds(briefing: Briefing) -> dict[str, set[str]]:
    """Every term of each kind in one briefing, normalized, prefixed by what it belongs to."""
    kinds: dict[str, set[str]] = {k: set() for k in (
        "ai_context synonyms", "field synonyms", "value synonyms", "question terms",
        "ambiguities", "cannot_answer",
    )}
    contexts = [briefing.ai_context] + [d.ai_context for d in briefing.datasets]
    for context in contexts:
        if context is not None:
            kinds["ai_context synonyms"] |= {normalize(s) for s in context.synonyms}
    for dataset in briefing.datasets:
        for field in dataset.fields:
            if field.ai_context is not None:
                kinds["field synonyms"] |= {f"{field.name}: {normalize(s)}" for s in field.ai_context.synonyms}
            for stored, terms in field.value_synonyms.items():
                kinds["value synonyms"] |= {f"{stored} ← {normalize(t)}" for t in terms}
    for term in briefing.question_terms:
        kinds["question terms"] |= {f"{term.field}: {normalize(t)}" for t in term.terms}
    for ambiguity in briefing.ambiguities:
        kinds["ambiguities"] |= {normalize(t) for t in ambiguity.terms}
    kinds["cannot_answer"] |= {normalize(item) for item in briefing.coverage.cannot_answer}
    return kinds


def generated(args: argparse.Namespace) -> None:
    briefings = {
        seed: load_briefing(FEATURE_DIR / "generated" / f"seed{seed}" / f"{DATASET_KEY}.yaml")
        for seed in SEEDS
    }
    print("## Seed variation (items present in k of 3 outputs)\n")
    per_seed = {seed: term_kinds(b) for seed, b in briefings.items()}
    for kind in per_seed[SEEDS[0]]:
        counts = Counter(item for seed in SEEDS for item in per_seed[seed][kind])
        by_k = {k: sorted(item for item, n in counts.items() if n == k) for k in (3, 2, 1)}
        print(f"### {kind}: 3/3={len(by_k[3])}, 2/3={len(by_k[2])}, 1/3={len(by_k[1])}")
        for k in (3, 2, 1):
            if by_k[k]:
                print(f"- {k}/3: " + "; ".join(by_k[k]))
        print()

    print("## Size per output\n")
    for seed, briefing in briefings.items():
        text = YamlRenderer().render(briefing)
        print(f"seed {seed}: {len(text)} characters, {count_tokens(text, args.base_url, args.model)} tokens")

    print("\n## Generation log entries\n")
    entries = [json.loads(line) for line in GENERATION_LOG.read_text().splitlines()] if GENERATION_LOG.exists() else []
    for seed in SEEDS:
        root = f"specs/011-structured-briefings/generated/seed{seed}"
        matching = [e for e in entries if e.get("seed") == seed and (e.get("written_path") or "").startswith(root)]
        if not matching:
            print(f"seed {seed}: no log entry")
            continue
        e = matching[-1]
        dropped = Counter(d["kind"] for d in e["dropped"])
        print(
            f"seed {seed}: {e['validation_result']}; calls={e['model_calls']} retries={e['retries']} "
            f"tokens={e['input_tokens']}+{e['output_tokens']} duration={e['duration_seconds']:.0f}s; "
            f"profile={e['profile_fingerprint'][:12]} output={(e['output_fingerprint'] or '-')[:12]}; "
            f"dropped={dict(dropped)}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--standalone", nargs="*", default=[])
    parser.add_argument("--conversations", nargs="*", default=[])
    parser.add_argument("--generated", action="store_true")
    parser.add_argument("--base-url", default="http://localhost:8000", help="vLLM server root (for /tokenize)")
    parser.add_argument("--model", default="qwen3-8b-nothink", help="served model name (for /tokenize)")
    args = parser.parse_args()
    if args.generated:
        generated(args)
    else:
        evaluate(args)


if __name__ == "__main__":
    main()
