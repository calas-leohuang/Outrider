#!/usr/bin/env python3
"""loop/apply_rules.py — apply validated rules to candidate points (lightweight, NO GNN).

Used by loop/build_round.py to reshape the e-graph candidate set (LOOP_PROTOCOL §4, three-tier):
  - promote → multiplicatively LOWER effective perf (ranked HIGHER) for matching candidates;
  - demote  → multiplicatively RAISE effective perf (ranked LOWER), but NEVER remove — reversible;
  - dedup   → skip designs already synthesised in a prior round (forge.sqlite).
The only HARD prune is physical infeasibility (copies>DSP_CAP), applied by feasibility.filter_feasible,
NOT here — so no learned rule can permanently wall a region.

Pure-stdlib (+ loop/dsl), so it runs under system python and is unit-testable without torch.
`python loop/apply_rules.py` self-tests promote/demote hit-counts on the R0 evidence points.
"""
from __future__ import annotations
import json, sqlite3, sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (_HERE, _HERE.parent, _HERE.parent.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from dsl import eval_condition  # noqa: E402

DB = _HERE.parent / "forge" / "forge.sqlite"
PROMOTE_FACTOR = 0.8    # each promote hit multiplies effective perf by this (lower perf = ranked HIGHER)
# demote = the soft, REVERSIBLE negative of promote (LOOP_PROTOCOL §4). It multiplies effective perf UP
# (ranked LOWER) but never removes the design — so a wrongly-demoted region is still sampled when it is
# locally best (diversity-select), can surface a USABLE counter-example, and self-corrects. Strength
# scales with the rule's independent failure-evidence count (lever ③): 1 supporting failure → 1.1×,
# capped at 1.5× for >=5. Bounded ON PURPOSE: a demote must never act like a hard wall (forbid did, and
# that caused the self-reinforcing region bans this three-tier scheme removes).
DEMOTE_PER_EVIDENCE = 0.1
DEMOTE_MIN, DEMOTE_CAP = 1.1, 1.5


def load_rules(round_tag: str = "R1"):
    """(promote, demote) for this round = learned rules.json + the persistent UG1399 baseline
    PROMOTE prior (R0_BASELINE_PROMOTE, applied EVERY round incl. R0). R0 has no rules.json →
    baseline-only.

    LOOP_PROTOCOL §4 (three-tier): learned rules are PROMOTE (soft up) or DEMOTE (soft down, reversible)
    ONLY. The single HARD forbid — xcu200 copies>DSP_CAP — is physical infeasibility and is applied
    separately (feasibility.filter_feasible), NOT through here, so this function returns no learned-forbid
    list."""
    from dsl import R0_BASELINE_PROMOTE
    rf = _HERE / "rules" / round_tag / "rules.json"
    learned = json.loads(rf.read_text()) if rf.is_file() else []
    promote = list(R0_BASELINE_PROMOTE) + [r for r in learned if r.get("kind") == "promote"]
    demote  = [r for r in learned if r.get("kind") == "demote"]
    return promote, demote


def promote_score(kernel: str, point: dict, promote_rules: list) -> int:
    """How many promote rules match this point (0 = no boost)."""
    s = 0
    for r in promote_rules:
        if r["kernel"] in (None, "*", kernel):
            try:
                if eval_condition(r["condition"], kernel, point):
                    s += 1
            except Exception:
                pass
    return s

def _demote_factor(rule: dict) -> float:
    """Per-rule demote strength from its independent failure-evidence count (lever ③):
    1 key → DEMOTE_MIN (1.1×); >=5 keys → DEMOTE_CAP (1.5×). Sparse-evidence demotes stay gentle."""
    n = len(rule.get("evidence_keys") or []) or 1
    return min(DEMOTE_CAP, max(DEMOTE_MIN, 1.0 + DEMOTE_PER_EVIDENCE * n))

def demote_penalty(kernel: str, point: dict, demote_rules: list) -> float:
    """Product of _demote_factor over matching demote rules (1.0 = none). Multiplies effective perf UP
    (ranked LOWER) but is bounded (<= DEMOTE_CAP per rule), so the design is never removed from the pool."""
    mult = 1.0
    for r in demote_rules:
        if r["kernel"] in (None, "*", kernel):
            try:
                if eval_condition(r["condition"], kernel, point):
                    mult *= _demote_factor(r)
            except Exception:
                pass
    return mult

def effective_perf(perf: float, promote: int, demote_mult: float = 1.0) -> float:
    """GNN-predicted perf re-weighted: promote LOWERS it (ranked higher), demote RAISES it (ranked
    lower). demote_mult is the bounded product from demote_penalty() (1.0 = none)."""
    return perf * (PROMOTE_FACTOR ** promote) * demote_mult

def load_seen() -> set:
    """All (kernel, canonical_key) already synthesised (any round). Dedup target. FORGE-only.
    Empty set if the DB / table doesn't exist yet (fresh R0 from a clean slate)."""
    if not Path(DB).is_file():
        return set()
    con = sqlite3.connect(DB)
    try:
        seen = {(k, ck) for k, ck in con.execute("SELECT kernel, canonical_key FROM synth_results")}
    except sqlite3.OperationalError:        # DB exists but synth_results not created yet
        seen = set()
    finally:
        con.close()
    return seen


if __name__ == "__main__":
    pr, dm = load_rules()
    ED = _HERE.parent / "forge" / "r0_evidence"
    print(f"rules: promote={len(pr)}  demote={len(dm)}")
    print(f"{'kernel':16}{'promote_hits':>14}{'demote_hits':>12}{'max_demote_x':>14}")
    tpm = tdm = 0
    for f in sorted(ED.glob("*.json")):
        if f.name.startswith("_"):
            continue
        b = json.loads(f.read_text()); k = b["kernel"]
        npm = sum(1 for d in b["designs"] if promote_score(k, d["point"], pr))
        ndm = sum(1 for d in b["designs"] if demote_penalty(k, d["point"], dm) > 1.0)
        if npm or ndm:
            mx = max((demote_penalty(k, d["point"], dm) for d in b["designs"]), default=1.0)
            print(f"  {k:16}{npm:>14}{ndm:>12}{mx:>14.2f}")
        tpm += npm; tdm += ndm
    print(f"  {'(on R0 designs)':16}{tpm:>14}{tdm:>12}")
