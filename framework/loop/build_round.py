#!/usr/bin/env python3
"""Build a batch from accepted LLM proposals, independent hedge selections
and the ranked pool. Exclude designs already evaluated for this kernel.
"""
from __future__ import annotations
import argparse, functools, json, os, sqlite3, sys, time, warnings
from pathlib import Path
from typing import Dict, List, Tuple

warnings.filterwarnings("ignore")
print = functools.partial(print, flush=True)

_HERE = Path(__file__).resolve().parent                  # .../synthesis_loop/loop
_SL  = _HERE.parent                                      # .../synthesis_loop
_PROJ = _SL.parent                                       # .../FORGE
for _p in (_HERE, _SL, _PROJ):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# heavy machinery — reuse R0's exact generation + selection helpers (no divergence)
from build_designs_round0 import (                     # noqa: E402
    _norm_point, _baseline_point, _diverse_select, _probe_ramp, pool_cache_features,
    ENUM_THRESHOLD, SAT_NODES, SAT_TIME, CAND_CAP, DEVICE, TOP_N)
from egraph_pragma_merlin.egraph_builder import adaptive_merlin_dse, MerlinSaturationConfig  # noqa: E402
from egraph_pragma_merlin.feasibility import filter_feasible, max_nest_copies, is_feasible    # noqa: E402
# [FORGE-CoGNN] Controlled comparison FORGE-CoGNN: the predictor is swapped for CoGNN (interface
#   equivalent to HARPGNNOracle). The search logic is untouched — that is exactly what "controlled"
#   means: fixed search, only the predictor changes.
from cognn_oracle import CoGNNOracle as HARPGNNOracle                               # noqa: E402
from egraph_pragma_merlin.ground_truth_db import canonical_key_from_point                     # noqa: E402
from egraph_pragma_merlin.kernels import (KERNELS_ALL, KERNELS_SMALL,                         # noqa: E402
                                          KERNELS_MEDIUM, KERNELS_LARGE)
# lightweight R1 rule application
from apply_rules import (load_rules, promote_score, demote_penalty, effective_perf, load_seen)  # noqa: E402
from saturation import frozen_kernels                                                          # noqa: E402
from operators import scope_candidates                                                          # noqa: E402  (LOOP_PROTOCOL §5)
from state import (all_states, collapse_kernels, weak_anchor_kernels,                            # noqa: E402  (per-kernel state)
                   explore_copies_gate, feasible_fast_points, near_good, blind_heavy,
                   bad_structures, dominated_by_bad, _is_hard_compute_local, best_feasible_cyc)

FRAC_NEAR     = 0.7     # targeted diversity: low-headroom compute kernels (near-optimal) give this budget share to the "near R0/R1 good region" (refine-dominant)
FRAC_NEAR_HI  = 0.5     # high-headroom / memory kernels (best-found may be suboptimal) → drop to this, more budget to blind exploration elsewhere (see state.blind_heavy)
# GNN-slow-cut REVERTED (2026-07-01): tried pruning "GNN-pred > N×best" slow designs to save synthesis, but
#   data showed it is UNSAFE — the GNN OVER-predicts "low-parallel" designs (adi/jacobi-2d/symm-opt-medium
#   bests at true 1.0× predicted 15-412× slow), overlapping with junk (GNN-pred 20-25×); no safe threshold
#   separates them → it would cut the best. Never prune designs by GNN prediction (see smart-blind comments).

ROUND       = "R1"
COLLAPSE_SET: set = set()                                # R1+ kernels whose best is still baseline → enable explore (structural diversity), see main()
WEAK_ANCHOR_SET: set = set()                             # R1+ kernels whose best has parallelism but is a false peak (high headroom + high timeout) → explore + do not promote the weak anchor, see main()
PHASE       = None                                       # R0 two-phase: "probe" = phase 1 (probe the ceiling); None = single-phase / R1+
PARTIAL_DIR = _SL / "forge" / "_partial_round1_forge"
OUT_FILE    = _SL / "forge" / "designs_round1_forge.json"
POOL_CACHE_DIR = _SL / "forge" / "_pool_cache_r0"       # stratified pool cached in the probe phase, used by the adapt phase for GPU-free seed selection


def _free_memory():
    """Release per-kernel accumulation so RAM doesn't grow across the 20 kernels (the system-RAM OOM
    that killed the R1 build at kernel 13): clear the unbounded feasibility lru_caches, drop the GNN
    model/graphs, empty the CUDA cache. Called after every kernel (§ build loop)."""
    import gc
    try:
        import egraph_pragma_merlin.feasibility as _feas
        for _o in vars(_feas).values():
            if hasattr(_o, "cache_clear"):
                _o.cache_clear()
    except Exception:
        pass
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def _predict_robust(kernel: str, configs, chunk: int = 4000):
    """HARP-GNN batch predict with the OOM-fallback ladder (GPU64→GPU16→CPU), CHUNKED to cap CPU RAM.

    The lighter combination-forbids (LOOP_PROTOCOL §4) leave ~30k candidates on the large kernels;
    building all their GNN graph inputs at once exhausts system RAM (a SIGKILL — NOT a catchable CUDA
    OOM, so the fallback ladder can't save it). Predicting in chunks of `chunk` bounds peak memory
    regardless of candidate count; the predictions (perf+utils) are light, so accumulating them across
    chunks is cheap and the ranking is identical to a single-shot predict."""
    def _empty_cache():
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass
    def _pred(dev, bs):
        orc = HARPGNNOracle(kernel_name=kernel, device=dev, batch_size=bs)
        out = []
        for j in range(0, len(configs), chunk):
            out.extend(orc.predict_batch(configs[j:j + chunk]))
            _empty_cache()
        return out
    try:
        preds = _pred(DEVICE, 64)
    except RuntimeError as e:
        print(f"        GPU predict failed ({type(e).__name__}: {str(e)[:60]}), clearing GPU memory and retrying batch=16...")
        _empty_cache()
        try:
            preds = _pred(DEVICE, 16)
        except RuntimeError:
            print("        still failing, falling back to CPU predict...")
            _empty_cache()
            preds = _pred("cpu", 64)
    _empty_cache()
    return preds


# Number of R0 slots reserved for nest-combo deep seeds (bypass the GNN, go straight to real synthesis).
# The GNN is badly miscalibrated on aggressive deep combinations (measured DSP under-estimated by tens of
# times → p.valid cannot filter overflow, perf is also under-estimated so true deep winners rank low), so
# deep structures are not ranked by the GNN; they are GUARANTEED synthesis and judged by REAL synthesis —
# the core difference between FORGE's real-synthesis loop and a GNN surrogate.
LLM_SEEDS = os.environ.get("FORGE_LLM_SEEDS") == "1"   # [looptailor] R1+: seeds are the LLM's validated proposals
_ORIGIN: Dict[str, str] = {}                           # [looptailor] canonical_key → provenance tag (llm:S? / pool:near /
                                                       #   pool:blind / pool:diverse / baseline); bookkeeping only


_POOL_MODE_CACHE: Dict[str, dict] = {}


def _llm_pool_mode(kernel: str):
    """[looptailor] LLM's fill-slot decision for this round: 'refine' | 'explore' | 'mixed', or None (fallback)."""
    f = _HERE / "rules" / ROUND / "pool_mode.json"
    if ROUND not in _POOL_MODE_CACHE:
        _POOL_MODE_CACHE[ROUND] = json.loads(f.read_text()) if f.is_file() else {}
    v = str(_POOL_MODE_CACHE[ROUND].get(kernel, "") or "").strip().lower()
    if v in ("refine", "explore", "mixed"):
        return v
    print(f"        [looptailor] pool_mode missing/invalid for {kernel} ({v!r}) → algorithmic fallback")
    return None


