#!/usr/bin/env python3
"""loop/rule_gen.py — R1 rule generation harness (FORGE).

Flow (one round):
  1. loop/prompt.py builds the rule-gen prompt from each kernel's R0 evidence bundle.
  2. llm_rulegen.py sends the prompt to the runtime LLM (DeepSeek V4 Flash in the paper), which emits
     forbid/promote rules as JSON
     → rules/R1/proposed.json   (FORGE-internal evidence only; zero HARP leakage).
  3. THIS harness runs the 3-layer guardrail (loop/validate.py) on every proposed rule
     and splits them into accepted / rejected, with a post-mortem.

Outputs (rules/R1/):
  - rules.json     : accepted rules (released to the e-graph next round)
  - rejected.json  : rejected rules + why (the round post-mortem)
"""
from __future__ import annotations
import json, sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (_HERE, _HERE.parent, _HERE.parent.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from validate import validate_rule, kernel_slots, load_cumulative_ok  # noqa: E402

ROUND   = "R1"
OUT_DIR = _HERE / "rules" / ROUND
PROPOSED = OUT_DIR / "proposed.json"


def run(round_tag: str = ROUND):
    rules = json.loads(PROPOSED.read_text())
    slots, ok = kernel_slots(), load_cumulative_ok()
    accepted, rejected = [], []
    for r in rules:
        good, errs = validate_rule(r, slots, ok)
        if good:
            accepted.append(r)
        else:
            rejected.append({**r, "_rejected_because": errs})
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "rules.json").write_text(json.dumps(accepted, indent=2, ensure_ascii=False))
    (OUT_DIR / "rejected.json").write_text(json.dumps(rejected, indent=2, ensure_ascii=False))
    return accepted, rejected


if __name__ == "__main__":
    acc, rej = run()
    print(f"proposed {len(acc)+len(rej)} rules → passed guardrail {len(acc)} / rejected {len(rej)}")
    print(f"\n=== ✅ ACCEPTED ({len(acc)}) → rules/{ROUND}/rules.json ===")
    for r in acc:
        c = r["condition"]
        cs = " ".join(f"{k}={v}" for k, v in c.items() if k != "type")
        print(f"  [{r['kind']:7}] {r['kernel']:14} {c['type']}({cs})  — {r['rationale'][:55]}")
    if rej:
        print(f"\n=== REJECTED ({len(rej)}) → rules/{ROUND}/rejected.json ===")
        for r in rej:
            print(f"  {r['id']:28} {r['_rejected_because'][:1]}")
