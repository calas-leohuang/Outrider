#!/usr/bin/env python3
"""seed_guard.py — [looptailor] guard rails for LLM seed proposals (the tool-verified part of the loop).

Reads  rules/R{n}/seeds_proposed.json   {kernel: [{"point":{...}, "strategy":..., "rationale":...}, ...]}
Writes rules/R{n}/seeds_validated.json  {kernel: [{"point": <normalized>, "canonical_key", "strategy", "rationale"}]}
       rules/R{n}/seeds_rejected.json   {kernel: [{... , "_rejected_because": [...]}]}

Check slot legality, physical limits, previous failures, and duplicates.
A rejected proposal is recorded with its reason. At most five proposals
per kernel pass by default.

    python loop/seed_guard.py --round R2
"""
from __future__ import annotations
import argparse, json, os, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from egraph_pragma_merlin.ground_truth_db import canonical_key_from_point      # noqa: E402
from egraph_pragma_merlin.ds_config_loader import load_ds_config, eval_options  # noqa: E402
from egraph_pragma_merlin.egraph_builder import locate_ds_config               # noqa: E402
from egraph_pragma_merlin.feasibility import is_feasible                       # noqa: E402

DB_PATH = ROOT / "forge" / "forge.sqlite"
N_MAX = int(os.environ.get("FORGE_LLM_N_SEEDS", "5"))


def _norm_value(slot: str, v):
    """LLM value → canonical type: ints for PARA/TILE, '' / 'off' / 'flatten' for PIPE."""
    if slot.startswith("__PIPE__"):
        s = "" if v in (None, "", "NA", "na", "on", "ON") else str(v).strip()
        return s
    if isinstance(v, bool):
        raise ValueError(f"{slot}: boolean is not a factor")
    if isinstance(v, str):
        v = v.strip()
        if v in ("", "NA"):
            raise ValueError(f"{slot}: missing factor")
        v = int(float(v))
    return int(v)


def _catalog_form(pt: dict) -> dict:
    """Same normalization as build_designs_round0._norm_point: '' → 'NA', ints stay ints."""
    return {k: ("NA" if v == "" else v) for k, v in pt.items()}


def _dominates(pt: dict, bad_pt: dict) -> bool:
    """[looptailor] element-wise 'at least as aggressive as a known-bad design':
    every PARA/TILE factor >= the bad design's AND every PIPE slot identical. This is a heuristic.
    Changes to array partitioning can make a more parallel design feasible."""
    ge = False
    for s, bv in bad_pt.items():
        pv = pt.get(s)
        if s.startswith("__PIPE__"):
            if str(pv) != str(bv):
                return False
        else:
            try:
                pi, bi = int(pv), 1 if bv in ("NA", "") else int(bv)
            except (TypeError, ValueError):
                return False
            if pi < bi:
                return False
            if pi > bi:
                ge = True
    return ge