# [looptailor-v3] evidence-immune coverage quota (layer-2/3 of the evidence-collection design).
#   v2's five interpretation-layer fixes left the overall geomean unmoved (0.78 -> 0.775): the LLM
#   rationally avoids regions its (marginal-effect) evidence condemns, so fdtd-2d's winning group and
#   gemm-p's no-signal toggle were never sampled. One slot per kernel per round is spent WITHOUT
#   consulting any judgment: force-synthesize an untested structural-family menu item (multi-loop
#   deep groups first — exactly where reasoning refuses to go); when the kernel went DRY last round,
#   escalate to up to 4 unscanned neighbour-menu items instead (the algorithmic arm hit gemm-p's
#   x13.8 toggle with exactly this firepower). Origin-tagged quota:family / quota:neighbour.
def _best_upto(kernel: str, upto: int):
    """Best feasible cycles over rounds 0..upto (own DB + catalogs). None if no feasible design."""
    import sqlite3 as _sq
    db = _SL / "forge" / "forge.sqlite"
    if not db.is_file():
        return None
    con = _sq.connect(db)
    res = {ck: pc for k2, ck, pc, vb, vd, vl, vf in con.execute(
        "select kernel,canonical_key,perf_cycles,util_BRAM,util_DSP,util_LUT,util_FF from synth_results "
        "where kernel=?", (kernel,))
        if pc and not any(x is not None and x > 1.0 for x in (vb, vd, vl, vf)) for ck in [ck]}
    con.close()
    best = None
    for r in range(upto + 1):
        f = _SL / "forge" / f"designs_round{r}_forge.json"
        if not f.is_file():
            continue
        for d in json.loads(f.read_text()):
            if d["kernel"] != kernel:
                continue
            pc = res.get(d["canonical_key"])
            if pc and (best is None or pc < best):
                best = pc
    return best


def _quota_points(kernel: str, skip_cks: set):
    """Return [(point, origin_tag), ...] for this round's coverage probe."""
    rdir = _HERE / "rules" / ROUND
    def _load(sub):
        f = rdir / sub / f"{kernel}.json"
        return json.loads(f.read_text()) if f.is_file() else []
    n_r = _RNUM if "_RNUM" in globals() else int(str(ROUND).lstrip("Rr"))
    dry = False
    if n_r >= 2:
        b_prev, b_pprev = _best_upto(kernel, n_r - 1), _best_upto(kernel, n_r - 2)
        # Glacial counts as dry (<5% improvement; the algorithmic arm's validated re-explore notion).
        dry = (b_prev is not None and b_pprev is not None and b_prev >= b_pprev * 0.95)
        # [looptailor-v4] composite trigger: v3's speed-only test let gemm-p postpone its sweep by
        #   improving 37%/round while sitting 6x off target — remaining ROOM must also count. In the
        #   final round, a kernel still >5x above its zero-leakage compute floor sweeps regardless.
        if not dry and n_r >= 4 and b_prev is not None:
            try:
                from egraph_pragma_merlin.roofline import floor_info
                fl = (floor_info(kernel) or {}).get("floor")
                if fl and b_prev / max(float(fl), 1.0) > 5:
                    dry = True
            except Exception:                                          # noqa: BLE001
                pass
    out = []
    if dry:
        for e in _load("neighbour_menu"):
            if e["canonical_key"] in skip_cks:
                continue
            out.append((e["point"], "quota:neighbour"))
            if len(out) >= 4:
                break
    if not out:
        fam = _load("family_menu")
        # [looptailor-v3 fix 2026-09-02] STRUCTURE novelty first: without this the quota re-probes
        # lower factor TIERS of an already-tested loop group (menu regenerates 1.0->0.5->0.25 for a
        # consumed group, and shallow groups sort first), so fdtd-2d's untested depth-3 trio would
        # never get its turn. Tested structure = set of parallelised loops of any synthesized design.
        tested_sigs = set()
        for r in range(n_r):
            f = _SL / "forge" / f"designs_round{r}_forge.json"
            if not f.is_file():
                continue
            for d in json.loads(f.read_text()):
                if d["kernel"] != kernel:
                    continue
                tested_sigs.add(frozenset(s for s, v in d["pragma_dict"].items()
                                          if s.startswith("__PARA__") and str(v) not in ("1", "NA")))
        def _sig(e):
            return frozenset(s for s, v in e["point"].items()
                             if s.startswith("__PARA__") and str(v) not in ("1", "NA"))
        def _prio(e):
            npar = len(_sig(e))
            novel = 0 if _sig(e) not in tested_sigs else 1
            deep = 0 if (e.get("kind") == "deep-para" and npar >= 2) else (1 if e.get("kind") == "flatten" else 2)
            return (novel, deep)
        for e in sorted(fam, key=_prio):
            if e["canonical_key"] not in skip_cks:
                out.append((e["point"], "quota:family"))
                break
    return out


def _llm_seed_points(kernel: str, n_max: int, skip_cks: set):
    """[looptailor] validated LLM seed proposals for this round (loop/seed_guard.py output)."""
    f = _HERE / "rules" / ROUND / "seeds_validated.json"
    if not f.is_file():
        return []
    out = []
    for s in json.loads(f.read_text()).get(kernel, []):
        if s["canonical_key"] in skip_cks:
            continue
        _ORIGIN[s["canonical_key"]] = f"llm:{s.get('strategy', '?')}"
        out.append(s["point"])
        if len(out) >= n_max:
            break
    return out


N_SEED = int(os.environ.get("FORGE_N_SEED", "3"))   # deep-para family seed slots (reuse gate: memory kernels skip)
N_FLAT = int(os.environ.get("FORGE_N_FLAT", "2"))   # flatten family seed slots (all kernels; flatten does not
                                                    # time out and is the winning direction for gemver/covariance/correlation)
# R2+ redo (2026-06-30): COLLAPSE / hard-compute kernels get MORE deep-para seeds (explore the tractable deep
#   structure region; fixes COLLAPSE kernels like gemm-p-large where the old pure-blind version missed 21× by luck).
#   Seeds bypass the GNN, guaranteeing moderate-factor variants of that family are sampled.
_N_SEED_HARD = int(os.environ.get("FORGE_N_SEED_HARD", "5"))
# High-headroom non-COLLAPSE kernels (covariance/correlation/mvt): have a good structure (near-good protects the
#   win) but still have room → a FEW deep seeds explore new structures. Small count = enough near-good slots left
#   to protect the win (fixes "seeds crowding out the near-good win"). Low-headroom kernels get seed=0 (pure refine).
_N_SEED_HIGH_HR = int(os.environ.get("FORGE_N_SEED_HIGH_HR", "2"))
# R3+ local-refine slots (2026-07-30): refine budget for uncertified kernels (OP-EXPLORE) vs certified
#   near-sweet-spot kernels (OP-B/OP-C). Rationale in the local_refine_seeds docstring (of 619 real syntheses
#   only 30 landed in the best's neighbourhood; 10/20 kernels had zero neighbours).
_N_REFINE = int(os.environ.get("FORGE_N_REFINE", "5"))            # uncertified: half refine + half broad explore
_N_REFINE_SETTLED = int(os.environ.get("FORGE_N_REFINE_SETTLED", "8"))   # certified near sweet spot: refine-dominant


