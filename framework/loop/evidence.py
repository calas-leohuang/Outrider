#!/usr/bin/env python3
"""evidence.py — one round's real-synthesis logs → per-kernel structured evidence bundle (input to LLM rule-gen).

Zero-leakage: reads only FORGE's own artefacts
  - forge/forge.sqlite          (ret_code / perf_cycles / util_*)
  - forge/designs_round{N}_forge.json (which designs this round synthesised)
  - runs/<kernel>/<ROUND>/<design>/   Vitis logs (fingerprinted via diagnostic_fingerprint)
Never reads harp_baseline/.

Multi-round: `--round R0` (default) reads R0; `--round R1` reads R1's catalog + runs/<k>/R1/.
Output: forge/r{n}_evidence/<kernel>.json + _summary.json

Directory↔DB mapping: safe_design_dirname's _HASH is salted (not reproducible); we match collision-proof
  using the deterministic prefix (with _HASH stripped) + the csynth signature (cycles / existence).
"""
from __future__ import annotations
import argparse, json, sqlite3, sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))         # synthesis_loop
# [FORGE-CoGNN] egraph_pragma_merlin lives in HERE.parent (inserted above); the original's parent.parent is baselines/ in this copy (no module, harmless)
sys.path.insert(0, str(HERE.parent.parent))
from report_parser import parse_csynth_xml          # noqa: E402
from diagnostic_fingerprint import build_fingerprint  # noqa: E402
from egraph_pragma_merlin.feasibility import eff_parallel  # noqa: E402  (effective parallelism = incl. pipeline auto-unroll; timeout axis, same formula as the R0 ceiling)
from egraph_pragma_merlin.roofline import floor_info, headroom  # noqa: E402  (compute floor / remaining room; zero-leakage: source + datasheet)

FORGE_DIR = HERE.parent / "forge"
DB    = FORGE_DIR / "forge.sqlite"
RUNS  = HERE.parent / "runs"


def _round_num(round_tag: str) -> int:
    return int(round_tag.lstrip("Rr"))

def catalog_path(round_tag: str) -> Path:
    return FORGE_DIR / f"designs_round{_round_num(round_tag)}_forge.json"

def evidence_dir(round_tag: str) -> Path:
    return FORGE_DIR / f"{round_tag.lower()}_evidence"


# --- directory resolution (collision-proof) --------------------------------
def _prefix(ck: str) -> str:
    return ck.replace("__", "").replace(".", "_")[:100]

def _csynth_sig(d: Path):
    cs = d / "project" / "solution1" / "syn" / "report" / "csynth.xml"
    if not cs.is_file():
        return (False, None)
    info = parse_csynth_xml(cs) or {}
    return (True, info.get("cycles"))

def _dir_index(kernel: str, round_tag: str):
    idx = []
    kdir = RUNS / kernel / round_tag
    if not kdir.is_dir():
        return idx
    for d in kdir.iterdir():
        if d.is_dir():
            dn = d.name
            dp = dn.split("_HASH")[0] if "_HASH" in dn else dn
            hc, cc = _csynth_sig(d)
            idx.append((d, dp, hc, cc))
    return idx

def _resolve(ck: str, ret_code: str, perf_cycles, idx) -> Optional[Path]:
    pref = _prefix(ck)
    cands = [x for x in idx if x[1] == pref]
    if len(cands) == 1:
        return cands[0][0]
    if not cands:
        return None
    if perf_cycles is not None:
        for d, _, hc, cc in cands:
            if cc is not None and abs(cc - perf_cycles) < 1:
                return d
    else:
        want = (ret_code == "OK")
        for d, _, hc, cc in cands:
            if hc == want and cc is None:
                return d
    return cands[0][0]


# --- config parsing + outcome classification ---------------------------------
def _parse_point(ck: str) -> dict:
    pt = {}
    for tok in ck.strip(".").split("."):
        if "-" in tok:
            name, _, val = tok.partition("-")
            pt[name] = val
    return pt

def _outcome_class(ret_code: str, cycles, utils: dict) -> str:
    if ret_code == "TIMEOUT":
        return "TIMEOUT"
    if ret_code in ("NO_REPORT", "EXCEPTION"):
        return "NO_REPORT"
    if cycles is None:
        return "OK_NO_FIXED_LATENCY"
    over = [r for r, u in utils.items() if u is not None and u > 1.0]
    if over:
        return "OK_OVER_RESOURCE"
    return "USABLE"

