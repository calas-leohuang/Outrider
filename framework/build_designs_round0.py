#!/usr/bin/env python3
"""build_designs_round0.py — assemble the FORGE R0 to-synthesise catalog (FORGE-only).

**Produces only FORGE's own DSE top-10** (per kernel), written as a synth_runner-compatible designs JSON.
The HARP baseline is **not produced here**:
  - run HARP DSE separately (baselines/harp_baseline) to get its top-10, then synthesise
The two are joined with FORGE only at the comparison stage. (HARP's GT legacy DB is never touched.)

  FORGE top-10: adaptive generation (tiny kernels: full enumeration / others: coverage saturation)
                → HARP-GNN batch ranking → top 10.

Isolation: FORGE candidate generation uses only its own ds_config + coverage rules; ranking uses the shared
      HARP-GNN (prediction, not gt_lookup); HARP's GT ground-truth results are never touched and never
      enter rule learning.

⚠️ Ranking is slow (~250 designs/s). Resumable: each kernel is stored in _partial_round0_forge/<kernel>.json;
   a re-run skips completed kernels.

Run (must use the GNN-DSE environment):
    cd FORGE
    python synthesis_loop/build_designs_round0.py   # (inside the GNN-DSE conda env)
"""
from __future__ import annotations

import argparse
import os
import json
import sys
import time
import warnings
from pathlib import Path
from typing import Dict, List, Optional, Tuple

warnings.filterwarnings("ignore")

import functools
print = functools.partial(print, flush=True)   # flush every print so progress is visible live

# [FORGE-CoGNN] This file sits two levels deeper than its original location → ROOT must be this copy's
#   directory, otherwise outputs land in a non-existent FORGE/baselines/synthesis_loop/. This directory
#   must also be first on sys.path, otherwise the original egraph_pragma_merlin under FORGE/ gets
#   imported (silent failure, invisible).
ROOT = Path(__file__).resolve().parent                 # = FORGE/baselines/forge_cognn/
if str(ROOT) in sys.path:
    sys.path.remove(str(ROOT))
sys.path.insert(0, str(ROOT))

from egraph_pragma_merlin.kernels import (
    KERNELS_ALL, KERNELS_SMALL, KERNELS_MEDIUM, KERNELS_LARGE)
from egraph_pragma_merlin.egraph_builder import adaptive_merlin_dse, MerlinSaturationConfig
from egraph_pragma_merlin.ground_truth_db import canonical_key_from_point
# [FORGE-CoGNN] Controlled comparison FORGE-CoGNN: predictor swapped to CoGNN (interface equivalent to
#   HARPGNNOracle). Search logic is untouched — that is what "controlled" means: fixed search, only the
#   predictor changes.
from cognn_oracle import CoGNNOracle as HARPGNNOracle

PARTIAL_DIR = ROOT / "forge" / "_partial_round0_forge"
OUT_FILE    = ROOT / "forge" / "designs_round0_forge.json"

TOP_N = 10
# Only tiny kernels (jacobi-1d 2.9k / stencil 7.6k) go through full enumeration (tens of seconds);
# all medium+large kernels go through FORGE coverage saturation (candidates bounded by SAT_NODES, fast ranking).
# ↓ Aligned with HARP's DSE search budget so the FORGE-vs-HARP search limits are identical → the comparison
#   is purely about selection strategy (FORGE diversity+rules vs HARP GNN-argmax), no "who searched more" dispute.
#   Source: HARP/src/dse.py:909  `while (time-timer)<self.timeout and self.explored_point<75000`
#                  dse.py:329  self.timeout = 60*60 = 3600s.
ENUM_THRESHOLD = 75_000         # ≤ this → full enumeration (= HARP: design space ≤75000 is explored exhaustively)
SAT_NODES = 75_000              # saturation node cap = 75000 (single knob, aligned with HARP)
SAT_TIME  = 3600.0              # per-kernel saturation time cap in s (= HARP self.timeout = 3600)
CAND_CAP  = 75_000              # design-point safety cap (= HARP explored_point<75000); rarely hit with SAT_NODES=75000
DEVICE    = "cuda"              # GNN oracle device: 'cuda' (GPU, frees CPU for saturation) / 'cpu'


def _norm_point(point: Dict) -> Dict:
    """Normalise a pragma_dict: tensor→int, ''→'NA' (consistent with the catalog format)."""
    out: Dict = {}
    for k, v in point.items():
        if hasattr(v, "item"):
            try:
                v = int(v.item())
            except Exception:
                pass
        if isinstance(v, float):
            v = int(v)
        if v == "" or v is None:
            v = "NA"
        out[k] = v
    return out