def _nest_seed_points(kernel: str, ds, n_max: int, skip_cks: set):
    """R0 reserved slots: clean per-path/per-depth deep seeds from nest-combo (bypass the GNN, straight to real synthesis).
    Returns ≤n_max seed points that are A-PRIORI feasible (copies≤DSP_CAP ∧ IR≤IR_MAX) and STRUCTURALLY distinct.

    For every deep PARALLEL group two shapes are produced, PREFERRING the PIPE-ON variant:
      · PIPE-ON: set PIPE='' on the parent loop of the parallelised loops (outer pipeline + inner unroll) — measured feasible (resources shrink ~20×);
      · PIPE-off: the raw fully-parallel form — pure spatial unrolling, prone to resource blow-up, but after synthesis it gives the loop a "this structure needs pipelining" signal.
    Zero-leakage: shapes come only from the source nest structure (nest_paths) + generic coupling rules; no winner is named, no external result touched."""
    if n_max <= 0:
        return []
    # Axis-1 gate (zero-leakage, source arithmetic intensity): memory-bound kernels (reuse<8, parallelism does not
    # cut latency) get no aggressive deep seeds — measured: their deep seeds time out, steal slots and gain nothing
    # (gemver/mvt 0.32×). Slots go to GNN+diversity instead. Compute-bound kernels (reuse≥8, e.g. 3mm/adi) get deep
    # seeds → measured 32×/2× big wins. `bound` comes from roofline.floor_info.
    try:
        from egraph_pragma_merlin.roofline import floor_info
        fi = floor_info(kernel)
        if fi and fi.get("bound") == "memory":
            return []
    except Exception:
        pass
    try:
        from egraph_pragma_merlin.feasibility import nest_paths
        from egraph_pragma_merlin.ds_config_loader import enumerate_configs
        from egraph_pragma_merlin.rewrite_rules import (
            _options_max, _nearest_option, _slot_int, _rule_para_with_parent_pipe)
        paths = nest_paths(kernel)
        if not paths:
            return []
        base = next(enumerate_configs(ds, max_designs=1))
    except Exception:
        return []
    from collections import defaultdict
    by_depth: "defaultdict" = defaultdict(list)
    for p in paths:
        for d, loop in enumerate(p):
            by_depth[d].append(loop)
    # per-depth first (same depth across nests, e.g. all innermost → copies=max single value, high parallelism), then per-path.
    # Single-loop-max groups (2026-06-30): each loop parallelised alone to max — handles ASYMMETRIC winners (one loop
    #   dominates at max + the rest low/unparallelised). frac-scaled multi-loop groups only yield SYMMETRIC combos
    #   ({200,220} all-max = intractable IR / {4,22} all-shrunk = weak), never "one high, one low"; yet real winners are
    #   often asymmetric: gemm-p-large {L0:4,L3:220} ≈ single-loop {L3:220} (copies=220 feasible) + parent PIPE ≈ winner.
    #   Single-loop-max copies = that loop's max (≤DSP_CAP, mostly feasible) — the CLEANEST representative of an
    #   asymmetric structure; real synthesis judges it.
    _singles = [[l] for l in {loop for p in paths for loop in p}]
    groups = [v for v in by_depth.values() if len(v) > 1] + _singles + [list(p) for p in paths]

    def _sig(pt):                                          # structural group identity = set of parallelised loops
        return frozenset(k for k, v in pt.items()
                         if k.startswith("__PARA__") and isinstance(v, int) and v > 1)

    cands = []                                             # (prio, gi, sig, pt); prio 0=PIPE-ON (preferred), 1=off (fallback)
    for gi, group in enumerate(groups):
        # Largest tier first, picking the group's UNSYNTHESISED PIPE-ON variant: R0 (skip≈empty) takes frac 1.0 max;
        #   in R2/R3, since 1.0/0.5 are already synthesised → automatically falls to the NEW 0.5/0.25 factor variant
        #   (bypassing the GNN, keeps covering that structural family's factor space, one new tier per round).
        #   pt_off is only a fallback signal when every tier's PIPE-ON is already synthesised (avoids R2 wrongly taking
        #   the overflow-prone PIPE-off max tier).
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
            # Prefer the PIPE-ON variant (parent loop pipelined → inner unroll efficient, tames resource blow-up). Do not
            # re-check is_feasible: pt_on has the same PARALLEL as pt_off (only adds parent PIPE), so real copies are
            # identical; the copies model over-inflates for PIPE-active.
            if on_pick is None:
                for v in (_rule_para_with_parent_pipe(nc, ds) or []):
                    pt_on = _norm_point(v.to_point())
                    if canonical_key_from_point(pt_on) not in skip_cks:
                        on_pick = pt_on
                        break
            if off_pick is None and canonical_key_from_point(pt_off) not in skip_cks:
                off_pick = pt_off
            if on_pick is not None:
                break                                      # found an unsynthesised PIPE-ON → use it (best of the group, largest tier first)
        if on_pick is not None:
            cands.append((0, gi, _sig(on_pick), on_pick))
        elif off_pick is not None:
            cands.append((1, gi, _sig(off_pick), off_pick))   # every tier's PIPE-ON already synthesised → pt_off fallback signal
    out, seen_sig = [], set()
    for prio, gi, sig, pt in sorted(cands, key=lambda x: (x[0], x[1])):   # 1 per structural group, prio keeps PIPE-ON
        if not sig or sig in seen_sig:
            continue
        seen_sig.add(sig)
        out.append(pt)
        if len(out) >= n_max:
            break
    return out


def _flatten_seed_points(kernel: str, ds, n_max: int, skip_cks: set):
    """R0 reserved slots: flatten coupling-family representatives (per-depth/per-path group PIPE=flatten). Reserved for
    ALL kernels — flatten does not time out like aggressive unroll, and it is the winning direction for kernels like
    gemver/covariance/correlation (measured: nest-combo crowds flatten coupling out of the pool → added the
    flatten-combo rule + this guarantees it reaches real synthesis).
    Zero-leakage: only from source nest structure + generic flatten rule, no winner named. A-priori feasible + structurally distinct."""
    if n_max <= 0:
        return []
    try:
        from egraph_pragma_merlin.rewrite_rules import _rule_pipe_group_flatten
        from egraph_pragma_merlin.ds_config_loader import enumerate_configs
        base = next(enumerate_configs(ds, max_designs=1))
        reps = _rule_pipe_group_flatten(base, ds) or []
    except Exception:
        return []
    cands = []
    for c in reps:
        pt = _norm_point(c.to_point())
        ck = canonical_key_from_point(pt)
        if ck in skip_cks or not is_feasible(kernel, pt):
            continue
        sig = frozenset(k for k, v in pt.items() if k.startswith("__PIPE__") and v == "flatten")
        if sig:
            cands.append((len(sig), sig, pt))
    cands.sort(key=lambda x: -x[0])                        # multi-loop flatten groups first (closer to the double-flatten winners)
    out, seen_sig = [], set()
    for sz, sig, pt in cands:
        if sig in seen_sig:
            continue
        seen_sig.add(sig)
        out.append(pt)
        if len(out) >= n_max:
            break
    return out


# ── probe classifier + winner lever-stacking (2026-08-22) ─────────────────
# Mechanism ported from the three-way comparison (zero-leakage): the R0 probes (origin_tag=probe:* in
# build_designs_round0) are judged by their OWN synthesis results to classify the kernel — if any single probe
# improves ≥LADDER_GAIN× → "ladder" kernel → from R1 enable "winner lever-stacking" seeds (max-out a single slot
# of the best / flatten variants = the seeded form of LLM-DSE's winning move); all probes mediocre/timeout →
# "valley" kernel → R1-R4 run the unmodified baseline round pipeline (this function returns False, nothing else changes).
# Threshold calibration (from our own R0 probes, zero-leakage): the probe gains over 20 kernels are
# cleanly bimodal — true ladder kernels (bicg 68×/gesummv 87×/seidel 68×/jacobi-1d 33×/... /jacobi-2d 2.96×/
# mvt 1.98×) vs valley kernels (all ≤1.2×) with no overlap. The initial 3.0 would have misclassified mvt (1.98)/
# jacobi-2d (2.96) as valley (exactly the ladder kernels LLM-DSE actually wins) → set 1.8: the bimodal trough,
# zero valley misclassification, all ladders captured.
_LADDER_GAIN = float(os.environ.get("FORGE_LADDER_GAIN", "1.8"))
_LADDER_CACHE: Dict[str, bool] = {}