def _worst_loop_ii(fp: dict):
    iis = [(L.get("vitis_loop_name"), L.get("achieved_II"), L.get("target_II"))
           for L in fp.get("per_loop", []) if L.get("achieved_II") is not None]
    if not iis:
        return None
    name, ach, tgt = max(iis, key=lambda x: x[1])
    return {"loop": name, "achieved_II": ach, "target_II": tgt}


def _diag_summary(fp: dict, utils: dict):
    """High-signal summary of the Vitis report for the LLM (report → evidence enrichment): bottleneck loop (where latency
    concentrates / whether pipelined) + binding resource (headroom = 1 − max_util). Lets the LLM "read the report and say
    which loop to push and how much room there is", instead of guessing from pragma values. Zero-leakage: only FORGE's own
    synthesis reports."""
    pl = fp.get("per_loop") or []
    total = (fp.get("top_level") or {}).get("cycles")
    bott = max(pl, key=lambda L: L.get("latency") or 0, default=None)
    bottleneck = None
    if bott and bott.get("latency"):
        lat = bott["latency"]
        bottleneck = {"loop": bott.get("vitis_loop_name"), "src_line": bott.get("source_line"),
                      "latency": lat, "pct": round(100 * lat / total) if total else None,
                      "achieved_II": bott.get("achieved_II"), "target_II": bott.get("target_II"),
                      "pipelined": bott.get("pipeline_type") == "yes", "trip": bott.get("trip_count")}
    nz = {k: v for k, v in (utils or {}).items() if v is not None}
    bind = max(nz, key=nz.get) if nz else None        # binding resource = the one with the highest util
    warns = [w.get("msg_short") for w in (fp.get("warnings") or [])
             if any(k in (w.get("msg_short") or "").lower()
                    for k in ("flatten", "memory port", "schedul", "partition", "unroll", "ii "))][:2]
    # NOLAT diagnosis: synthesis succeeded (has per_loop) but the top level has no fixed latency → culprit = the loop missing latency.
    # (root_cause_hint is currently empty for NOLAT, and bottleneck would wrongly point at an inner loop that has latency → name the real culprit here.)
    nolat = None
    if total is None and pl:
        bad = next((L for L in pl if L.get("latency") is None), None)
        if bad:
            why = "this loop has NO fixed latency → the design's cycles is undefined (not USABLE)"
            if bad.get("trip_count") is None:        # one cause: variable/unknown trip count (data-dependent bound)
                why += "; its trip count is variable/unknown (data-dependent bound)"
            nolat = {"loop": bad.get("vitis_loop_name"), "src_line": bad.get("source_line"),
                     "pipelined": bad.get("pipeline_type") == "yes", "trip": bad.get("trip_count"),
                     "why": why}                      # the concrete cause is read from the pipelined/trip facts, not hard-coded
    return {"bottleneck": bottleneck,
            "max_util": round(nz[bind], 4) if bind else None, "bind_resource": bind,
            "key_warnings": warns or None,            # names the missing transform (cannot flatten / limited ports …)
            "timeout_died_at": fp.get("timeout_died_at"),  # timeout: which module it blew up in
            "nolat": nolat}                            # NOLAT: which loop lost its fixed latency (the culprit)


def _rng(vals):
    if not vals:
        return "-"
    return str(vals[0]) if len(vals) == 1 else f"{min(vals)}-{max(vals)}"