def _baseline_point(configs) -> Optional[Dict]:
    """Structural baseline: every PARA=1 / PIPE=off / TILE=1 — a guaranteed-synthesisable safe anchor.

    Rationale (first principles, not tuned on results, zero-leakage): the "do nothing" design PARA=1 (no
    unroll) + PIPE=off (no pipeline → no flatten hang) + TILE=1 (no tiling) → minimal resources, fastest
    synthesis, always synthesises (e.g. adi's all-1 baseline produced 515681 cycles). Used as a floor so every kernel
    has ≥1 valid design. Slot names are taken from any config in the pool (only existing slots are set).
    """
    if not configs:
        return None
    pt: Dict = {}
    for s in configs[0].to_point().keys():
        pt[s] = "off" if s.startswith("__PIPE__") else 1   # PARA/TILE → 1, PIPE → off
    return pt


def _copies_bucket(copies: int) -> int:
    """copies (product of PARA factors) bucketing — the R0 **seed-selection bucketing axis** (2026-06-19 empirical:
    covers moderate winners better than eff, see _diverse_select). The DSP_CAP hard prune also uses max_nest_copies."""
    if copies <= 16:    return 0
    if copies <= 128:   return 1
    if copies <= 1024:  return 2
    return 3


# ── hardness axis (introduced 2026-06-19, removed from R0 seed selection 2026-06-20; metric kept for R1) ──────
# No longer used by R0 seed selection : R0 real synthesis of an earlier development iteration (4 wins/9 ties/7 losses) refuted "make hard compute
#   kernels conservative" — hard kernels lost because _diverse_select's pop(3) dropped high-copies winners with
#   IR<IR_MAX that could synthesise, not because of the quota; and being conservative starved bucket-2 winners.
#   Fix: see the bucket-3 handling in _diverse_select + _r0_quota.
# The metric itself is valid (total_ops+reuse, corr 0.69 predicts timeout rate); kept for R1 (e.g. more climb rounds for hard kernels).
# **hardness = IR(=eff×ops, fully unrolled = total_ops) + reuse (reduction dependency-chain depth IR can't count)**. Thresholds = host-calibrated constants.
_HARD_OPS = 5_000_000      # total ops (=fully-unrolled IR) > 5M = huge kernel: adi/gemm-p-large/fdtd-2d-large/symm-opt-medium
_HARD_REUSE = 65           # reduction depth > 65 = hard deep-accumulation scheduling: syrk/syr2k (moderate ops, structurally hard beyond IR)


def _is_hard_compute(kernel: str) -> bool:
    """Hard compute kernel test (static, zero-leakage): bound=compute and (total_ops>5M or reuse>65).
    2026-06-20: no longer called by R0 seed selection (hardness quota removed); kept for R1 (e.g. more climb rounds for hard kernels). """
    from egraph_pragma_merlin.roofline import floor_info
    fi = floor_info(kernel)
    if not fi or fi.get("bound") != "compute":
        return False
    total_ops = (fi.get("total_mult", 0) or 0) + (fi.get("total_add", 0) or 0)
    return total_ops > _HARD_OPS or (fi.get("reuse", 0) or 0) > _HARD_REUSE


def _r0_quota(kernel: str) -> Dict[int, int]:
    """Roofline static prior sets the **copies bucket 0/1/2** quota (zero-leakage: source + xcu200 datasheet only, computable before synthesis).
    Evidence (R0+R1 measured on our own synthesis): corr(copies,cyc) compute-bound **−0.30** (more PARA unroll → faster) → **aggressive** {3,3,4};
    memory-bound **+0.14** (more unroll is waste, memory ports are the bottleneck) → **conservative** {5,3,2}. Must be applied to copies
    buckets, not eff buckets (eff includes pipeline, which speeds up both bounds; corr(eff,cyc) can't separate them). Bucket 3 is not
    here — see _diverse_select's separate reservation.
    hardness modulation removed (refuted by R0 real synthesis of an earlier development iteration) : making "hard compute kernels" conservative {5,3,2} did not help —
    the kernels it flagged either had their winner in bucket 3 (quota irrelevant, handled by _diverse_select's bucket-3 slot) or in bucket 2 but starved
    by the conservative quota (some winners sit in bucket 2 with largish copies; a conservative quota gives bucket 2 too few slots and misses them).
    So hard compute kernels also go aggressive; high-copies winners are reached via _diverse_select's bucket-3 slot + R1 climbing.
    (_is_hard_compute kept for R1; R0 seed selection no longer uses it.)"""
    from egraph_pragma_merlin.roofline import floor_info
    fi = floor_info(kernel)
    aggressive = bool(fi and fi["bound"] == "compute")
    return {0: 3, 1: 3, 2: 4} if aggressive else {0: 5, 1: 3, 2: 2}


# ── shared seed-selection primitives (reused by _diverse_select / _probe_ramp / _adapt_select) ──────────────
def _nflat(pt: Dict) -> int:
    """Number of PIPE=flatten in this design = IR-blowup/OOM cost axis (invisible to the copies bucket)."""
    return sum(1 for k, v in pt.items() if k.startswith("__PIPE__") and v == "flatten")