def _ladder_signal(kernel: str) -> bool:
    if kernel in _LADDER_CACHE:
        return _LADDER_CACHE[kernel]
    ok = False
    try:
        recs = json.loads((_SL / "forge" / "designs_round0_forge.json").read_text())
        probes = [r["canonical_key"] for r in recs
                  if r["kernel"] == kernel and str(r.get("origin_tag", "")).startswith("probe:")]
        base = [r["canonical_key"] for r in recs
                if r["kernel"] == kernel and r.get("origin_tag") == "baseline"]
        if probes and base:
            con = sqlite3.connect(_SL / "forge" / "forge.sqlite")
            def _cyc(ck):
                r = con.execute("SELECT perf_cycles FROM synth_results WHERE kernel=? AND "
                                "canonical_key=? AND ret_code='OK' AND perf_cycles>0",
                                (kernel, ck)).fetchone()
                return float(r[0]) if r else None
            b = _cyc(base[0])
            pc = [c for c in (_cyc(ck) for ck in probes) if c]
            con.close()
            ok = bool(b and pc and min(pc) <= b / _LADDER_GAIN)
    except Exception:
        ok = False                                   # any exception → treat as valley (= baseline round pipeline)
    _LADDER_CACHE[kernel] = ok
    return ok


def local_refine_seeds(kernel: str, ds, n_max: int, skip_cks: set, best_point: dict,
                       ladder: bool = False):
    """R3+ constructive local-refine seeds: build 1-coordinate neighbours directly from the kernel's OWN best point
    (bypassing the GNN candidate pool ).

    Motivation (zero-leakage, entirely from FORGE's own statistics over 619 real syntheses):
      of 619 syntheses only **30** landed in the single-loop one-step neighbourhood of the current best, and
      **10/20 kernels had zero neighbours** — FORGE kept exploring broadly to "find structure" but never refined
      parameters AROUND a good structure it had found.
      Two root causes: ① near-good is a Jaccard filter over the GNN candidate pool; neighbours absent from the pool
                         are unreachable;
                       ② seeds only do symmetric frac scaling / single-loop max, and cannot construct a "move one loop
                         by one tier" neighbour.
      Yet the real best structures are highly asymmetric (syr2k {L0:5,L1:16,L2:2,L3:80}: four loops, four tiers) —
      exactly the shape needing per-coordinate tuning. This adds AutoDSE-style local search — FORGE was broad-only.

    Neighbourhood = the full 1-step coordinate-ascent neighbourhood, ordered by priority (round-robin across loops
    within a priority to keep coverage balanced):
      ① high   parallelised loops: factor UP one tier (along the slot's legal option table)
      ② medium parallelised loops: factor DOWN one tier (trade resources/II for higher frequency or shorter II; bigger is not always better)
      ③ medium PIPE flip (off ↔ flatten ↔ '')
      ④ low    not-yet-parallelised (=1) loops: open to their smallest >1 tier (pull a new loop into the parallel set)
    Still passes is_feasible (copies ≤ DSP_CAP ∧ IR ≤ IR_MAX) and skip_cks (already-synthesised are not repeated).
    Zero-leakage: uses only the kernel's own best point + the legal tiers of its ds_config, no external result.
    """
    if n_max <= 0 or not best_point:
        return []
    try:
        from egraph_pragma_merlin.ds_config_loader import enumerate_configs
        from egraph_pragma_merlin.rewrite_rules import _slot_options
        base = next(enumerate_configs(ds, max_designs=1))
    except Exception:
        return []
    # Align base's slots to best_point → _slot_options evaluates the legal tiers in the BEST's ctx (ds_config option
    # tables may depend on other slots' values and must be evaluated in the right context).
    for sn, v in best_point.items():
        slot = base.slots.get(sn)
        if slot is not None:
            try:
                slot.value = v
            except Exception:
                pass
    cur = _norm_point(base.to_point())

    def _mk(sn, val):
        """Replace only sn with val, keep the rest as best → 1-coordinate neighbour point."""
        try:
            nc = base.copy()
            slot = nc.slots.get(sn)
            if slot is None:
                return None
            slot.value = val
            return _norm_point(nc.to_point())
        except Exception:
            return None

    def _is_int(v):
        try:
            int(v)
            return True
        except (TypeError, ValueError):
            return False

    up, down, pipes, newloop, maxjump = [], [], [], [], []
    for sn in sorted(k for k in cur if k.startswith("__PARA__")):
        opts = sorted({int(o) for o in _slot_options(base, sn, ds) if _is_int(o)})
        if len(opts) < 2 or not _is_int(cur.get(sn)):
            continue
        v = int(cur[sn])
        if v not in opts:
            continue
        i = opts.index(v)
        if ladder and v < opts[-1]:                    # ladder mode: max out this slot directly (lever stacking)
            maxjump.append((opts[-1], _mk(sn, opts[-1])))
        if v > 1:
            if i + 1 < len(opts):
                up.append(_mk(sn, opts[i + 1]))
            if i - 1 >= 0:
                down.append(_mk(sn, opts[i - 1]))
        else:                                          # ④ not yet parallelised → open to smallest >1 tier
            gt1 = [o for o in opts if o > 1]
            if gt1:
                newloop.append(_mk(sn, min(gt1)))
    for sn in sorted(k for k in cur if k.startswith("__PIPE__")):
        for o in _slot_options(base, sn, ds):
            if _is_int(o) or str(o) == str(cur.get(sn)):
                continue
            pipes.append(_mk(sn, o))

    # ladder-mode priority: max-out (largest factor first) → PIPE flip → up → down → open new loop
    #   (= the shape of LLM-DSE's winning path: mvt L0 max + flatten + L3 max, stencil flatten + L0)
    maxjump.sort(key=lambda x: -x[0])
    ordered = ([p for _, p in maxjump] + pipes + up + down + newloop) if ladder \
        else (up + down + pipes + newloop)
    out, seen_ck = [], set()
    for pt in ordered:                                 # priority order (valley = baseline order)
        if not pt:
            continue
        ck = canonical_key_from_point(pt)
        if ck in skip_cks or ck in seen_ck or not is_feasible(kernel, pt):
            continue
        seen_ck.add(ck)
        out.append(pt)
        if len(out) >= n_max:
            break
    return out


