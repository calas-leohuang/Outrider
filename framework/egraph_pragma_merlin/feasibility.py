"""feasibility.py — R0 board-capacity feasibility forbid (hooked into candidate generation, pure Python, no torch).

Core idea: a loop with PARALLEL=F replicates its body F times; nested unrolls multiply,
sibling nests take the max (HLS can share resources between sequential loops -> max rather
than sum, so this is a resource **lower bound**).
Criterion: max-nest-copies > DSP_CAP(6840) -> structurally cannot fit / guaranteed timeout -> forbid.

Grounding: only the xcu200 physical DSP count (=6840, from datasheet/csynth) + the kernel .c
           source loop nesting. NO HARP GT / NO answers from any other run.
Empirical (262 real-synthesis runs from an earlier development iteration): 0 false kills among 92 truly feasible designs; all
                       monsters (copies 8k-10M) pruned. Largest feasible = jacobi-1d 4720 < 6840.
"""
from __future__ import annotations
from functools import lru_cache

from .feasibility_probe import find_src, parse_nests, DSP_CAP, LUT_CAP
from .roofline import ops_per_iter   # synthesis IR complexity (tractability axis; complements the DSP resource axis)


@lru_cache(maxsize=None)
def nest_paths(kernel: str):
    """Return all root->leaf nest paths of the kernel (tuple of tuples, elements are 'Lk')."""
    src = find_src(kernel)
    if not src:
        return ()
    return tuple(tuple(lf["path"]) for lf in parse_nests(src))


def max_nest_copies(kernel: str, point: dict) -> int:
    """Maximum unroll product over the design's nest paths (= max number of parallel datapath copies)."""
    best = 0
    for path in nest_paths(kernel):
        prod = 1
        for L in path:
            v = point.get("__PARA__" + L, point.get(L, 1))
            try:
                prod *= int(v)
            except (TypeError, ValueError):
                pass
        best = max(best, prod)
    return best


@lru_cache(maxsize=None)
def nest_paths_trips(kernel: str):
    """List of (path_tuple, trips_tuple) -- includes per-level trip counts, so eff_parallel can
    account for automatic unrolling under pipeline. include_unlabeled=True: include unlabeled
    intermediate loops (triangular / variable-bound / window), otherwise eff_parallel misses a whole
    dimension (covariance/correlation triangular j, stencil 3x3). Unlabeled loops get a sentinel
    label -> PARA defaults to 1, never collides with real labels."""
    src = find_src(kernel)
    if not src:
        return ()
    return tuple((tuple(lf["path"]), tuple(lf["trips"]))
                 for lf in parse_nests(src, include_unlabeled=True))


def eff_parallel(kernel: str, point: dict) -> int:
    """**Effective parallelism** = the number of copies the design actually unrolls/parallelizes,
    including the automatic full unroll of inner loops under PIPELINE (HLS: once a loop is
    pipelined [PIPE != 'off'], all its child loops are fully unrolled by trip count). Along each
    nest path: once an ancestor is pipelined -> descendants multiply by trip, otherwise by
    __PARA__; take the max product over paths.

    Division of labor with max_nest_copies (empirical): **eff_parallel predicts timeout
    (scheduling blow-up)**, max_nest_copies (pure PARA product) predicts **DSP resources**
    (loops under pipeline are time-multiplexed and do not consume equivalent DSPs). The R0
    difficulty ceiling and the R1 combo_cliff timeout fence use eff_parallel; the feasibility/DSP
    forbid uses max_nest_copies."""
    best = 1
    for path, trips in nest_paths_trips(kernel):
        under_pipe = False
        prod = 1
        for L, trip in zip(path, trips):
            if under_pipe:                                  # fully unrolled by a pipelined ancestor
                if trip:                                    # known trip -> unroll by trip; None (variable bound) -> unknown, conservatively x1
                    prod *= trip
            else:
                try:
                    prod *= int(point.get("__PARA__" + L, 1))
                except (TypeError, ValueError):
                    pass
            if point.get("__PIPE__" + L, "off") != "off":   # flatten/''/NA are all active pipeline -> descendants fully unrolled
                under_pipe = True
        best = max(best, prod)
    return best


