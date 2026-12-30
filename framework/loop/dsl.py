#!/usr/bin/env python3
"""r1_dsl.py — pragma-config rule DSL (FORGE / R1).

A *closed-enum* condition language over a design's pragma point, plus an
evaluator. Reused for THREE things:
  (a) coverage annotation — which R0 failures are already caught by the R0
      baseline forbid rules (uncaught = the R1 learning target);
  (b) forbid-safety validation — does an LLM-emitted forbid rule kill a
      known-good (USABLE) design? (must be 0);
  (c) applying validated rules to the e-graph candidate set (R1 builder).

Zero-leakage: grounded ONLY in kernel-source nest structure + xcu200 DSP cap
(UG1399 / datasheet). NO HARP GT, NO answers from any other run.

Run `python r1_dsl.py` to annotate every forge/r0_evidence/<kernel>.json with
per-design `covered_by` + kernel-level `uncaught_failures`.
"""
from __future__ import annotations
import json, sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent                 # .../synthesis_loop
# [FORGE-CoGNN] In this copy egraph_pragma_merlin lives in HERE.parent (=forge_cognn/), not parent.parent (=baselines/)
sys.path.insert(0, str(HERE.parent))
from egraph_pragma_merlin.feasibility_probe import find_src, parse_nests, DSP_CAP  # noqa: E402
from egraph_pragma_merlin.feasibility import eff_parallel                          # noqa: E402  (incl. pipeline auto-unroll, timeout axis)

EVIDENCE_DIR = HERE.parent / "forge" / "r0_evidence"

# --- nest structure cache --------------------------------------------------
_NESTS: dict[str, list] = {}
def _nests(kernel: str) -> list:
    if kernel not in _NESTS:
        src = find_src(kernel)
        _NESTS[kernel] = parse_nests(src) if src else []
    return _NESTS[kernel]

def _tree(leaves: list):
    children, parent, allnodes = {}, {}, set()
    for lf in leaves:
        p = lf["path"]
        for a, b in zip(p, p[1:]):
            children.setdefault(a, set()).add(b); parent[b] = a; allnodes.update([a, b])
        allnodes.update(p)
    leafset = {lf["path"][-1] for lf in leaves}
    roots = {lf["path"][0] for lf in leaves}
    return children, parent, leafset, roots

def split_point(point: dict):
    """point dict (keys like __PARA__L0 / __PIPE__L0 / __TILE__L0) → (para,pipe,tile) by loop label."""
    para, pipe, tile = {}, {}, {}
    for k, v in point.items():
        if k.startswith("__PARA__"):
            try: para[k[8:]] = int(v)
            except (ValueError, TypeError): para[k[8:]] = 1
        elif k.startswith("__PIPE__"):
            pipe[k[8:]] = v
        elif k.startswith("__TILE__"):
            tile[k[8:]] = v
    return para, pipe, tile


# --- condition evaluator (closed enum) -------------------------------------
CONDITION_TYPES = {
    "nest_copies_gt", "eff_parallel_gt", "multi_flatten_same_nest", "ancestor_flatten_descendant_off",
    "inner_para_ge_sibling_off", "inner_para_ge", "slot_value_ge", "slot_value_le", "slot_value_in",
    "and",   # combination: hits only when all sub-conditions hold (separates kernels where good/bad share a slot and differ only in combination)
}

def eval_condition(cond: dict, kernel: str, point: dict) -> bool:
    para, pipe, tile = split_point(point)
    leaves = _nests(kernel)
    t = cond["type"]

    if t == "nest_copies_gt":                  # PARA product along any nest path > threshold (DSP resource monster; resource axis)
        thr = cond["threshold"]
        for lf in leaves:
            p = 1
            for L in lf["path"]: p *= int(para.get(L, 1))
            if p > thr: return True
        return False

    if t == "eff_parallel_gt":                 # effective parallelism (incl. inner loops auto-unrolled by pipeline) > threshold → scheduling explosion/timeout
        return eff_parallel(kernel, point) > cond["threshold"]   # timeout axis (same formula as the R0 hardness ceiling)

    if t == "multi_flatten_same_nest":         # >=count PIPE=flatten in the same nest tree
        cnt = cond.get("count", 2)
        _, parent, _, _ = _tree(leaves)
        def root_of(L):
            while L in parent: L = parent[L]
            return L
        by_root: dict = {}
        for L, v in pipe.items():
            if v == "flatten": by_root.setdefault(root_of(L), []).append(L)
        return any(len(v) >= cnt for v in by_root.values())

    if t == "ancestor_flatten_descendant_off": # ancestor flatten + descendant PIPE=off
        children, _, _, _ = _tree(leaves)
        flat = [L for L, v in pipe.items() if v == "flatten"]
        off = {L for L, v in pipe.items() if v == "off"}
        for f in flat:
            stack = list(children.get(f, []))
            while stack:
                d = stack.pop()
                if d in off: return True
                stack += list(children.get(d, []))
        return False

    if t == "inner_para_ge_sibling_off":       # innermost PARA>=value + sibling PIPE=off
        val = cond["value"]
        children, parent, leafset, _ = _tree(leaves)
        off = {L for L, v in pipe.items() if v == "off"}
        for L in leafset:
            if int(para.get(L, 1)) >= val:
                par = parent.get(L)
                if par and any(s in off for s in (children.get(par, set()) - {L})):
                    return True
        return False

    if t == "inner_para_ge":                   # any innermost (leaf) loop PARA>=value (UG1399 UG-K3 inner-parallelism prior)
        val = cond["value"]                    # for PROMOTE: reward parallelism on inner loops (resource-bounded) rather than outer replication
        _, _, leafset, _ = _tree(leaves)
        return any(int(para.get(L, 1)) >= val for L in leafset)

    if t == "slot_value_ge":
        try: return int(point.get(cond["slot"])) >= cond["value"]
        except (ValueError, TypeError): return False
    if t == "slot_value_le":
        try: return int(point.get(cond["slot"])) <= cond["value"]
        except (ValueError, TypeError): return False
    if t == "slot_value_in":
        return str(point.get(cond["slot"])) in {str(x) for x in cond["values"]}
    if t == "and":                                    # hits only when all sub-conditions hold
        return all(eval_condition(s, kernel, point) for s in cond["subs"])

    raise ValueError(f"unknown condition type: {t!r}")