# The single source of truth for effective parallelism (incl. pipeline auto-unroll) moved to the lightweight
# feasibility.py (no torch), so the R0 hardness ceiling and R1's combo_cliff timeout fence share one formula and
# can't drift. Alias imports keep the original call sites / exports (_eff_parallel) unchanged.
from egraph_pragma_merlin.feasibility import (  # noqa: E402
    eff_parallel as _eff_parallel, max_nest_copies as _max_nest_copies)


def _balanced_take(items, k):
    """items=[(pt,perf)] sorted by perf ascending; returns (chosen k, leftover). flatten/safe get about half
    each; the shorter side is topped up by the other, both sides still take best-perf first — explores
    flatten without sliding into all-flatten."""
    if k <= 0 or not items:
        return [], list(items)
    flat = [it for it in items if _nflat(it[0]) > 0]     # has flatten, perf-ascending preserved
    safe = [it for it in items if _nflat(it[0]) == 0]    # no flatten, perf-ascending preserved
    n_flat = min(len(flat), (k + 1) // 2)                # ceil → ~half for flatten
    n_safe = min(len(safe), k - n_flat)
    n_flat = min(len(flat), k - n_safe)                  # if safe is short, backfill with flatten to fill k
    chosen   = sorted(flat[:n_flat] + safe[:n_safe], key=lambda x: x[1])
    leftover = sorted(flat[n_flat:] + safe[n_safe:],  key=lambda x: x[1])
    return chosen, leftover


def _struct_sig(pt: Dict):
    """Structure signature = (has flatten?, set of parallelised loops) — the within-bucket "parallel structure" diversity axis (zero-leakage, pragma point only)."""
    ploops = frozenset(s for s, v in pt.items()
                       if s.startswith("__PARA__") and isinstance(v, int) and v > 1)
    return (_nflat(pt) > 0, ploops)


def _diverse_take(items, k):
    """items=[(pt,perf)] sorted by perf ascending; returns (chosen k, leftover). **R0/explore only**.
    One more axis than _balanced_take: group by **structure signature = (flatten?, which loops are parallelised)**
    and round-robin across groups → the same k darts cover many parallel structures, curing the GNN clustering
    inside one structure and missing loop-different winners.
    Group order uses **structural distance first (farthest-first)**, not GNN-perf: otherwise when #groups > k,
    round-robin only reaches the k groups with the best GNN-perf and drops GNN-underrated groups — the very
    "GNN-blind selection" structural diversity is meant to kill sneaks back at the group level, exactly hitting
    GNN-blind kernels (many groups, winner structure rated low by the GNN). Fix: anchor = the GNN-best group
    (one exploitation foothold), then repeatedly add the group "structurally farthest from the already-chosen
    ones" → even with k < #groups the k kept groups spread over structure space, leaving room for a GNN-underrated
    but structurally distinct winner.
    Zero-leakage: signature/distance use only source-level pragma structure, never any external version / HARP answers."""
    if k <= 0 or not items:
        return [], list(items)
    from collections import defaultdict
    groups = defaultdict(list)                          # sig -> [(orig_idx, item)], items still perf-ascending
    for i, it in enumerate(items):
        groups[_struct_sig(it[0])].append((i, it))
    def _sdist(a, b):                                   # structure distance = symmetric diff of parallel-loop sets + flatten mismatch
        return len(a[1] ^ b[1]) + (a[0] != b[0])
    _sigs = list(groups.keys())
    _anchor = min(_sigs, key=lambda s: groups[s][0][1][1])      # the group the GNN likes most = exploitation foothold
    _ord, _rem = [_anchor], [s for s in _sigs if s != _anchor]
    while _rem:                                         # farthest-first: add the group farthest from the chosen ones
        _nxt = max(_rem, key=lambda s: min(_sdist(s, o) for o in _ord))
        _ord.append(_nxt); _rem.remove(_nxt)
    order = [groups[s] for s in _ord]                   # across groups: structural distance first (not GNN-perf, see docstring)
    chosen, taken, pos = [], set(), {id(g): 0 for g in order}
    while len(chosen) < k:                              # round-robin the next item across groups (perf order within group)
        progressed = False
        for g in order:
            p = pos[id(g)]
            if p < len(g):
                oi, it = g[p]; pos[id(g)] = p + 1
                chosen.append(it); taken.add(oi); progressed = True
                if len(chosen) >= k:
                    break
        if not progressed:
            break
    leftover = sorted((it for i, it in enumerate(items) if i not in taken), key=lambda x: x[1])
    return chosen, leftover


def _diverse_select(kernel: str, valid, n_slots: int,
                    skip_ck=None, high_cap: int = 2, explore: bool = False):
    """copies bucketing + low-bucket-tilted quota + flatten awareness; picks n_slots seeds.
    **explore=True (R0 only, gated by is_r0)**: within a bucket use _diverse_take (flatten/safe + "which loops are
    parallelised" structural diversity, round-robin GNN-best across structure groups) → cures the GNN clustering
    that misses loop-different winners; explore=False (R1+): _balanced_take, pure perf order (rules already
    reranked; exploitation-first, no undirected diversity that would dilute the rules). See _diverse_take.

    **Bucketing axis = copies (= product of __PARA__ along the max nest path = DSP resources / parallel datapath count).**
    First-principles evidence (3 real winners): good designs all use pipeline (flatten) → this pushes eff (=PARA × pipeline
    auto-unroll) into high buckets (mvt eff480 / stencil 3906 / covariance 8000), while their copies stay in low/mid
    buckets (4 / 28 / 80). **eff bucketing therefore systematically misjudges "good pipelined designs" as large and dumps
    them into the crowded high bucket where the quota squeezes them out**; copies is not distorted by pipeline and keeps
    winners in the bucket they belong to by real resources → they get sampled. Winner copies span widely (4→80) → must
    spread low/mid/high along copies to cover each kernel's winner.
    **eff is not used in seed selection** (the old eff>4096 drop mis-killed high-eff but low-IR winners (e.g. eff=8000,
    IR=eff×ops=16000<IR_MAX)): synthesis tractability is handled upstream by filter_feasible's **IR_MAX (=eff×ops, the true
    OOM axis)**, not a coarse standalone eff threshold (which over-estimates low-ops kernels).
    Quota W=_r0_quota(kernel), a roofline prior **over copies buckets**: compute aggressive {3,3,4} / memory conservative {5,3,2} —
    our own R0+R1 measured corr(copies,cyc) compute −0.30 (more unroll → faster) vs memory +0.14 (more unroll is waste) supports it;
    must be on copies buckets not eff buckets (eff includes pipeline which speeds both bounds; can't separate). Within a bucket
    flatten/safe half each (_balanced_take) + best perf. skip_ck skipped.
    Zero-leakage: copies/flatten structure + GNN predictions only. high_cap deprecated, kept for compatibility.
    """
    buckets: Dict[int, list] = {}
    seen = set()
    for c, p in valid:
        pt = _norm_point(c.to_point())
        ck = canonical_key_from_point(pt)
        # skip_ck accepts a single value or a set (multiple cks must be skipped after probe reservation)
        _skip = (ck in skip_ck) if isinstance(skip_ck, (set, frozenset)) else (ck == skip_ck)
        if ck in seen or _skip:
            continue
        seen.add(ck)
        b = _copies_bucket(_max_nest_copies(kernel, c.to_point()))   # copies bucket (=DSP resource, raw point). Tractability already pruned
        buckets.setdefault(b, []).append((pt, float(p.perf)))        #   upstream by filter_feasible's IR_MAX(=eff×ops); no more eff>4096 (mis-kills covariance's low-ops high-eff winner)
    # ── bucket 3 (copies>1024) handling (2026-06-20: blunt pop(3) → gated by IR_MAX) ─────────────────
    # The old buckets.pop(3) dropped every copies>1024 design → mis-killed hard compute kernels' high-copies winners:
    # high-copies but low IR=eff×ops winners (e.g. copies~3840, IR~11520 < IR_MAX): large copies ≠ large IR, synthesisable
    # yet dropped (lost 9.9×); same for syrk copies=4000 IR=12000 (lost 12.9×). These designs already passed upstream
    # filter_feasible's IR_MAX (tractability axis) → keeping them is safe. **copies only governs resources (DSP_CAP hard prune)
    # + bucketing; it no longer overreaches into tractability → handed back to IR_MAX.**
    # Only compute kernels get 1 bucket-3 slot (winners are high-copies; more would mostly time out, R1 climbing fills in);
    # memory winners are low-copies → bucket 3 useless, still dropped.
    _take = _diverse_take if explore else _balanced_take   # R0 explore: add "parallel structure" diversity within bucket; R1+: pure perf
    out: list = []
    _b3 = buckets.pop(3, None)
    from egraph_pragma_merlin.roofline import floor_info as _floor_info
    _fi = _floor_info(kernel)
    if _b3 and _fi and _fi.get("bound") == "compute":
        _c3, _ = _take(_b3, 1)                 # 1 high-copies foothold (reach the winner / R1 climbing start)
        out += _c3
    # ── buckets 0/1/2: spread the remaining slots by roofline quota (flatten/safe balanced, low bucket first) ──
    rem = n_slots - len(out)
    W = _r0_quota(kernel); sw = sum(W.values())               # roofline quota: compute aggressive{3,3,4} / memory conservative{5,3,2}
    quota = {b: int(rem * W[b] / sw) for b in W}              #   (hardness modulation removed, 2026-06-20)
    leftover = {}
    for b in sorted(buckets):                  # pass1: each bucket takes its quota, low bucket first
        k = min(quota.get(b, 0), len(buckets[b]))
        chosen, rest = _take(buckets[b], k)
        out += chosen; leftover[b] = rest
    for b in sorted(buckets):                  # pass2: if short, top up from leftovers, low bucket first (fill n_slots)
        if len(out) >= n_slots:
            break
        out += leftover.get(b, [])[:n_slots - len(out)]
    return out[:n_slots]


# ── two-phase R0 (probe → adapt) selection (2026-06-14; hardness axis changed to effective parallelism 2026-06-15) ──────
# Motivation: measured copies does not predict timeout (17-128 and >1024 both ~55-60%); timeout is mainly kernel-determined
# (jacobi-1d 10% vs syr2k 90%) and cannot be predicted before synthesis (neither static structure nor the GNN — the GNN
# predicts only perf+util, not scheduling timeout). So "probe": lay a gradient along the **effective parallelism** axis
# (_eff_parallel, incl. pipeline auto full-unroll), synthesise, see at which parallelism tier each kernel starts timing out
# → "adapt" the second batch accordingly. Uses only FORGE's own probe synthesis results, zero-leakage.
# Tiers by measured eff_parallel→timeout: ≤16=11% / 17-256=35% / 257-4096=34% / >4096=86% (must be capped).
_PROBE_TIERS = [(2, 16), (17, 256), (257, 4096)]   # 3 ramp rungs (effective-parallelism axis); baseline(=1) added by the caller = 4 probes total


def _probe_ramp(kernel: str, valid, skip_ck=None):
    """Phase-1 probes: along the **effective parallelism** axis, take the GNN-best (min perf) design per tier (baseline added by the caller).
    valid=[(config,pred)] sorted by perf ascending. Returns [(pt,perf)] (≤3). Purpose: locate each kernel's timeout ceiling after synthesis.
    Zero-leakage: structure only (effective parallelism = PARA + pipeline auto-unroll) + GNN predictions."""
    out, seen = [], set()
    if skip_ck:
        seen.add(skip_ck)
    for lo, hi in _PROBE_TIERS:
        for c, p in valid:                          # valid is perf-ascending → first hit is the tier's GNN-best
            pt = _norm_point(c.to_point())
            ck = canonical_key_from_point(pt)
            if ck in seen:
                continue
            if lo <= _eff_parallel(kernel, pt) <= hi:
                out.append((pt, float(p.perf)))
                seen.add(ck)
                break
    return out


def _adapt_cap(ceiling_u: int):
    """Adapt-phase **effective parallelism** cap (None = no cap). **Single source of truth** — shared by _adapt_select
    seed selection + adapt_r0 logging, so the two formulas can't diverge (the old ×4 was a log that went stale).
    Top probe tier also passed (ceiling ≥ top-tier lower bound=257) → None (uncapped, take GNN-best high-parallel winners);
    otherwise → upper bound of the first probe tier above the ceiling (= nearest boundary where probes saw failure; the harder, the tighter, monotone).
    Under the new tiers [(2,16),(17,256),(257,4096)]: ceiling ≤15→cap16, 16-255→cap256, 256→cap4096, ≥257→uncapped."""
    _top_lo, _top_hi = _PROBE_TIERS[-1]
    if ceiling_u >= _top_lo:
        return None
    return next((hi for lo, hi in _PROBE_TIERS if ceiling_u < hi), _top_hi)


def _adapt_select(kernel: str, pool, ceiling_u: int, n: int, skip_cks=None):
    """Phase-2 adapt: use each kernel's probe-measured ceiling ceiling_u (= max **effective parallelism** among synthesisable
    probe designs) as an **asymmetric** exploration budget (replaces the old ceiling×4 hard cap, which was non-monotone and
    cut high-QoR winners above the ceiling that could pass).

    Bounds are anchored on probe structure and set only where there is timeout evidence:
      - **top probe tier also passed** (ceiling_u ≥ top-tier lower bound 257): the kernel proved it can take aggression, probes saw
        no failure → **no cap**, take GNN-best directly (all high-parallel winners included); timeouts = R1 signal.
      - **top tier failed** (low ceiling_u) → cap = upper bound of the first probe tier above the ceiling (= nearest boundary where
        probes saw failure); **the harder, the tighter** (ceiling ≤15→16, 16-255→256, 256→4096): slots concentrate on the small
        designs most likely to synthesise — more anchors + less waste, without re-confirming higher parallelism already proven to
        time out. Within the cap: flatten-balanced + GNN-best.
    The cap is monotone in ceiling and all bounds come from _PROBE_TIERS (not ad-hoc constants). pool=[(pt,perf)] (the tiered pool
    cached by the probe build, bucket order; re-sorted by perf inside). skip_cks=probes already synthesised, dedup. Zero-leakage:
    ceiling comes from FORGE's own probe synthesis results."""
    skip = set(skip_cks or [])
    avail = [(pt, perf) for pt, perf in pool if canonical_key_from_point(pt) not in skip]
    avail.sort(key=lambda x: x[1])                  # cache is copies-bucket order, not perf order → must sort by perf before _balanced_take
    cap_u = _adapt_cap(ceiling_u)                   # None=no cap (top tier passed); else=nearest boundary where probes failed (harder→tighter, monotone)
    if cap_u is None:
        elig, over = avail, []                      # robust kernel: all GNN-best high-parallel winners included
    else:
        elig = [x for x in avail if _eff_parallel(kernel, x[0]) <= cap_u]   # hard kernel: slots concentrate on small designs (more anchors + less waste)
        over = [x for x in avail if _eff_parallel(kernel, x[0]) >  cap_u]
    chosen, _ = _balanced_take(elig, n)
    if len(chosen) < n:                             # hard kernel short within cap (pool sparse at that tier): top up from above the cap with **smallest eff**
        over.sort(key=lambda x: _eff_parallel(kernel, x[0]))   # close to proven-safe → probes the boundary + most likely to synthesise (no high-parallel waste)
        chosen += over[:n - len(chosen)]
    return chosen[:n]


def pool_cache_features(kernel: str, valid, per_bucket: int = 20):
    """Take a tiered diverse subset of the GNN-ranked feasible pool (top per_bucket by perf per copies bucket) as the adapt-phase pool.
    Returns [{canonical_key, pragma_dict, eff_parallel, n_flat, copies, pg_pred_perf}]; spans the full parallelism spectrum →
    low parallelism available for hard kernels, high for easy ones. Small but complete, so adapt needs no regeneration (saves a second GPU pass).
    (Bucketing still uses copies=PARA product purely for tiered diversity; adapt's hardness judgement uses eff_parallel.)"""
    from egraph_pragma_merlin.feasibility import max_nest_copies
    by_bucket: Dict[int, list] = {}
    for c, p in valid:                              # valid is perf-ascending → each bucket is naturally perf-ascending
        pt = _norm_point(c.to_point())
        cop = max_nest_copies(kernel, c.to_point())
        by_bucket.setdefault(_copies_bucket(cop), []).append((pt, float(p.perf), cop))
    out, seen = [], set()
    for b in sorted(by_bucket):
        for pt, perf, cop in by_bucket[b][:per_bucket]:
            ck = canonical_key_from_point(pt)
            if ck in seen:
                continue
            seen.add(ck)
            out.append({"canonical_key": ck, "pragma_dict": pt, "eff_parallel": _eff_parallel(kernel, pt),
                        "n_flat": _nflat(pt), "copies": int(cop), "pg_pred_perf": perf})
    return out


# ── R0 single-lever probes (2026-08-22) ────────────────────────────────────────────
# Mechanism ported from the three-way comparison diagnostics (zero-leakage: only the "probe one slot at a time"
# mechanism is ported; probe contents are physically constructed from this kernel's ds_config):
#   each probe = baseline with a single slot maxed (PARA → largest legal factor / outermost PIPE → flatten).
#   Role ①: map each lever's value in one round (ladder-type kernels' winners are often 1-2 positive levers stacked);
#   Role ②: doubles as a kernel-type classifier — R1 reads the probe synthesis results: one probe alone improves a lot
#   → ladder-type → enable lever-stacking seeds; all mediocre/timeout → valley-type → R1-R4 run the unmodified baseline round pipeline
#   (see loop/build_round.py).
#   Budget rebalancing evidence (winner provenance audit of an earlier development iteration): none of the 6 valley kernels' winners came from R0's GNN
#   filler tail → probes only replace that tail (diversity slots n-1-len(probes)); family/bucket quota core untouched.
N_PROBE = int(os.environ.get("FORGE_N_PROBE", "4"))    # ≤3 PARA-max probes + ≤1 PIPE-flatten probe


def _lever_probes(ds, base_pt: Dict, k_max: int = N_PROBE):
    """Construct single-lever probe points. Returns [(tag, point)], point in raw form (same style as base_pt)."""
    from egraph_pragma_merlin.ds_config_loader import eval_options
    para, pipe = [], []
    for name, spec in ds.slots.items():
        ctx = {s: v for s, v in base_pt.items() if s != name}
        try:
            opts = eval_options(spec.options_expr, ctx, ds.slots.keys())
        except Exception:
            continue
        if name.startswith("__PARA__"):
            mx = max((o for o in opts if isinstance(o, int)), default=1)
            if mx > 1:
                para.append((mx, name))
        elif name.startswith("__PIPE__") and "flatten" in opts:
            pipe.append(name)
    para.sort(key=lambda x: (-x[0], x[1]))          # largest factor first = physical order of parallel potential
    probes = []
    for mx, name in para[:max(0, k_max - 1)]:
        p = dict(base_pt); p[name] = mx
        probes.append((f"probe:{name}-{mx}", p))
    if pipe and len(probes) < k_max:
        name = sorted(pipe)[0]                       # outermost PIPE (L0 sorts first lexicographically)
        p = dict(base_pt); p[name] = "flatten"
        probes.append((f"probe:{name}-flatten", p))
    return probes


def pg_top10(kernel: str, n: int = TOP_N) -> Tuple[List[Tuple[int, Dict, float]], str, int]:
    """FORGE: adaptive generation → HARP-GNN ranking → copies diversity (n-1, high bucket limited) + structural baseline. Returns (top, mode, #candidates)."""
    sat = MerlinSaturationConfig(max_egraph_nodes=SAT_NODES,
                                 max_variants_per_rule=20000,
                                 time_budget_sec=SAT_TIME)
    print(f"        generating candidates (adaptive, ≤{SAT_NODES} nodes, ≤{SAT_TIME:.0f}s)...")
    ds, configs, mode, _ = adaptive_merlin_dse(
        kernel, enumerate_threshold=ENUM_THRESHOLD, sat_cfg=sat)
    # R0 board-capacity feasibility forbid (xcu200 DSP=6840, zero-leakage, measured 0/92 false kills):
    # before GNN ranking, prune high-replication monsters that structurally can't fit / must time out (copies>6840).
    from egraph_pragma_merlin.feasibility import filter_feasible
    n_raw = len(configs)
    configs, n_pruned = filter_feasible(kernel, configs)
    if n_pruned:
        print(f"        feasibility forbid pruned {n_pruned}/{n_raw} (copies>6840), {len(configs)} left")
    print(f"        {len(configs)} candidates (mode={mode}), GNN ranking "
          f"(device={DEVICE}, ~{len(configs)*5//1000+1}s)...")
    # GPU-memory robustness: large kernels (adi/fdtd/correlation etc.) have big single graphs; too large a batch →
    # 12GB GPU OOM hard crash (CUDA fatal not caught by try/except → no traceback). Lower batch + clear cache on OOM
    # + CPU fallback. batch affects only throughput/memory, not predicted values (eval has no batch dependence)
    # → consistent with already-completed kernels.
    def _predict(dev, bs):
        return HARPGNNOracle(kernel_name=kernel, device=dev,
                             batch_size=bs).predict_batch(configs)

    def _empty_cache():
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass

    try:
        preds = _predict(DEVICE, 64)
    except RuntimeError as e:
        print(f"        GPU prediction failed ({type(e).__name__}: {str(e)[:70]}), clearing cache and retrying batch=16...")
        _empty_cache()
        try:
            preds = _predict(DEVICE, 16)
        except RuntimeError:
            print(f"        still failing, falling back to CPU prediction (slow but no OOM)...")
            _empty_cache()
            preds = _predict("cpu", 64)
    _empty_cache()   # release this kernel's peak GPU memory, prevent cross-kernel fragmentation build-up
    pairs = [(c, p) for c, p in zip(configs, preds) if p.is_known]
    valid = [(c, p) for c, p in pairs if p.valid] or pairs   # prefer within-util, else all
    valid.sort(key=lambda x: x[1].perf)
    # Selection: copies diversity (n-1, high bucket limited) + 1 structural baseline floor.
    #   - diversity: synthesis covers the small/medium/large spectrum → R0 data is informative (R1 can learn structure), rescues GNN-underrated moderate designs;
    #   - bucket 3 (>1024): compute kernels get 1 slot (high-copies winners reachable, gated by IR_MAX; memory untouched) — see _diverse_select;
    #   - baseline: always synthesisable (no flatten hang) → every kernel has ≥1 valid (fixes adi 0 valid at the root);
    #   - grounding: copies (structure) + GNN prediction + baseline (first principles), zero-leakage.
    base_pt = _baseline_point(configs)
    base_ck = canonical_key_from_point(_norm_point(base_pt)) if base_pt is not None else None
    # probe seeds: bypass GNN ranking and reserve slots directly (legality guaranteed by ds_config options in the baseline context)
    perf_by_ck = {canonical_key_from_point(_norm_point(c.to_point())): float(p.perf)
                  for c, p in pairs}
    probes = []                                   # [(tag, norm_pt, ck, perf)]
    if base_pt is not None:
        for tag, p in _lever_probes(ds, base_pt):
            npt = _norm_point(p); ck = canonical_key_from_point(npt)
            if ck == base_ck or any(ck == c for _, _, c, _ in probes):
                continue
            probes.append((tag, npt, ck, perf_by_ck.get(ck, float("inf"))))
        if probes:
            print(f"        {len(probes)} probes: " +
                  ", ".join(t.split(':', 1)[1] for t, _, _, _ in probes))
    skip = {base_ck} | {ck for _, _, ck, _ in probes}
    n_div = n - 1 - len(probes)                   # diversity slots = total - baseline - probes
    out = _diverse_select(kernel, valid, n_div, skip_ck=skip, explore=True)
    tags = ["diverse"] * len(out)
    for tag, npt, ck, perf in probes:             # probes inserted after diversity, before baseline
        out.append((npt, perf)); tags.append(tag)
    if base_pt is not None:                       # last slot: structural baseline floor
        out.append((_norm_point(base_pt), perf_by_ck.get(base_ck, float("inf"))))
        tags.append("baseline")
    result = [(i + 1, pt, perf, tags[i]) for i, (pt, perf) in enumerate(out)]
    return result, mode, len(configs)


def build_kernel(kernel: str, n: int = TOP_N) -> List[Dict]:
    """Assemble one kernel's catalog records (FORGE-only: only FORGE's DSE top-n)."""
    pg, mode, ncand = pg_top10(kernel, n)
    recs: List[Dict] = []
    seen = set()
    for rank, point, perf, tag in pg:
        ck = canonical_key_from_point(point)
        if ck in seen:
            continue
        seen.add(ck)
        recs.append({"kernel": kernel, "canonical_key": ck, "pragma_dict": point,
                     "source": "forge_top10", "pg_rank": rank, "pg_pred_perf": perf,
                     "origin_tag": tag})   # probe:*/baseline/diverse — the R1 classifier reads this field
    print(f"  {kernel:16} mode={mode:9} cands={ncand:>7}  FORGE top-{len(recs)}")
    return recs


def main() -> int:
    global ENUM_THRESHOLD, SAT_NODES, DEVICE
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernels", default=None, help="comma-separated; default all 20")
    ap.add_argument("--top-n", type=int, default=TOP_N)
    ap.add_argument("--enum-threshold", type=int, default=ENUM_THRESHOLD,
                    help=f"≤ this → full enumeration, else FORGE saturation (default {ENUM_THRESHOLD})")
    ap.add_argument("--sat-nodes", type=int, default=SAT_NODES,
                    help=f"saturation node cap (default {SAT_NODES}; larger = better coverage but slower ranking)")
    ap.add_argument("--device", default=DEVICE, help=f"GNN device cuda/cpu (default {DEVICE})")
    ap.add_argument("--out", type=Path, default=OUT_FILE)
    args = ap.parse_args()

    ENUM_THRESHOLD = args.enum_threshold
    SAT_NODES = args.sat_nodes
    DEVICE = args.device

    if args.kernels:
        kernels = [k.strip() for k in args.kernels.split(",")]
    else:
        # small → medium → large: fast ones finish first (first completion visible within tens of seconds, confirms progress), slow ones (3mm etc.) last
        kernels = list(KERNELS_SMALL) + list(KERNELS_MEDIUM) + list(KERNELS_LARGE)
    PARTIAL_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Assembling FORGE R0 to-synthesise catalog (FORGE-only): {len(kernels)} kernels, top-{args.top_n}")
    print(f"(resumable: completed kernels are skipped; results stored in {PARTIAL_DIR.name}/)\n")

    N = len(kernels)
    for i, kernel in enumerate(kernels, 1):
        pf = PARTIAL_DIR / f"{kernel}.json"
        if pf.is_file():
            print(f"  [{i}/{N}] {kernel:16} [done, skipped]")
            continue
        print(f"  [{i}/{N}] processing {kernel} ...")
        t = time.time()
        try:
            recs = build_kernel(kernel, args.top_n)
        except Exception as e:
            print(f"  [{i}/{N}] {kernel:16} [ERROR] {type(e).__name__}: {e}")
            continue
        pf.write_text(json.dumps(recs, indent=2, ensure_ascii=False))
        print(f"  [{i}/{N}] {kernel} done in {time.time()-t:.0f}s → {pf.name}")

    # Aggregate all built partials → final catalog (not limited to this run's --kernels; always full aggregation)
    catalog: List[Dict] = []
    for kernel in KERNELS_ALL:
        pf = PARTIAL_DIR / f"{kernel}.json"
        if pf.is_file():
            catalog.extend(json.loads(pf.read_text()))
    args.out.write_text(json.dumps(catalog, indent=2, ensure_ascii=False))
    print(f"\nwrote {len(catalog)} FORGE designs → {args.out}")
    print(f"  next: run FORGE's synth_runner.py on this catalog for the FORGE real-synthesis part")
    return 0


if __name__ == "__main__":
    sys.exit(main())
