"""Frozen 012 check v3, 2026-12-11. Do not tune.

v2 (frozen_rule_v2.py) plus the fragment guard, decided from held-out set 2's errors before
set 3 was written: a reference that matches several names does not trigger the entity
question when another reference in the same message is identified (exact, or exactly one
name). Indefinite references still always ask.
"""
from frozen_rule_v2 import SYS1, SYS2, TOOL1, TOOL2, AMBIG, _call, resolve, normalize


def _identified(v): return v == "exact" or v == "matches:1"
def _several(v): return v.startswith("matches:") and int(v[8:]) > 1


def decide(hist, msg):
    a = _call(SYS1, TOOL1, hist, msg)
    if not a["contexto_suficiente"]: return "ask_subject", a, {}
    t = [normalize(x) for x in a["termos_de_medida"] if normalize(x) in normalize(msg)]
    if t and all(x in AMBIG for x in t): return "ask_measure", a, {}
    b = _call(SYS2, TOOL2, hist, msg)
    res = {m: resolve(m, msg) for m in b["mencoes"]}
    values = list(res.values())
    if "indefinite" in values:
        return "ask_entity", a, res
    if any(_several(v) for v in values) and not any(_identified(v) for v in values):
        return "ask_entity", a, res
    return "answer", a, res
