#!/usr/bin/env python3
"""family_menu.py — [looptailor] structural-family menu for the round-decision LLM.

Fix for the base LLM loop's weakest spot: multi-slot structural discovery. Without a menu the LLM has to
hand-write complete assignments for S2 and it hit only 2/33 best-improvements in four rounds; the
algorithmic arm's family seeds enumerate whole coupling families (per-depth / per-path
parallel groups with parent-PIPE, pipeline-group flattens) and won fdtd-2d 45x in one round.

Here the SAME zero-leakage constructive rules (source nest structure + generic coupling
rules, no winner names, no external results) enumerate the family candidates, and the menu
is printed into the prompt as F1..Fn. The LLM's S2 proposal becomes {"family": "F3"} — it
picks WHICH structure to really synthesize; the enumeration provides the breadth it cannot
buy with <=5 hand-written points. seed_guard expands the id back to the concrete design.

Menu entries are always designs NOT yet synthesized (skip_cks), so the same family shows a
new factor tier once its big tier was tried (1.0 -> 0.5 -> 0.25), like the family seeds.

Light imports only (runs under the system python of prep/rulegen, no torch).
"""
from __future__ import annotations
import json
from collections import defaultdict
from typing import Dict, List

from egraph_pragma_merlin.feasibility import is_feasible, nest_paths
from egraph_pragma_merlin.ground_truth_db import canonical_key_from_point
from egraph_pragma_merlin.ds_config_loader import enumerate_configs
from egraph_pragma_merlin.rewrite_rules import (
    _options_max, _nearest_option, _slot_int, _rule_para_with_parent_pipe,
    _rule_pipe_group_flatten)


def _norm_point(point: Dict) -> Dict:
    out: Dict = {}
    for k, v in point.items():
        if hasattr(v, "item"):
            try:
                v = int(v.item())
            except Exception:                                  # noqa: BLE001
                pass
        if isinstance(v, float):
            v = int(v)
        if v == "" or v is None:
            v = "NA"
        out[k] = v
    return out


def _deep_candidates(kernel: str, ds, skip_cks: set, n_max: int) -> List[Dict]:
    """Per-depth / per-path / single-loop parallel groups, parent-PIPE variant preferred.
    Same construction as the algorithmic arm's _nest_seed_points, WITHOUT the memory-bound
    gate: the menu is informational — the LLM sees bound_type in the roofline evidence and
    decides; a chosen family still passes the physical guard."""
    try:
        paths = nest_paths(kernel)
        if not paths:
            return []
        base = next(enumerate_configs(ds, max_designs=1))
    except Exception:                                          # noqa: BLE001
        return []
    by_depth = defaultdict(list)
    for p in paths:
        for d, loop in enumerate(p):
            by_depth[d].append(loop)
    singles = [[l] for l in {loop for p in paths for loop in p}]
    groups = [v for v in by_depth.values() if len(v) > 1] + singles + [list(p) for p in paths]

    def _sig(pt):
        return frozenset(k for k, v in pt.items()
                         if k.startswith("__PARA__") and isinstance(v, int) and v > 1)

    cands = []
    for gi, group in enumerate(groups):
        on_pick = off_pick = None
        for frac in (1.0, 0.5, 0.25):
            nc = base.copy()
            changed = False
            for loop in group:
                sn = f"__PARA__{loop}"
                slot = nc.slots.get(sn)
                if slot is None or not getattr(slot, "is_parallel", False):
                    continue
                mx = _options_max(nc, sn, ds)
                if mx is None:
                    continue
                tgt = _nearest_option(nc, sn, ds, max(1, int(round(mx * frac))))
                if tgt is not None and _slot_int(slot) != tgt:
                    slot.value = tgt
                    changed = True
            if not changed:
                continue
            pt_off = _norm_point(nc.to_point())
            if not is_feasible(kernel, pt_off):
                continue
            if on_pick is None:
                for v in (_rule_para_with_parent_pipe(nc, ds) or []):
                    pt_on = _norm_point(v.to_point())
                    if canonical_key_from_point(pt_on) not in skip_cks:
                        on_pick = pt_on
                        break
            if off_pick is None and canonical_key_from_point(pt_off) not in skip_cks:
                off_pick = pt_off
            if on_pick is not None:
                break
        if on_pick is not None:
            cands.append((0, gi, _sig(on_pick), on_pick))
        elif off_pick is not None:
            cands.append((1, gi, _sig(off_pick), off_pick))
    out, seen_sig = [], set()
    for prio, gi, sig, pt in sorted(cands, key=lambda x: (x[0], x[1])):
        if not sig or sig in seen_sig:
            continue
        seen_sig.add(sig)
        out.append(pt)
        if len(out) >= n_max:
            break
    return out


def _flatten_candidates(kernel: str, ds, skip_cks: set, n_max: int) -> List[Dict]:
    try:
        base = next(enumerate_configs(ds, max_designs=1))
        reps = _rule_pipe_group_flatten(base, ds) or []
    except Exception:                                          # noqa: BLE001
        return []
    cands = []
    for c in reps:
        pt = _norm_point(c.to_point())
        if canonical_key_from_point(pt) in skip_cks or not is_feasible(kernel, pt):
            continue
        sig = frozenset(k for k, v in pt.items() if k.startswith("__PIPE__") and v == "flatten")
        if sig:
            cands.append((len(sig), sig, pt))
    cands.sort(key=lambda x: -x[0])
    out, seen_sig = [], set()
    for sz, sig, pt in cands:
        if sig in seen_sig:
            continue
        seen_sig.add(sig)
        out.append(pt)
        if len(out) >= n_max:
            break
    return out


def build_menu(kernel: str, ds, skip_cks: set, n_deep: int = 8, n_flat: int = 4) -> List[Dict]:
    """[{'id': 'F1', 'kind': 'deep-para'|'flatten', 'point': {...}, 'canonical_key': ...}]"""
    entries = []
    for pt in _deep_candidates(kernel, ds, skip_cks, n_deep):
        entries.append({"kind": "deep-para", "point": pt})
    for pt in _flatten_candidates(kernel, ds, skip_cks, n_flat):
        entries.append({"kind": "flatten", "point": pt})
    for i, e in enumerate(entries):
        e["id"] = f"F{i + 1}"
        e["canonical_key"] = canonical_key_from_point(e["point"])
    return entries


def menu_text(entries: List[Dict]) -> str:
    if not entries:
        return ""
    out = ["## Structural-family menu (systematically enumerated from the loop nest; all legal & physically",
           "## feasible & not yet synthesized). An S2 proposal may simply pick one: {\"family\": \"F3\"}.",
           "## Each shows only the non-default slots of the complete design it expands to."]
    for e in entries:
        nz = {k: v for k, v in e["point"].items() if str(v) not in ("1", "NA", "off")}
        out.append(f"- {e['id']} [{e['kind']}]: {json.dumps(nz, separators=(',', ':'))}")
    return "\n".join(out)


def save_menu(kernel: str, entries: List[Dict], rdir) -> None:
    """Persist per-round so seed_guard can expand family ids without recomputing."""
    from pathlib import Path
    d = Path(rdir) / "family_menu"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{kernel}.json").write_text(json.dumps(entries, indent=1))
