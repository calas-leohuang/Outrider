#!/usr/bin/env python3
"""r1_validate.py — 3-layer guardrail for LLM-emitted promote/demote rules (FORGE; LOOP_PROTOCOL §4 three-tier).

  structural   : kind/condition-type/slot/kernel well-formed. Learned kind is promote|demote (a hard
                 `forbid` is reserved for physical infeasibility, applied by the framework, not the LLM;
                 it is still accepted here so the baseline feasibility rule self-test passes).
  isolation    : rule text contains no HARP / baseline / GT / oracle-cycles reference (zero-leakage).
  forbid-safety: a forbid rule must NOT match ANY cumulative-USABLE design (Eq.1). 0 false-positives.
                 (demote skips this — it only re-ranks, never removes, so it can't kill a USABLE design.)

`python r1_validate.py` self-tests: R0 baseline rules all PASS; deliberately-bad rules FAIL.
"""
from __future__ import annotations
import re, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dsl import eval_condition, CONDITION_TYPES, R0_BASELINE_FORBID  # noqa: E402

DB  = HERE.parent / "forge" / "forge.sqlite"            # FORGE's OWN data ONLY (zero-leakage)
EQ1 = ("ret_code='OK' AND perf_cycles IS NOT NULL AND "
       "util_DSP<=1.0 AND util_LUT<=1.0 AND util_BRAM<=1.0 AND util_FF<=1.0")
# Isolation markers = HARP-derived knowledge leaking into a rule. "baseline"/"top-10" alone are
# too generic (our own R0 rationale says "baseline"); the real tell is HARP / ground-truth / GNN
# oracle cycles used as rule evidence.
_HARP_PAT = re.compile(r"\bharp\b|ground.?truth|oracle.?cycles|harp.?top", re.I)


def _point_from_ck(ck: str) -> dict:
    pt = {}
    for tok in ck.strip(".").split("."):
        if "-" in tok:
            n, _, v = tok.partition("-"); pt[n] = v
    return pt

def load_cumulative_ok() -> list:
    """All USABLE (Eq.1) designs so far → [(kernel, point)]. NO HARP."""
    con = sqlite3.connect(DB)
    out = [(k, _point_from_ck(ck))
           for k, ck in con.execute(f"SELECT kernel, canonical_key FROM synth_results WHERE {EQ1}")]
    con.close(); return out

_BEST_CACHE = {}


def load_cumulative_best() -> dict:
    """Per kernel, the [current fastest feasible (Eq.1)] design → {kernel: point}. For demote-safety. NO HARP.

    Difference from load_cumulative_ok: that one is [all] feasible designs (a forbid may kill none);
    this one takes only each kernel's fastest — a demote naturally covers some "feasible but slow"
    designs (that is exactly its job); it is wrong only when it pushes down the kernel's [current best].
    """
    if _BEST_CACHE:
        return _BEST_CACHE
    con = sqlite3.connect(DB)
    best = {}
    for k, ck, cyc in con.execute(
            f"SELECT kernel, canonical_key, perf_cycles FROM synth_results WHERE {EQ1}"):
        if cyc is None:
            continue
        if k not in best or cyc < best[k][0]:
            best[k] = (cyc, _point_from_ck(ck))
    con.close()
    _BEST_CACHE.update({k: v[1] for k, v in best.items()})
    return _BEST_CACHE


def kernel_slots() -> dict:
    con = sqlite3.connect(DB)
    slots: dict = {}
    for k, ck in con.execute("SELECT kernel, canonical_key FROM synth_results"):
        slots.setdefault(k, set()).update(_point_from_ck(ck).keys())
    con.close(); return slots


def _cond_struct_errs(cond: dict, krn, slots: dict) -> list:
    """Recursively validate a condition's type + slot validity (handles nested 'and')."""
    t = (cond or {}).get("type")
    if t not in CONDITION_TYPES:
        return [f"bad condition type: {t!r}"]
    errs = []
    if t == "and":
        subs = cond.get("subs")
        if not isinstance(subs, list) or len(subs) < 2:
            errs.append("'and' needs a list of >=2 subs")
        else:
            for s in subs:
                errs += _cond_struct_errs(s, krn, slots)
    elif "slot" in cond and krn not in (None, "*") and cond["slot"] not in slots.get(krn, set()):
        errs.append(f"slot {cond['slot']!r} not in kernel {krn}")
    return errs


_PARA_TILE = ("__PARA__", "__TILE__")


def _overbroad_forbid_errs(cond: dict) -> list:
    """Reject a STANDALONE PARA/TILE threshold ban (slot_value_ge/le not inside `and`).

    A blanket single-slot ban (e.g. `forbid __PARA__L5 >= 2`) over-extrapolates a multi-factor failure
    into banning a whole parallelism axis — it permanently blocks UNDISCOVERED good regions (e.g. adi
    L5=58 is USABLE with the right partner), which forbid-safety CANNOT catch (the region isn't found
    yet). So a PARA/TILE threshold forbid MUST be an `and` combination of the slots that co-occur in the
    failure (LOOP_PROTOCOL §2). PIPE-mode forbids (slot_value_in) and feasibility (nest_copies_gt) are
    specific enough to stand alone.
    """
    t = (cond or {}).get("type")
    if t in ("slot_value_ge", "slot_value_le") and str(cond.get("slot", "")).startswith(_PARA_TILE):
        return [f"over-broad forbid: standalone {t} on parallelism slot {cond.get('slot')!r} "
                f"blanket-bans the slot (blocks undiscovered good regions; forbid-safety can't see them) "
                f"— must be an `and` combination of the co-occurring failure slots (LOOP_PROTOCOL §2)"]
    return []


