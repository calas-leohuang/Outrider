#!/usr/bin/env python3
"""neighbour_menu.py — [looptailor] layer-3 evidence collection: the 1-coordinate
neighbourhood of the current best, enumerated as a pickable menu (N1..Nk).

Why: the algorithmic arm's constructive refinement mechanically sweeps every single-coordinate
variant of the best and that is exactly how it hit gemm-p's PIPE_L0 toggle (x13.8) and
seidel-2d's PIPE_L1=flatten (x1.35) — steps whose payoff has NO prior signal, so a
reason-giving LLM never proposes them. Listing the (small, finite) neighbour set as menu items
turns "sweep the neighbourhood" into a legal, pickable action; the dry-trigger quota in
build_round force-synthesizes unscanned items when a kernel stalls.

A neighbour = the best design with EXACTLY ONE slot changed by one step:
  - __PARA__/__TILE__ slot: the adjacent legal option above / below the current value;
  - __PIPE__ slot: each alternative legal value.
Legality uses the same cross-slot option evaluation as the generator; physically infeasible and
already-synthesized designs are dropped. Light imports only (system python).
"""
from __future__ import annotations
import json
from typing import Dict, List

from egraph_pragma_merlin.feasibility import is_feasible
from egraph_pragma_merlin.ground_truth_db import canonical_key_from_point
from egraph_pragma_merlin.ds_config_loader import load_ds_config, eval_options
from egraph_pragma_merlin.egraph_builder import locate_ds_config


def _norm(v):
    return "NA" if v in ("", None) else v


def build_menu(kernel: str, best_point: Dict, skip_cks: set, n_max: int = 24) -> List[Dict]:
    """[{'id':'N1','slot':..., 'change':'16->32', 'point':{...}, 'canonical_key':...}]"""
    ds = load_ds_config(locate_ds_config(kernel), benchmark_name=kernel)
    names = list(ds.slots.keys())
    base = {s: best_point.get(s, "NA") for s in names}
    entries, seen = [], set()
    for slot, spec in ds.slots.items():
        cur = base[slot]
        ctx = {s: (None if v == "NA" else v) for s, v in base.items() if s != slot}
        try:
            opts = eval_options(spec.options_expr, ctx, names)
        except Exception:                                          # noqa: BLE001
            continue
        cur_v = None if cur == "NA" else cur
        cands = []
        if slot.startswith("__PIPE__"):
            cands = [o for o in opts if o != cur_v]                # every alternative pipe value
        else:
            try:
                iv = 1 if cur_v is None else int(cur_v)
                nums = sorted(int(o) for o in opts)
                if iv in nums:
                    i = nums.index(iv)
                    if i + 1 < len(nums):
                        cands.append(nums[i + 1])                  # one step up
                    if i - 1 >= 0:
                        cands.append(nums[i - 1])                  # one step down
                else:
                    cands = [o for o in (min(nums, default=None), max(nums, default=None)) if o is not None]
            except (ValueError, TypeError):
                continue
        for nv in cands:
            pt = dict(base)
            pt[slot] = _norm("" if nv is None else nv)
            ck = canonical_key_from_point(pt)
            if ck in skip_cks or ck in seen:
                continue
            if not is_feasible(kernel, pt):
                continue
            seen.add(ck)
            entries.append({"slot": slot, "change": f"{cur}->{pt[slot]}", "point": pt, "canonical_key": ck})
            if len(entries) >= n_max:
                break
        if len(entries) >= n_max:
            break
    for i, e in enumerate(entries):
        e["id"] = f"N{i + 1}"
    return entries


def menu_text(entries: List[Dict]) -> str:
    if not entries:
        return ""
    out = ["## Neighbour menu (every legal 1-coordinate variant of several diverse ANCHOR designs —",
           "## the current best, the strongest probe, and structurally distinct alternatives; finite",
           "## and exhaustive up to the cap). A refinement proposal may just pick one:",
           "## {\"neighbour\": \"N5\"} — several picks sweep a neighbourhood in one decision."]
    for e in entries:
        a = f" [anchor: {e['anchor']}]" if e.get("anchor") else ""
        out.append(f"- {e['id']}: {e['slot']} {e['change']}{a}")
    return "\n".join(out)


def save_menu(kernel: str, entries: List[Dict], rdir) -> None:
    from pathlib import Path
    d = Path(rdir) / "neighbour_menu"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{kernel}.json").write_text(json.dumps(entries, indent=1))