def pg_top10_r1(kernel: str, seen: set, promote_rules, demote_rules, n: int = TOP_N,
                operator: str = "OP-C", best_copies=None,
                best_point=None) -> Tuple[List[Tuple[Dict, float]], str, int, int, int, str, int]:
    """Generate → feasibility(only HARD prune) → GNN rank → promote/DEMOTE rerank → OPERATOR scope
    → DIVERSITY-select → dedup.

    LOOP_PROTOCOL §4 (three-tier): learned rules are promote/demote ONLY. The single hard prune is
    physical infeasibility (filter_feasible, copies>DSP_CAP) — NO learned forbid, so no region is ever
    permanently walled; a demote just down-ranks (reversibly, bounded) and the design stays in the pool.
    Selection is copies-bucket diversity (LOOP_PROTOCOL §6), NOT pure GNN-argmax — the latter caused the
    all-max collapse (54% timeout in an earlier development iteration's R1). The meta-level `operator` (§5) only SCOPES the pool the
    diversity-select then picks from; it never bypasses diversity/real-synth (§5.3), so a wrong operator
    wastes part of a round but cannot collapse it. OP-C = whole pool (= R0/R1 behaviour).
    """
    sat = MerlinSaturationConfig(max_egraph_nodes=SAT_NODES,
                                 max_variants_per_rule=20000, time_budget_sec=SAT_TIME)
    print(f"        generating candidates (adaptive, ≤{SAT_NODES} nodes, ≤{SAT_TIME:.0f}s)...")
    ds, configs, mode, _ = adaptive_merlin_dse(kernel, enumerate_threshold=ENUM_THRESHOLD, sat_cfg=sat)
    configs, n_feas = filter_feasible(kernel, configs)    # the ONLY hard prune (copies>DSP_CAP, physical)
    if not configs:
        return [], mode, 0, 0, 0, operator, 0
    print(f"        feasible candidates {len(configs)}; GNN ranking...")

    # Align with HARP's search budget: the GNN evaluates at most CAND_CAP design points (= HARP explored_point<75000),
    # taking the first N in generation order (corresponds to the first 75000 of HARP's DFS traversal). Small kernels
    # are fully enumerated and already <CAND_CAP, so unaffected.
    if len(configs) > CAND_CAP:
        print(f"        candidates {len(configs)} > {CAND_CAP}, truncating to first {CAND_CAP} (aligned with HARP's 75000-point evaluation cap)")
        configs = configs[:CAND_CAP]

    preds = _predict_robust(kernel, configs)
    pairs = [(c, p) for c, p in zip(configs, preds) if p.is_known]
    valid = [(c, p) for c, p in pairs if p.valid] or pairs

    # --- promote (soft up) + DEMOTE (soft down, reversible, bounded) rerank ---
    # Two kernel classes skip promote (pure exploration, no anchoring):
    #   · weak anchor (false peak): promoting best_usable would steer the search into the weak/timeout region (syr2k/syrk cause ①);
    #   · OP-EXPLORE kernels: structural re-exploration is meant to FIND DIFFERENT STRUCTURES; promote would anchor it
    #     back to the current structure → must skip promote (otherwise OP-EXPLORE degrades to "explore around the current
    #     structure" = half an OP-B). Keep only demote (avoid timeouts) + explore diversity.
    eff_promote = [] if (kernel in WEAK_ANCHOR_SET or operator == "OP-EXPLORE") else promote_rules
    valid.sort(key=lambda x: effective_perf(
        x[1].perf,
        promote_score(kernel, _norm_point(x[0].to_point()), eff_promote),
        demote_penalty(kernel, _norm_point(x[0].to_point()), demote_rules)))
    n_demote = sum(1 for c, _ in valid
                   if demote_penalty(kernel, _norm_point(c.to_point()), demote_rules) > 1.0)

    # --- dedup vs prior rounds ---
    valid_new = [(c, p) for c, p in valid
                 if (kernel, canonical_key_from_point(_norm_point(c.to_point()))) not in seen]

    # --- meta-level OPERATOR scope (LOOP_PROTOCOL §5/§6 step1): scope the pool BEFORE selection.
    #     OP-B brackets the elite's copies (both sides); OP-C = whole pool. Never empties (falls back
    #     to broad), and diversity/forbid/real-synth still apply on the scoped subset (§5.3). ---
    # One to_point() computes point + copies; cache the point for targeted diversity (avoids family-bias calling
    # to_point() again = double cost stall)
    _pt_by_cid = {}
    cands_c = []
    for c, p in valid_new:
        _pt = _norm_point(c.to_point())
        _pt_by_cid[id(c)] = _pt
        cands_c.append(((c, p), max_nest_copies(kernel, _pt)))
    # copies gate (2026-06-29, smarter-blind): cut the KNOWN-BAD region of the whole pool BEFORE the near/blind split
    #   → the blind half avoids it too (answers "blind must not misbehave either"). ceil=max(feasible copies)×1.5 cuts
    #   DSP-overflow/timeout monsters FOR ALL KERNELS (fixes 3mm {L4,L6,L7,L8} 547% overflow, copies 400>120);
    #   floor=16 only for hard kernels (cuts low-parallel junk), otherwise floor=1 (cuts only baseline). See state.explore_copies_gate.
    if operator in ("OP-EXPLORE", "OP-C"):             # both broad operators are gated (OP-B already brackets the best_copies window)
        _gate = explore_copies_gate(kernel)
        if _gate:
            _lo, _hi = _gate
            _before = len(cands_c)
            _gated = [it for it in cands_c if _lo < it[1] <= _hi]
            if _gated:                                     # never empties (if empty keep the original set, i.e. no gating)
                cands_c = _gated
                print(f"        copies gate (incl. blind): ({_lo},{_hi:.0f}] → {_before}→{len(cands_c)} candidates "
                      f"(cut DSP-overflow/timeout monsters{'+low-parallel junk' if _lo > 1 else '+baseline'})")
        # DSP-overflow structure filter (smarter-blind, incl. the blind half): cut candidates whose PARA+PIPE config is
        #   element-wise ≥ some R0/R1 measured DSP-overflow design = at least as aggressive everywhere → at least as
        #   overflowed (SOUND: DSP overflow only, monotone; PIPE included to avoid flatten misjudgement; verified 0 false
        #   kills of any feasible design). Fixes known junk like 3mm {L4,L6,L7,L8} 547% overflow that blind would still
        #   sample. Zero-leakage (own R0/R1 overflow results).
        _bad = bad_structures(kernel)
        if _bad:
            _before2 = len(cands_c)
            _kept = [it for it in cands_c
                     if not dominated_by_bad(kernel, _pt_by_cid.get(id(it[0][0])) or _norm_point(it[0][0].to_point()), _bad)]
            if _kept and len(_kept) < _before2:            # never empties
                cands_c = _kept
                print(f"        DSP-overflow filter (incl. blind): cut {_before2 - len(cands_c)} candidates dominating known overflows")
        # GNN-slow-cut (2026-07-01, sample-efficiency): cut obviously slow designs with GNN-pred > GNN_SLOW_MULT × best →
        #   blind no longer ignores the GNN and sends them to real synthesis (fixes the fdtd-2d-large {L0:32} waste:
        #   GNN-pred 1.8M / actual 75M / best 89K).
        #   Safety argument: the GNN UNDER-estimates latency → anything it predicts >> best is only slower in reality → cutting
        #   is fair; a large margin (5×) protects near-good (pred≈best).
        # GNN-slow-cut REVERTED (2026-07-01, empirically unsafe): verification found the GNN not only under-estimates
        #   junk but also SEVERELY OVER-predicts good designs — the BEST (true 1.0×) of adi/jacobi-2d/symm-opt-medium was
        #   predicted 15-412× slow. Junk (75M) was predicted only 20-25×, OVERLAPPING the good designs' predictions
        #   (11.5-412×) → no threshold separates "low-parallel junk" from "low-parallel optimum" (the GNN predicts both
        #   as slow). For kernels where "low-parallel is optimal" (adi etc.), GNN-cut would kill their best → unsafe;
        #   never prune by GNN prediction.
    scoped = scope_candidates(operator, cands_c, best_copies)
    valid_scoped = [it for it, _ in scoped]

    # --- DIVERSITY-select (cost-aware: low-bucket tilt + flatten-aware) within the operator's scope ---
    # The baseline fallback is R0-only (cold-start floor, guarantees every kernel ≥1 USABLE as an R1 anchor). R1+ does
    # not inject it: an R0 USABLE anchor exists, and dedup would filter the baseline anyway (LOOP_PROTOCOL §4; consistent
    # with build_designs_round0.pg_top10).
    is_r0 = (ROUND == "R0")
    try:                                   # round number (local-refine seeds start at R3+)
        _RNUM = int(str(ROUND).lstrip("Rr"))
    except ValueError:
        _RNUM = 0
    base_pt = _baseline_point([c for c, _ in valid_scoped]) if is_r0 else None
    base_ck = canonical_key_from_point(_norm_point(base_pt)) if base_pt is not None else None
    if is_r0 and PHASE == "probe":
        # Two-phase, phase 1 (probe): baseline + max-unroll safe ramp (_probe_ramp), locating each kernel's timeout
        # ceiling; also cache the stratified diverse pool (_pool_cache_r0/<kernel>.json) so the adapt phase can pick
        # the second seed batch without a GPU.
        out = _probe_ramp(kernel, valid_scoped, skip_ck=base_ck)
        POOL_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        (POOL_CACHE_DIR / f"{kernel}.json").write_text(
            json.dumps(pool_cache_features(kernel, valid_scoped), ensure_ascii=False))
    else:
        # Seed reservation (bypass the GNN, guaranteed synthesis) — enabled for R0 + R2+ OP-EXPLORE (2026-06-30 R2 redo):
        #   bypassing the GNN = seeds are CONCRETE design points sent straight to real synthesis, not GNN-ranked into the
        #   pool → good structures the GNN misses (deep-combo miscalibration) are still sampled.
        #   Two structural families (zero-leakage, only source nest structure + own R0/R1 feasibility):
        #     · deep-para (nest-combo; memory kernels are skipped inside the function — they time out and gain nothing);
        #     · flatten (all kernels — winning direction for gemver/cov/corr).
        #   R0 takes the max tier (frac 1.0); R2+ skips already-synthesised → automatically takes the NEW 0.5/0.25 factor
        #   variants (keeps covering that family's factor space):
        #     ① known feasible family → new factor variant (exploit, bypass GNN so it is not missed);
        #     ② structural family not covered in R0/R1 → systematic enumeration of representatives (explore-new = find new
        #        structure, not blind luck).
        #   Fixes COLLAPSE kernels (gemm-p-large): deep-para seeds GUARANTEE sampling of the tractable deep-structure region
        #     (the old pure-blind version never hit it → lost 21×). COLLAPSE/hard-compute kernels get more deep seeds
        #     (_N_SEED_HARD). The rest of the GNN pool: near-good (① refine) + smart-blind (③).
        # R2+ three-way split (2026-06-30 redo, zero-leakage: COLLAPSE/weak status + roofline headroom) — fixes the
        #   regression "seeds for all kernels → crowd out the near-good win" (old version lost jacobi-2d 1.51×/mvt-medium
        #   1.19× to seed slot-stealing). Seed count depends on WHETHER THE KERNEL HAS A GOOD STRUCTURE + headroom,
        #   protecting the exploit win:
        #     · COLLAPSE/weak anchor (no good structure, near-good = bad region): many seeds (_N_SEED_HARD) to find structure, no win to crowd out;
        #     · high-headroom non-COLLAPSE (has structure but has room): few seeds (_N_SEED_HIGH_HR=2) to explore new → enough near-good slots to protect the win;
        #     · low-headroom non-COLLAPSE (near floor = near optimal): no seeds (exploring is wasted) → pure near-good refine, win not crowded out.
        is_r2plus = (not is_r0) and operator == "OP-EXPLORE"
        _collapse_or_weak = (kernel in COLLAPSE_SET) or (kernel in WEAK_ANCHOR_SET)
        _high_hr = blind_heavy(kernel)        # high-headroom compute or memory (best-found may be suboptimal → worth exploring new)
        if is_r0:
            n_deep, n_flat = N_SEED, N_FLAT
        elif LLM_SEEDS:
            n_deep, n_flat = 0, 0                          # [looptailor] direction decided by the LLM
        elif _collapse_or_weak:
            n_deep, n_flat = _N_SEED_HARD, N_FLAT          # no good structure → many seeds to find structure (deep+flatten)
        elif is_r2plus and _high_hr:
            n_deep, n_flat = _N_SEED_HIGH_HR, 0            # high hr → few seeds to explore new, keep near-good slots to protect the win
        else:
            n_deep, n_flat = 0, 0                          # low hr non-COLLAPSE → no seeds, pure near-good refine
        if n_deep + n_flat > 0:
            _seen_cks = {ck for (k_, ck) in seen if k_ == kernel}   # already synthesised for this kernel → seeds take unsynthesised new variants
            skip0 = ({base_ck} if base_ck else set()) | _seen_cks
            seeds = _nest_seed_points(kernel, ds, n_deep, skip0)
            flat_seeds = (_flatten_seed_points(kernel, ds, n_flat,
                          skip0 | {canonical_key_from_point(p) for p in seeds}) if n_flat else [])
            seeds = seeds + flat_seeds                      # deep-para + flatten families merged into the reservation
        else:
            seeds = []
        if LLM_SEEDS and not is_r0:                        # [looptailor] LLM-proposed, guard-validated seeds
            _seen_l = {ck for (k_, ck) in seen if k_ == kernel}
            seeds = _llm_seed_points(kernel, max(0, n - 1), ({base_ck} if base_ck else set()) | _seen_l)
            if seeds:
                print(f"        [looptailor] LLM seeds: {len(seeds)} (validated proposals, bypass GNN)")
            # [looptailor-v3] evidence-immune coverage quota (bypasses GNN AND the LLM's judgment)
            _qskip = ({base_ck} if base_ck else set()) | _seen_l | {canonical_key_from_point(p) for p in seeds}
            _quota = _quota_points(kernel, _qskip)
            if _quota and len(seeds) + len(_quota) <= max(1, n - 1):
                for _qpt, _qtag in _quota:
                    _ORIGIN[canonical_key_from_point(_qpt)] = _qtag
                    seeds.append(_qpt)
                print(f"        [looptailor-v3] coverage quota: {len(_quota)} ({_quota[0][1].split(':')[1]})")
        # R3+ constructive local-refine seeds (2026-07-30): fill the gap "found a good structure but never refined
        #   parameters around it" (own statistics: of 619 real syntheses only 30 landed in the best's single-loop
        #   neighbourhood, 10/20 kernels had zero neighbours; see local_refine_seeds docstring). Certified near sweet
        #   spot (OP-B/OP-C) is refine-dominant; uncertified (OP-EXPLORE) is half refine, half broad explore.
        #   COLLAPSE/weak anchors are skipped — their best IS a bad point; they need structure, not refinement (same
        #   gating as near-good). The budget cap keeps total seeds ≤ n-1, leaving at least 1 slot for the pool.
        # ladder kernels (per the probe classifier): from R1 enable "winner lever-stacking" seeds — max-out a
        #   single slot of the best / flatten variants, priority = largest factor first (the seeded form of LLM-DSE's
        #   winning move). Valley kernels never reach here (_ladder_signal=False → this block is a no-op, R1-R4 run
        #   the unmodified baseline round pipeline).
        _is_ladder = (not is_r0) and best_point and _ladder_signal(kernel) and not LLM_SEEDS
        if _is_ladder and _RNUM >= 1 and not _collapse_or_weak:
            _n_lad = min(int(os.environ.get("FORGE_N_LADDER", "4")),
                         max(0, n - 1 - len(seeds)))
            if _n_lad > 0:
                _seen_r = {ck for (k_, ck) in seen if k_ == kernel}
                _skip_r = (({base_ck} if base_ck else set()) | _seen_r
                           | {canonical_key_from_point(p) for p in seeds})
                _stack = local_refine_seeds(kernel, ds, _n_lad, _skip_r, best_point,
                                            ladder=True)
                if _stack:
                    print(f"        lever-stacking seeds: {len(_stack)} (ladder kernel, max-out neighbours of best)")
                    seeds = seeds + _stack
        if _RNUM >= 3 and best_point and not _collapse_or_weak and not _is_ladder and not LLM_SEEDS:
            _n_ref = _N_REFINE_SETTLED if operator in ("OP-B", "OP-C") else _N_REFINE
            _n_ref = min(_n_ref, max(0, n - 1 - len(seeds)))
            if _n_ref > 0:
                _seen_r = {ck for (k_, ck) in seen if k_ == kernel}
                _skip_r = (({base_ck} if base_ck else set()) | _seen_r
                           | {canonical_key_from_point(p) for p in seeds})
                _refine = local_refine_seeds(kernel, ds, _n_ref, _skip_r, best_point)
                if _refine:
                    print(f"        local-refine seeds: {len(_refine)} (bypass GNN pool, 1-coordinate neighbours of best)")
                    seeds = seeds + _refine
        # explore gate (structural diversity _diverse_take, inter-group farthest-first):
        #   R0 explores everything; R1+ explores COLLAPSE kernels (best=baseline); R2+ additionally OP-EXPLORE kernels → reopen the structural axis.
        n_norm = (n - 1 - len(seeds)) if is_r0 else max(1, n - len(seeds))   # R2+ also reserves slots for seeds (keeps total = n)
        _explore = (is_r0 or (kernel in COLLAPSE_SET) or (kernel in WEAK_ANCHOR_SET)
                    or operator == "OP-EXPLORE")
        # Targeted diversity sampling (2026-06-29): for OP-EXPLORE non-COLLAPSE kernels, BIAS by the R0/R1 measured
        #   feasible-fast structural families — FRAC_NEAR (70%) to the "near-good region" (parallel-loop set + copies tier
        #   resembling designs that were fast in R0/R1), remaining 30% kept for blind farthest-first (guards against missing
        #   unseen good structures). Fixes blind systematically missing the good-structure region on high-headroom kernels
        #   (covariance/gemver). COLLAPSE kernels (best is bad too, "good region" = bad region) skip this → pure blind +
        #   hard gate to find structure. Zero-leakage (FORGE's own R0/R1 measurements).
        # [looptailor] fill-slot mode is the LLM's decision (rules/R{n}/pool_mode.json: refine|explore|mixed);
        #   the algorithmic gate (OP-EXPLORE ∧ not collapse/weak ∧ headroom-based FRAC_NEAR) is only the fallback
        #   when the LLM gave no usable pool_mode (recorded in the log so the fallback count is auditable).
        _pm = _llm_pool_mode(kernel) if (LLM_SEEDS and not is_r0) else None
        good_pts = (feasible_fast_points(kernel) if ((_pm in ("refine", "mixed")) or
                                                     (_pm is None and operator == "OP-EXPLORE" and not is_r0
                                                      and not _collapse_or_weak)) else [])
        if _pm == "explore":
            good_pts = []                                  # LLM asked for pure structural exploration
        if good_pts and len(valid_scoped) > max(1, n_norm):
            near, far = [], []
            for it in valid_scoped:
                _pt = _pt_by_cid.get(id(it[0])) or _norm_point(it[0].to_point())   # reuse cached point (fast)
                (near if near_good(kernel, _pt, good_pts) else far).append(it)
            if _pm == "refine":
                _frac = 1.0
            elif _pm == "mixed":
                _frac = 0.5
            else:
                _frac = FRAC_NEAR_HI if blind_heavy(kernel) else FRAC_NEAR   # high-headroom/memory kernels more blind, low-headroom more refine
            n_near = max(1, round(_frac * n_norm))
            if _pm == "refine" and n_norm >= 2:
                n_near = n_norm - 1                        # [looptailor-v2] blind floor: v1's big jumps (mvt 52x, doitgen 19x)
                                                           # all came from blind slots, so refine mode also keeps 1 blind slot
            out_near = _diverse_select(kernel, near, n_near, skip_ck=base_ck, explore=True) if near else []
            out_far = _diverse_select(kernel, (far or valid_scoped), max(1, n_norm - len(out_near)),
                                      skip_ck=base_ck, explore=True)
            seen_ck, out = set(), []
            for pt, pf in (out_near + out_far):            # near first + blind fills the rest, dedup
                ck = canonical_key_from_point(pt)
                if ck not in seen_ck:
                    seen_ck.add(ck); out.append((pt, pf))
                    _ORIGIN.setdefault(ck, "pool:near" if len(out) <= len(out_near) else "pool:blind")  # [looptailor]
            out = out[:max(1, n_norm)]
            print(f"        targeted diversity [pool_mode={_pm or 'algo'}]: near-good {len(near)}/{len(valid_scoped)} candidates → take {len(out_near)} near + "
                  f"{len(out) - len(out_near)} blind (biased to R0/R1 feasible-fast structural families)")
        else:
            out = _diverse_select(kernel, valid_scoped, max(1, n_norm), skip_ck=base_ck,
                                  explore=(_explore or _pm == "explore"))
            for pt, _ in out:                              # [looptailor] provenance bookkeeping
                _ORIGIN.setdefault(canonical_key_from_point(pt), "pool:blind" if _pm == "explore" else "pool:diverse")
            if _pm is not None:
                print(f"        [looptailor] pool_mode={_pm} (LLM) → diverse fill explore={_explore or _pm == 'explore'}")
        if seeds:                                          # add the deep seeds to the selection (bypass GNN ranking, guaranteed synthesis)
            pred = {canonical_key_from_point(_norm_point(c.to_point())): float(p.perf) for c, p in pairs}
            out_cks = {canonical_key_from_point(pt) for pt, _ in out}
            for spt in seeds:
                sck = canonical_key_from_point(spt)
                if sck not in out_cks:
                    out.append((spt, pred.get(sck, float("inf"))))  # perf for display only; selection is independent of the GNN
    if base_pt is not None:                                # n-th slot: structural baseline fallback
        base_perf = next((float(p.perf) for c, p in pairs
                          if canonical_key_from_point(_norm_point(c.to_point())) == base_ck),
                         float("inf"))
        out.append((_norm_point(base_pt), base_perf))
    for pt, _ in out:
        seen.add((kernel, canonical_key_from_point(pt)))  # intra-round dedup
    return out, mode, len(configs), n_demote, len(out), operator, len(valid_scoped)