# --- R0 baseline forbid rules (UG1399 + datasheet; validated vs real synthesis, zero-leakage) ------
# NOTE: only R0_feasibility is applied LIVE (via feasibility.filter_feasible). The 3 UG1399
# structural rules are USED ONLY for coverage-annotation below — an audit on our own
# synthesis showed each of them hits real USABLE designs (stencil 8074, syrk 30409, fdtd-2d-large,
# jacobi-2d, adi), so they would FAIL forbid-safety and are NOT hard-forbidden. UG1399 knowledge
# belongs on the PROMOTE side (see R0_BASELINE_PROMOTE), not the hard-forbid side.
R0_BASELINE_FORBID = [
    {"id": "R0_feasibility",                  "type": "nest_copies_gt", "threshold": DSP_CAP},
    {"id": "R0_ug_R1_inner_para_sibling_off", "type": "inner_para_ge_sibling_off", "value": 8},
    {"id": "R0_ug_R2_double_flatten",         "type": "multi_flatten_same_nest", "count": 2},
    {"id": "R0_ug_R3_flatten_outer_off_inner","type": "ancestor_flatten_descendant_off"},
]

# --- R0 baseline PROMOTE prior — INTENTIONALLY EMPTY (zero-leakage) -------------------------
# We tried baking in UG1399 UG-K3 ("prefer inner-loop parallelism") as a global promote. A 2026-06
# offline calibration on our own synthesis REFUTED it as a general rule:
#   - naive `inner_para_ge` boosts TIMEOUT designs MORE than USABLE (avg 1.28 vs 1.10) — the all-max
#     designs parallelize inner loops too, so a pure inner boost promotes the timeout-prone ones;
#   - the careful "inner-heavy, outer-serial" form fires on only 5/20 kernels' BEST design — the
#     other 15 (2mm, correlation, covariance, syrk, gemm-p, mvt, …) have OUTER or MIXED optima.
# Conclusion: "inner is typically better" (UG1399) does NOT hold under the min-cycles objective on
# this suite, so a GLOBAL inner-loop promote would hurt the majority. The right mechanism for
# inner-vs-outer is the PER-KERNEL LEARNED promote (R1+ learns each kernel's own best structure from
# its own USABLE designs) — kept here empty so no global heuristic overrides that. The `inner_para_ge`
# DSL primitive remains available for a per-kernel learned rule where a kernel's data warrants it.
R0_BASELINE_PROMOTE = []

def coverage(kernel: str, point: dict) -> list[str]:
    """Which R0 baseline forbid rules catch this design. [] = uncaught = R1 target."""
    hits = []
    for r in R0_BASELINE_FORBID:
        cond = {k: v for k, v in r.items() if k != "id"}
        try:
            if eval_condition(cond, kernel, point): hits.append(r["id"])
        except Exception:
            pass
    return hits


# --- annotate the evidence bundles -----------------------------------------
def annotate_all(evidence_dir=None) -> dict:
    ed = evidence_dir or EVIDENCE_DIR
    summary = {}
    for f in sorted(ed.glob("*.json")):
        if f.name.startswith("_"): continue
        b = json.loads(f.read_text())
        k = b["kernel"]
        uncaught = []
        for d in b["designs"]:
            cov = coverage(k, d["point"]) if d["outcome"] != "USABLE" else []
            d["covered_by"] = cov
            if d["outcome"] != "USABLE" and not cov:
                uncaught.append({"outcome": d["outcome"], "canonical_key": d["canonical_key"],
                                 "root_cause_hint": d["root_cause_hint"]})
        b["uncaught_failures"] = uncaught          # = what R1 should learn
        f.write_text(json.dumps(b, indent=2, ensure_ascii=False))
        nf = sum(1 for d in b["designs"] if d["outcome"] != "USABLE")
        summary[k] = {"n_fail": nf, "n_caught": nf - len(uncaught), "n_uncaught": len(uncaught)}
    return summary


if __name__ == "__main__":
    import argparse
    _ap = argparse.ArgumentParser(); _ap.add_argument("--round", default="R0")
    _r = _ap.parse_args().round
    s = annotate_all(HERE.parent / "forge" / f"{_r.lower()}_evidence")
    print(f"{'kernel':16}{'#fail':>7}{'#caught(R0rules)':>16}{'#uncaught(R1tgt)':>18}")
    tot_f = tot_c = tot_u = 0
    for k, v in sorted(s.items()):
        print(f"{k:16}{v['n_fail']:>7}{v['n_caught']:>16}{v['n_uncaught']:>18}")
        tot_f += v["n_fail"]; tot_c += v["n_caught"]; tot_u += v["n_uncaught"]
    print(f"{'TOTAL':16}{tot_f:>7}{tot_c:>16}{tot_u:>18}")
    print(f"\n→ R0 baseline rules cover {tot_c}/{tot_f} failures; {tot_u} uncaught remain = R1 self-learning targets")