def _combo_cliff(kernel, usable, fails):
    """Soft "cliff" signal for joint parallelism: the **eff_parallel** ceiling of USABLE designs vs the floor of timeouts/crashes
    (non-NOLAT). Uses eff_parallel (incl. inner loops auto-unrolled by pipeline) rather than the plain PARA product — **same axis
    as the R0 hardness ceiling**, reflecting timeout (scheduling explosion) more accurately. Lets the LLM see "how far joint
    parallelism stays USABLE and where it starts to blow up", so it can (a) promote the specific winning combo instead of
    stacking single slots, (b) emit an eff_parallel_gt soft fence when warranted. Note: timeout is **not strictly monotone in
    eff** (a low-eff design may blow up scheduling from some partition combo while a higher-eff one synthesises); so when the
    usable/fail ranges overlap it is flagged NOISY — do not hard-fence."""
    def ep(d):
        try:    return eff_parallel(kernel, d["point"])
        except Exception: return None
    u = [v for d in usable if (v := ep(d))]
    f = [v for d in fails if d["outcome"] in ("TIMEOUT", "NO_REPORT") and (v := ep(d))]
    if not u and not f:
        return None
    umax = max(u) if u else None
    out = {"usable_max_eff_parallel": umax,
           "fail_eff_parallel": _rng(sorted(f)) if f else "-",
           "note": "approx — timeout is NOT strictly monotone in eff_parallel (a low-eff design can time out "
                   "from a bad partition combo while a higher-eff one synthesises); use as a SOFT hint only"}
    if umax is not None and f:
        clean = min(f) > umax           # all timeouts are more aggressive than the USABLE ceiling → clean cliff, soft fence OK
        # roofline collapse gate: USABLE ceiling is very low (<=16, almost only the baseline) but floor headroom is huge (>50×) →
        # this is not a real cliff, it is R0 under-sampling (good structures not sampled). A fence here would wall the kernel
        # at the baseline (e.g. covariance's "fence eff>1"), killing it. Emit an "explore aggressively" signal instead, so the
        # LLM leans promote rather than hard demote.
        best = min((d["cycles"] for d in usable if d.get("cycles")), default=None)
        hr = headroom(kernel, best)
        if umax <= 16 and hr is not None and hr > 50:
            out["fence_hint"] = (f"COLLAPSE — USABLE tops at eff_parallel={umax} but roofline headroom "
                                 f"≈{hr:.0f}× (compute floor far below R0 best): this is UNDER-SAMPLING, NOT a "
                                 f"real cliff. Do NOT fence. R0's best structure is NOT established here — lean "
                                 f"PROMOTE and explore aggressively; the optimum is in a region R0 missed.")
        elif clean:
            out["fence_hint"] = (f"USABLE tops at eff_parallel={umax}; timeouts start beyond → "
                                 f"a soft demote eff_parallel_gt {umax} is justified")
        else:
            out["fence_hint"] = (f"USABLE up to {umax} but some timeouts have eff_parallel<={umax} → "
                                 f"NOISY cliff (non-monotone), do NOT hard-fence; promote the exact winning combo instead")
    return out


def _pragma_signal(kernel, designs):
    """Kernel-level pragma→outcome correlation (Q1 / Q2#1): how each PARA/TILE slot's values distribute in USABLE vs failed
    designs + which loops the best design parallelises + util↔cycles relation + combo_cliff (joint-parallelism cliff). Lets the
    LLM read directly "which pragma high → good/bad" and "how much joint parallelism is too much", so it promotes the specific
    winning combo and demotes bad patterns instead of blindly adding parallelism / stacking single slots.
    Zero-leakage: only FORGE's own synthesis results."""
    def ival(d, s):
        try:
            return int(d["point"].get(s))
        except (TypeError, ValueError):
            return None
    usable = [d for d in designs if d["outcome"] == "USABLE" and d.get("cycles")]
    failed = [d for d in designs if d["outcome"] != "USABLE"]
    if not (usable or failed):
        return None
    slots = sorted({s for d in designs for s in d["point"] if s.startswith(("__PARA__", "__TILE__"))})
    per_slot = {}
    for s in slots:
        uv = sorted({iv for d in usable for iv in [ival(d, s)] if iv is not None})
        fv = sorted({iv for d in failed for iv in [ival(d, s)] if iv is not None})
        if max(uv + fv, default=1) <= 1:               # all 1, no information
            continue
        rec = {"usable": _rng(uv), "fail": _rng(fv)}
        if uv and fv and min(fv) > max(uv):
            rec["verdict"] = "high→FAIL"               # failing values systematically above USABLE → demote it high
        elif uv and max(uv) > 1 and (not fv or max(uv) >= max(fv)):
            rec["verdict"] = "parallelism here→USABLE" # USABLE parallelises here → promote it
        per_slot[s] = rec
    best = min(usable, key=lambda d: d["cycles"]) if usable else None
    uc = None
    pairs = [((d.get("diag") or {}).get("max_util"), d["cycles"]) for d in usable
             if (d.get("diag") or {}).get("max_util") is not None and d.get("cycles")]
    if len(pairs) >= 3:
        bylat = sorted(pairs, key=lambda x: x[1])      # by cycles ascending: fast → slow
        if bylat[0][0] + 0.05 < bylat[-1][0]:          # fastest has clearly lower util than the slowest
            uc = "higher util → WORSE cycles (best uses LEAST resource — push the RIGHT loop, not all)"
        elif bylat[0][0] > bylat[-1][0] + 0.05:
            uc = "higher util → better cycles (resource room to push)"
    return {
        "best_usable": ({"cycles": best["cycles"], "max_util": (best.get("diag") or {}).get("max_util"),
                         "parallelised": {k: v for k, v in best["point"].items()
                                          if k.startswith("__PARA__") and str(v) != "1"}}
                        if best else None),
        "per_slot": per_slot,
        "combo_cliff": _combo_cliff(kernel, usable, failed),
        "util_vs_cycles": uc,
    }