def build_kernel(kernel: str, seen, promote_rules, demote_rules, n: int = TOP_N,
                 operator: str = "OP-C", best_copies=None, best_point=None) -> List[Dict]:
    pg, mode, ncand, n_demote, n_new, op, n_scoped = pg_top10_r1(
        kernel, seen, promote_rules, demote_rules, n, operator, best_copies, best_point)
    recs = [{"kernel": kernel, "canonical_key": canonical_key_from_point(pt),
             "pragma_dict": pt, "source": f"forge_{ROUND.lower()}", "pg_rank": i + 1, "pg_pred_perf": perf,
             "origin_tag": _ORIGIN.get(canonical_key_from_point(pt), "pool")}   # [looptailor] provenance
            for i, (pt, perf) in enumerate(pg)]
    print(f"  {kernel:16} [{op}] mode={mode:9} cands={ncand:>6} demoted={n_demote:>4} "
          f"op-scoped={n_scoped:>5}  {ROUND} new designs={len(recs)}")
    return recs


def _load_operators(round_tag: str) -> dict:
    """{kernel: 'OP-A'|'OP-B'|'OP-C'|'OP-D'} from rules/R{n}/operators.json (the LLM's assignment), or {}."""
    p = _HERE / "rules" / round_tag / "operators.json"
    if p.is_file():
        return json.loads(p.read_text())
    return {}