def validate_rule(rule: dict, slots: dict, cumulative_ok: list):
    """Return (ok: bool, errors: list[str])."""
    errs = []
    # --- structural ---
    if rule.get("kind") not in ("promote", "demote", "forbid"):
        errs.append("kind must be promote|demote (LOOP_PROTOCOL §4; hard forbid is reserved for "
                    "physical infeasibility, applied by the framework — not LLM-emitted)")
    cond = rule.get("condition") or {}
    krn = rule.get("kernel")
    if krn not in (None, "*") and krn not in slots:
        errs.append(f"unknown kernel: {krn!r}")
    errs += _cond_struct_errs(cond, krn, slots)       # recursive validation (incl. 'and' sub-conditions)
    if rule.get("kind") == "forbid":
        errs += _overbroad_forbid_errs(cond)          # block blanket single-slot parallelism bans (LOOP_PROTOCOL §2)
    if not rule.get("rationale"):
        errs.append("missing rationale")
    # --- isolation (zero-leakage audit) ---
    blob = " ".join(str(rule.get(x, "")) for x in ("id", "rationale"))
    if _HARP_PAT.search(blob):
        errs.append("isolation: references HARP/baseline/GT/oracle-cycles")
    # --- forbid-safety: a forbid rule must not kill any USABLE design ---
    if rule.get("kind") == "forbid" and not errs:
        for k, pt in cumulative_ok:
            if krn in (None, "*", k):
                try:
                    if eval_condition(cond, k, pt):
                        errs.append(f"forbid-safety: would kill a USABLE design in {k}")
                        break
                except Exception as e:
                    errs.append(f"eval error on {k}: {e}"); break
    # --- demote-safety: a demote must not down-rank the kernel's CURRENT BEST design ---
    #   Added 2026-07-31, triggered by R3's self-refutation: from R2's 3 TIMEOUTs R3 learned
    #   dem_symm-opt_l2l3_60_timeout (down-ranking L2>=60 AND L3>=60), yet R3 then found a 1.44x
    #   winner in [the same region] (2167, L2=60 AND L3=60) — the demote had been refuted by our own
    #   real synthesis, but no mechanism removed it: the old auto-removal only checked kind=="forbid".
    #   A stale demote keeps suppressing a region [proven optimal] — pure loss. This adds the symmetric check:
    #   a demote covering "feasible but slow" designs is normal (its purpose); it is wrong only when it hits the kernel's current best.
    #   Like forbid-safety it is re-validated at every phase_rules → the rule set self-corrects with new evidence.
    if rule.get("kind") == "demote" and not errs:
        for k, pt in load_cumulative_best().items():
            if krn in (None, "*", k):
                try:
                    if eval_condition(cond, k, pt):
                        errs.append(f"demote-safety: would down-rank {k}'s current BEST design "
                                    f"(refuted by FORGE's own later synthesis)")
                        break
                except Exception as e:
                    errs.append(f"eval error on {k}: {e}"); break
    return (not errs, errs)

def validate_ruleset(rules: list):
    slots, ok = kernel_slots(), load_cumulative_ok()
    return [{"id": r.get("id"), **dict(zip(("ok", "errors"), validate_rule(r, slots, ok)))}
            for r in rules]


if __name__ == "__main__":
    slots, ok = kernel_slots(), load_cumulative_ok()
    print(f"cumulative USABLE designs (Eq.1): {len(ok)}")
    print("\n=== R0 baseline forbid rules (should all PASS forbid-safety) ===")
    for r in R0_BASELINE_FORBID:
        rule = {"id": r["id"], "kind": "forbid", "kernel": "*",
                "condition": {k: v for k, v in r.items() if k != "id"},
                "rationale": "R0 baseline (xcu200 DSP cap / UG1399 directive-consistency)"}
        good, errs = validate_rule(rule, slots, ok)
        print(f"  {r['id']:36} {'PASS ✓' if good else 'FAIL  '+str(errs)}")
    print("\n=== deliberately bad rules (should all FAIL) ===")
    bad = [
        ("forbid-safety", {"id": "BAD_kill_all", "kind": "forbid", "kernel": "*", "rationale": "x",
                           "condition": {"type": "nest_copies_gt", "threshold": 1}}),
        ("isolation",     {"id": "BAD_leak", "kind": "forbid", "kernel": "3mm",
                           "rationale": "copy the HARP top-10 aggressive shape",
                           "condition": {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 999}}),
        ("structural",    {"id": "BAD_type", "kind": "forbid", "kernel": "3mm", "rationale": "x",
                           "condition": {"type": "made_up_type"}}),
    ]
    for tag, r in bad:
        good, errs = validate_rule(r, slots, ok)
        flag = "PASS(should NOT!)" if good else f"FAIL ({tag})"
        print(f"  {r['id']:14} {flag}  {errs[:1]}")