def validate_kernel(kernel: str, proposals: list, synthesized: set, menu=None, bad=None, nmenu=None):
    ds = load_ds_config(locate_ds_config(kernel), benchmark_name=kernel)
    names = list(ds.slots.keys())
    menu = {e["id"]: e["point"] for e in (menu or [])}
    nmenu = {e["id"]: e["point"] for e in (nmenu or [])}     # [looptailor] neighbour menu
    accepted, rejected, seen = [], [], set()
    for prop in proposals:
        errs = []
        raw = (prop or {}).get("point") or {}
        fam = (prop or {}).get("family")
        nbr = (prop or {}).get("neighbour")
        if fam and not raw:                                  # [looptailor] menu pick → concrete design
            if str(fam) in menu:
                raw = menu[str(fam)]
            else:
                rejected.append({**(prop or {}), "_rejected_because": [f"unknown family id {fam!r}"]}); continue
        if nbr and not raw:                                  # [looptailor] neighbour pick → concrete design
            if str(nbr) in nmenu:
                raw = nmenu[str(nbr)]
            else:
                rejected.append({**(prop or {}), "_rejected_because": [f"unknown neighbour id {nbr!r}"]}); continue
        if not isinstance(raw, dict):
            rejected.append({**(prop or {}), "_rejected_because": ["point is not an object"]}); continue
        pt = {}
        for slot in names:
            if slot not in raw:
                errs.append(f"missing slot {slot}"); continue
            try:
                pt[slot] = _norm_value(slot, raw[slot])
            except Exception as e:                                       # noqa: BLE001
                errs.append(f"bad value for {slot}: {e}")
        extra = [s for s in raw if s not in names]
        if extra:
            errs.append(f"unknown slots {extra}")
        if not errs:
            for slot, spec in ds.slots.items():
                ctx = {s: v for s, v in pt.items() if s != slot}
                try:
                    opts = eval_options(spec.options_expr, ctx, names)
                except Exception as e:                                   # noqa: BLE001
                    errs.append(f"{slot}: options eval failed ({e})"); continue
                if pt[slot] not in opts:
                    errs.append(f"{slot}={pt[slot]!r} not legal here (allowed {opts})")
        if not errs:
            try:
                if not is_feasible(kernel, pt):
                    errs.append("physical guard: copies>DSP_CAP or IR>IR_MAX")
            except Exception as e:                                       # noqa: BLE001
                errs.append(f"feasibility check failed ({e})")
        if not errs and bad:                                 # [looptailor] 4th gate: experience dominance
            cf = _catalog_form(pt)
            for bad_pt, kind in bad:
                if _dominates(cf, bad_pt):
                    nz = {k: v for k, v in bad_pt.items() if str(v) not in ("1", "NA", "off")}
                    errs.append(f"dominates a {kind} design of this kernel "
                                f"({json.dumps(nz, separators=(',', ':'))[:70]}) — strictly more "
                                f"parallelism with the same pipelining cannot do better")
                    break
        if not errs:
            ck = canonical_key_from_point(_catalog_form(pt))
            if ck in synthesized:
                errs.append("already synthesized")
            elif ck in seen:
                errs.append("duplicate within proposals")
        if errs:
            rejected.append({**prop, "_rejected_because": errs}); continue
        if len(accepted) >= N_MAX:
            rejected.append({**prop, "_rejected_because": [f"over the per-kernel cap of {N_MAX}"]}); continue
        seen.add(ck)
        accepted.append({"point": _catalog_form(pt), "canonical_key": ck,
                         "strategy": prop.get("strategy", "?"), "rationale": prop.get("rationale", "")})
    return accepted, rejected


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--round", required=True)
    a = ap.parse_args()
    rdir = HERE / "rules" / a.round
    src = rdir / "seeds_proposed.json"
    if not src.is_file():
        print(f"no {src} — nothing to validate"); return 0
    proposed = json.loads(src.read_text())
    synthesized, bad_by_k = set(), {}
    if DB_PATH.is_file():
        con = sqlite3.connect(DB_PATH)
        synthesized = {(k, ck) for k, ck in con.execute("select kernel, canonical_key from synth_results")}
        # [looptailor] known-bad designs (this kernel's own runs): timeout / util>100% overflow
        status = {}
        for k, ck, pc, rc, vb, vd, vl, vf in con.execute(
                "select kernel, canonical_key, perf_cycles, ret_code, util_BRAM, util_DSP, util_LUT, util_FF "
                "from synth_results"):
            mu = max([x for x in (vb, vd, vl, vf) if x is not None] or [0])
            if rc == "TIMEOUT":
                status[(k, ck)] = "timed-out"
            elif pc and mu > 1.0:
                status[(k, ck)] = "DSP/resource-overflowed"
        import glob
        for cf in sorted(glob.glob(str(HERE.parent / "forge" / "designs_round*_forge.json"))):
            for d in json.loads(Path(cf).read_text()):
                kind = status.get((d["kernel"], d["canonical_key"]))
                if kind:
                    bad_by_k.setdefault(d["kernel"], []).append((d["pragma_dict"], kind))
    acc_all, rej_all, n_acc, n_rej = {}, {}, 0, 0
    menu_dir = rdir / "family_menu"
    for kernel, props in sorted(proposed.items()):
        own = {ck for (k, ck) in synthesized if k == kernel}
        mf = menu_dir / f"{kernel}.json"
        menu = json.loads(mf.read_text()) if mf.is_file() else []
        nf = rdir / "neighbour_menu" / f"{kernel}.json"
        nmenu = json.loads(nf.read_text()) if nf.is_file() else []
        acc, rej = validate_kernel(kernel, props or [], own, menu=menu, bad=bad_by_k.get(kernel), nmenu=nmenu)
        acc_all[kernel], rej_all[kernel] = acc, rej
        n_acc += len(acc); n_rej += len(rej)
        why = "; ".join(r["_rejected_because"][0][:40] for r in rej[:2])
        print(f"  {kernel:14s} proposed {len(props or []):2d}  accepted {len(acc):2d}  rejected {len(rej):2d}  {why}")
    (rdir / "seeds_validated.json").write_text(json.dumps(acc_all, indent=1, ensure_ascii=False))
    (rdir / "seeds_rejected.json").write_text(json.dumps(rej_all, indent=1, ensure_ascii=False))
    print(f"[seed_guard {a.round}] accepted {n_acc}, rejected {n_rej} → {rdir}/seeds_validated.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