def main() -> int:
    global ENUM_THRESHOLD, SAT_NODES, DEVICE, ROUND, PHASE, PARTIAL_DIR, OUT_FILE  # noqa: PLW0603
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", default="R1", help="R1 / R2 / ... (default R1; selects which round's rules to read and which catalog to write)")
    ap.add_argument("--phase", default=None, choices=["probe"],
                    help="R0 two-phase, phase 1 'probe' (baseline + safe ramp, probes each kernel's timeout ceiling); omit = single-phase / R1+")
    ap.add_argument("--kernels", default=None, help="comma-separated; default all 20")
    ap.add_argument("--top-n", type=int, default=TOP_N)
    ap.add_argument("--device", default=DEVICE)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    DEVICE = args.device
    ROUND = args.round
    PHASE = args.phase
    if PHASE == "probe" and ROUND != "R0":
        sys.exit("--phase probe is only valid with --round R0 (two-phase, phase 1)")
    _n = int(ROUND.lstrip("Rr"))
    if ROUND == "R0" and PHASE == "probe":              # two-phase, phase 1: separate partial/catalog
        PARTIAL_DIR = _SL / "forge" / "_partial_round0_probe_forge"
        OUT_FILE = args.out or (_SL / "forge" / "designs_round0_probe_forge.json")
    else:
        PARTIAL_DIR = _SL / "forge" / f"_partial_round{_n}_forge"
        OUT_FILE = args.out or (_SL / "forge" / f"designs_round{_n}_forge.json")

    # Guard (LOOP_PROTOCOL §4): R1+ MUST build with a validated ruleset. R0 is rule-free by design
    # (broad seed). Since load_rules now tolerates a missing rules.json (for the clean R0 start), a
    # forgotten prep/rules step would otherwise SILENTLY build R1+ rule-less — this stops that.
    _rules_file = _HERE / "rules" / ROUND / "rules.json"
    if _n >= 1 and not _rules_file.is_file():
        sys.exit(
            f"\n{ROUND} requires rules, but {_rules_file} was not found\n"
            f"  From R1 on, rule learning must run before every build. First run:\n"
            f"    python synthesis_loop/loop/round.py prep  --round {ROUND}   # evidence + prompts\n"
            f"    # → LLM agent reads prompts/ and writes rules/{ROUND}/proposed.json\n"
            f"    python synthesis_loop/loop/round.py rules --round {ROUND}   # guardrail → rules.json\n"
            f"  then rerun this build. (Only R0 may explore broadly without rules.)\n")

    promote_rules, demote_rules = load_rules(ROUND)
    seen = load_seen()
    frozen = frozen_kernels(ROUND)                  # PROTOCOL §3.4: skip saturated kernels (empty in early rounds)
    # meta-level operator assignment (LOOP_PROTOCOL §5): activates from R2 (state from R0..R{n-1});
    # R0/R1 keep states={} → operator defaults to OP-C broad → IDENTICAL to original behaviour.
    states = all_states(_n - 1) if _n >= 2 else {}
    op_assign = _load_operators(ROUND) if _n >= 2 else {}
    # explore gate (LOOP_PROTOCOL structural axis, from R1): COLLAPSE kernels (best still baseline = R0 under-sampled)
    # → R1 re-samples them with structural diversity (explore=True); other kernels are pure rule exploitation
    # (explore=False). Zero-leakage: reads only FORGE's own DB.
    global COLLAPSE_SET, WEAK_ANCHOR_SET
    COLLAPSE_SET = collapse_kernels(_n - 1) if _n >= 1 else set()
    # weak-anchor gate (from R1): kernels whose best has parallelism but is a "false peak" (high headroom + high timeout,
    # all good structures timed out) → also enable explore (structural re-exploration) + skip promote (promoting a weak
    # anchor steers into the weak region, counter-productive). Zero-leakage: roofline + own DB.
    WEAK_ANCHOR_SET = weak_anchor_kernels(_n - 1) if _n >= 1 else set()
    _envk = os.environ.get("FORGE_KERNELS", "").strip()          # [looptailor-v3] pilot subset switch
    kernels = ([k.strip() for k in args.kernels.split(",")] if args.kernels
               else ([k.strip() for k in _envk.split(",") if k.strip()] if _envk
                     else list(KERNELS_SMALL) + list(KERNELS_MEDIUM) + list(KERNELS_LARGE)))
    PARTIAL_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Assembling FORGE {ROUND} synthesis catalog: {len(kernels)} kernels, top-{args.top_n}")
    print(f"  rules: promote={len(promote_rules)} demote={len(demote_rules)}; "
          f"already synthesised (dedup base) {len(seen)} designs")
    print(f"  COLLAPSE kernels (explore on): {sorted(COLLAPSE_SET) if COLLAPSE_SET else 'none'}")
    print(f"  weak-anchor kernels (explore on + skip promote): {sorted(WEAK_ANCHOR_SET) if WEAK_ANCHOR_SET else 'none'}")
    print(f"  saturated/frozen (skipped): {sorted(frozen) if frozen else 'none'}\n")

    N = len(kernels)
    for i, kernel in enumerate(kernels, 1):
        pf = PARTIAL_DIR / f"{kernel}.json"
        if pf.is_file():
            print(f"  [{i}/{N}] {kernel:16} [done, skipped]")
            continue
        if kernel in frozen:
            print(f"  [{i}/{N}] {kernel:16} [saturated/frozen, skipped]")
            continue
        st = states.get(kernel, {})
        operator = op_assign.get(kernel) or st.get("suggested_op", "OP-C")   # assignment > suggestion > broad
        if operator == "OP-D":                         # explore + refine both saturated (dry_streak≥DRY_FREEZE) → freeze, stop synthesising this kernel entirely
            print(f"  [{i}/{N}] {kernel:16} [OP-D frozen (explore + refine saturated), skipped]")
            continue
        print(f"  [{i}/{N}] {kernel} [{operator}] ...")
        t = time.time()
        try:
            recs = build_kernel(kernel, seen, promote_rules, demote_rules, args.top_n,
                                operator, st.get("best_copies"), st.get("best_point"))
            pf.write_text(json.dumps(recs, indent=2, ensure_ascii=False))
            print(f"  [{i}/{N}] {kernel} {time.time()-t:.0f}s → {pf.name}")
        except Exception as e:
            print(f"  [{i}/{N}] {kernel:16} [ERROR] {type(e).__name__}: {e}")
        finally:
            _free_memory()                 # prevent cross-kernel memory accumulation → OOM (root cause of the R1 build dying at kernel 13)

    catalog: List[Dict] = []
    for kernel in KERNELS_ALL:
        pf = PARTIAL_DIR / f"{kernel}.json"
        if pf.is_file():
            catalog.extend(json.loads(pf.read_text()))
    OUT_FILE.write_text(json.dumps(catalog, indent=2, ensure_ascii=False))
    print(f"\nwrote {len(catalog)} FORGE {ROUND} designs → {OUT_FILE}")
    # Robustness: every requested kernel must produce a partial (≥1 design). Otherwise build_kernel raised and the
    # try above swallowed it; silently skipping would leave that kernel with 0 syntheses (especially dangerous in
    # unattended long runs). Non-zero exit → run_r0.sh's set -e halts so the operator can intervene; kernels without
    # a partial are retried automatically on rerun (the pf.is_file() skip above only applies to successful kernels).
    failed = [k for k in kernels if k not in frozen
              and not ((PARTIAL_DIR / f"{k}.json").is_file()
                       and json.loads((PARTIAL_DIR / f"{k}.json").read_text()))]
    if failed:
        print(f"{len(failed)} kernel build(s) failed / 0 designs: {failed} → returning 1 (set -e halts; rerun resumes after fixing).")
        return 1
    print(f"  next: run synth_runner.py on this catalog for {ROUND} real synthesis (round_tag={ROUND})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