# ===========================================================================
# Second hard-prune axis: **synthesis tractability** -- complements the DSP resource axis
# ---------------------------------------------------------------------------
# IR complexity = eff_parallel x ops_per_iter = node count of the unrolled schedule graph, i.e.
#   roughly what blows up Vitis synthesis memory/time. PIPELINE monsters with high eff but low
#   copies (inner loops auto-unrolled) pass the DSP axis but blow up on this one
#   (measured: a single design with IR=1.27M -> ~50GB -> OOM killed the desktop).
#
# Division of labor between the two axes:
#   copies > DSP_CAP   -> physically does not fit (FPGA resources, from xcu200 datasheet, a priori)
#   IR    > IR_MAX     -> synthesis tool/machine cannot build it (tractability budget, calibrated on the synthesis host)
#
# IR_MAX calibration method (the value varies with machine/Vitis version/benchmark; the method does not)
#   1. Run one broad-exploration round (e.g. R0) and take the real synthesis results;
#   2. For each design compute IR = eff_parallel x ops_per_iter, bucket by IR, compute the **success rate**;
#   3. Find the boundary where the success rate drops to ~0% (measured here: IR>40,000 -> 0% success, all 18 designs failed);
#   4. IR_MAX = slightly above the "largest IR that ever synthesized successfully" (here 38,400, fdtd-2d-large) + small margin;
#   5. Cross-check against host memory: IR_MAX x (~40KB per node) << host RAM (50,000 x 40KB ~= 2GB << 62GB, OK);
#   6. Different machine / Vitis version / benchmark -> **re-calibrate** (op mix / IR structure / RAM change).
#   Calibrated once (R0 = calibration round, FORGE's own data -> no leakage), then fixed for all
#   later rounds; a constant like DSP_CAP.
#
# Calibration (Vitis 2022.1, xcu200, 62GB, jobs=5): with the current static parser (labels/count_flops/trip),
# calibrated on R0 real results of an earlier development iteration -> max-OK IR=32,000, >32k success rate 0% (all 9 designs failed).
# IR_MAX=40,000 leaves margin. Re-confirm with FORGE's own data once R0 completes.
IR_MAX = 40_000
# ===========================================================================


def ir_complexity(kernel: str, point: dict) -> int:
    """Proxy for synthesis IR node count = eff_parallel x ops_per_iter (tractability axis)."""
    return eff_parallel(kernel, point) * ops_per_iter(kernel)


def is_synth_tractable(kernel: str, point: dict, ir_max: int = IR_MAX) -> bool:
    """IR <= IR_MAX -> the synthesis tool/machine can build it -> tractable (baseline eff=1 always passes)."""
    return ir_complexity(kernel, point) <= ir_max


def is_feasible(kernel: str, point: dict, cap: int = DSP_CAP) -> bool:
    """Two-axis feasibility: copies <= DSP_CAP (FPGA resources) **and** IR <= IR_MAX (synthesis tractability)."""
    if not nest_paths(kernel):     # nests could not be parsed -> do not prune (conservative)
        return True
    return max_nest_copies(kernel, point) <= cap and is_synth_tractable(kernel, point)


def filter_feasible(kernel: str, configs, cap: int = DSP_CAP):
    """Filter candidates (MerlinDesignConfig, must have .to_point()). **Two-axis hard prune**:
    copies<=DSP_CAP and IR<=IR_MAX. Returns (kept, pruned_count). Fallback: if everything is
    pruned (should not happen, the baseline always passes) -> return the original set.
    """
    if not nest_paths(kernel):
        return configs, 0
    kept = [c for c in configs
            if max_nest_copies(kernel, c.to_point()) <= cap
            and is_synth_tractable(kernel, c.to_point())]
    pruned = len(configs) - len(kept)
    if not kept:
        return configs, 0
    return kept, pruned