# --- main flow ----------------------------------------------------------------
def build_bundles(round_tag: str = "R0"):
    cat_p = catalog_path(round_tag)
    if not cat_p.is_file():
        raise FileNotFoundError(f"catalog for this round does not exist: {cat_p} (run build_round first to generate candidates)")
    by_kernel: dict = defaultdict(list)
    for rec in json.loads(cat_p.read_text()):
        by_kernel[rec["kernel"]].append(rec["canonical_key"])

    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    out = evidence_dir(round_tag); out.mkdir(parents=True, exist_ok=True)
    summary = {}
    for kernel, cks in sorted(by_kernel.items()):
        idx = _dir_index(kernel, round_tag)
        designs, unresolved, n_missing = [], 0, 0
        for ck in cks:
            r = con.execute("SELECT * FROM synth_results WHERE kernel=? AND canonical_key=?",
                            (kernel, ck)).fetchone()
            if r is None:                 # design not synthesised yet (round incomplete) → skip
                n_missing += 1
                continue
            utils = {"DSP": r["util_DSP"], "LUT": r["util_LUT"], "BRAM": r["util_BRAM"], "FF": r["util_FF"]}
            oc = _outcome_class(r["ret_code"], r["perf_cycles"], utils)
            d = _resolve(ck, r["ret_code"], r["perf_cycles"], idx)
            fp = build_fingerprint(d, ret_code=r["ret_code"], synth_time_s=r["eval_time_s"]) if d else {}
            if d is None:
                unresolved += 1
            designs.append({
                "canonical_key":   ck,
                "point":           _parse_point(ck),
                "outcome":         oc,
                "cycles":          r["perf_cycles"],
                "util":            {k: round(v, 4) if v is not None else None for k, v in utils.items()},
                "synth_time_s":    r["eval_time_s"],
                "fail_class":      fp.get("fail_class"),
                "root_cause_hint": fp.get("root_cause_hint"),
                "worst_loop_ii":   _worst_loop_ii(fp),
                "diag":            _diag_summary(fp, utils),
            })
        counts = Counter(d["outcome"] for d in designs)
        usable = [d for d in designs if d["outcome"] == "USABLE"]
        best = min((d["cycles"] for d in usable), default=None)
        fail_hints = sorted({d["root_cause_hint"] for d in designs
                             if d["outcome"] != "USABLE" and d["root_cause_hint"]})
        # roofline annotation (zero-leakage: source + datasheet + FORGE's own best): remaining room + compute/memory bound → R1 priority/trust
        fi = floor_info(kernel)
        hr = headroom(kernel, best) if best else None
        roofline_ann = ({
            "compute_floor_cycles": round(fi["floor"]),
            "best_usable_cycles": best,
            "headroom_vs_floor": round(hr, 1) if hr else None,
            "bound_type": fi["bound"], "dtype": fi["dtype"],
            "note": ("headroom_vs_floor = best/floor = upper bound on remaining room (not a reachable target). Trust it when compute-bound; "
                     "memory-bound floor is loose → inflated. High (>50×) = R0 left lots on the table → explore aggressively / don't treat R0's best as an established structure; "
                     "near floor (<10×) = already near-optimal → fine-tune only."),
        } if fi else None)
        bundle = {
            "kernel": kernel, "round": round_tag,
            "n_designs": len(designs), "n_unresolved_dirs": unresolved, "n_not_yet_synth": n_missing,
            "outcome_counts": dict(counts), "best_usable_cycles": best,
            "roofline": roofline_ann,                          # ← R1 priority/trust signal (zero-leakage)
            "failure_root_causes": fail_hints,
            "pragma_signal": _pragma_signal(kernel, designs),  # kernel-level pragma→outcome correlation + combo_cliff
            "designs": designs,
        }
        (out / f"{kernel}.json").write_text(json.dumps(bundle, indent=2, ensure_ascii=False))
        summary[kernel] = {"counts": dict(counts), "best_usable": best,
                           "unresolved": unresolved, "not_synth": n_missing}
    (out / "_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    con.close()
    return summary, out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", default="R0", help="R0 / R1 / R2 ... (default R0)")
    args = ap.parse_args()
    s, out = build_bundles(args.round)
    print(f"[{args.round}] wrote evidence bundles for {len(s)} kernels → {out}/")
    print(f"{'kernel':16}{'outcomes':>46}{'best_usable':>13}{'unres':>7}{'unsynth':>8}")
    for k, v in sorted(s.items()):
        oc = " ".join(f"{kk[:4]}:{vv}" for kk, vv in sorted(v["counts"].items()))
        print(f"{k:16}{oc:>46}{str(v['best_usable']):>13}{v['unresolved']:>7}{v['not_synth']:>8}")
