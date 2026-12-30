#!/usr/bin/env python3
"""loop/state.py — per-kernel STATE for meta-level operator assignment (LOOP_PROTOCOL §3 step4, §5.2).

Light, system-python testable. Reads ONLY FORGE's own DB + round catalogs (zero-leakage I1). For each
kernel it computes, from real synthesis:
  - best-USABLE (cycles + replication copies + point + which round found it);
  - boundary-vs-interior  (is the best the most-aggressive USABLE, or is a more-parallel USABLE slower?
    — the non-monotone-sweet-spot distinction, LOOP_PROTOCOL §1);
  - improved_last_round  (did the cumulative best strictly drop in the last synthesised round?);
  - USABLE coverage (#usable, copies span);
  - a SUGGESTED operator.

The LLM reads this each round (via `round.py prep`) and writes the final per-kernel assignment to
`rules/R{n}/operators.json` — it MAY override the suggestion. Assignment is bounded to the menu, so a
wrong call only wastes part of a round (LOOP_PROTOCOL §5.3, S5).
"""
from __future__ import annotations
import json, sqlite3, sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent                  # .../synthesis_loop/loop
_SL  = _HERE.parent                                      # .../synthesis_loop
_PROJ = _SL.parent                                       # .../FORGE (egraph lives here)
for _p in (_HERE, _SL, _PROJ):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from egraph_pragma_merlin.feasibility import max_nest_copies, nest_paths           # noqa: E402
from egraph_pragma_merlin.roofline import floor_info                              # noqa: E402  (zero-leakage headroom)
from saturation import (_eq1, _round_keys, cumulative_best_history,               # noqa: E402
                        frozen_kernels, _all_kernels, _rnum, DB, FORGE_DIR)

# headroom = best_USABLE_cyc / roofline_compute_floor. Above this = still far from the compute physical floor →
# the structure may be wrong overall (local optimum) → worth a re-explore (structural axis). Consistent with
# prompt.py's headroom tiers (10×–50× = moderate, >50× = barely explored): 20× is the "high headroom" gate —
# a converged kernel still >20× the compute floor defaults to re-explore rather than OP-B fine-tuning.
# Meaningful only for compute-bound kernels (memory-bound floor is loose/distorted → not used as a trigger;
# left to the LLM's OP-T bottleneck guidance). This is the AUTO default: the LLM may override to OP-T if diag
# shows a single-point bottleneck. Tunable — calibrate on data after the first R2. Fully zero-leakage (own synthesis + datasheet).
HEADROOM_HI = 20.0
# Distinguish "structural breakthrough" from "local fine-tuning": last round's cumulative best must drop to at least
# 1/STRUCT_IMPROVE of the previous to count as a real breakthrough (right structure found); otherwise it is only
# fine-tuning on the wrong structure (3mm: 219650→210343=1.04×, still 190× from floor = stuck) → treated as "no
# breakthrough" → re-explore. Real breakthroughs: 2mm 70385→7578=9.3×, jacobi-2d 114241→57921=2.0×. 1.5× separates them cleanly.
STRUCT_IMPROVE = 1.5
DRY_SETTLE = 2          # consecutive dry rounds ≥ this → empirical-saturation fallback: settle into refinement (signal 3; prevents endless exploring on high-headroom + fixable-bottleneck kernels)
DRY_FREEZE = 4          # consecutive dry ≥ this → both explore and refine saturated → OP-D freeze (stop synthesis entirely, terminal; monotone keeps best, reversible)


def _catalog_points(r: int) -> dict:
    """{(kernel, canonical_key): pragma_dict} for one round's catalog (empty if missing)."""
    p = FORGE_DIR / f"designs_round{r}_forge.json"
    out = {}
    if p.is_file():
        for rec in json.loads(p.read_text()):
            out[(rec["kernel"], rec["canonical_key"])] = rec["pragma_dict"]
    return out


def suggest_operator(st: dict) -> str:
    """R3+ operator = three-signal [certified explore-vs-settle] (rewritten 2026-06-29). R2 does not go through
    here — round.py gives every kernel OP-EXPLORE at R2 (each kernel explores at least once to confirm its sweet
    region, hard-kernel gate against waste); suggest_operator only decides "time to stop?" at R3+.

    Principle (loop-until-dry, answering "low headroom → refine = premature lock-in to a local optimum"): a kernel
    [keeps exploring] until we are confident it is near the sweet region, only then settles into refinement — never
    stops just because headroom is low. Three signals certify "near sweet region" (zero-leakage, all from FORGE's own state):
      signal 1 roofline: compute-bound and headroom<HI → near the physical lower bound floor = provably near-optimal;
      signal 2 diag/II reason: bottleneck=carried_dependence → the dependency chain is the true lower bound (compute
            floor is loose, high headroom is an illusion) → the current structure is dependency-bound = near-optimal
            (this is the real use of the II-reason axis: certify whether high headroom is real room or a loose floor);
      signal 3 saturation fallback: dry_streak≥DRY_SETTLE → several rounds found nothing better = empirical saturation
            (prevents the "high headroom + fixable bottleneck" kernel from exploring forever).

    Decision: COLLAPSE / still improving last round (not dry) / dry but still has room (uncertified) → OP-EXPLORE, keep exploring;
          dry and [≥2 signals certify near sweet region at once] → OP-C (boundary) / OP-B (interior) settle into refinement.
          (Tightened 2026-07-30 from "any signal" to "≥2 signals": signal 2 fires on 80% of kernels, no discrimination, see comment below.)
    Freeze: only frozen_kernels (cumulative best flat for k=3 consecutive rounds) and not high-headroom-compute → OP-D.
          (Why k went from 2 to 3: see saturation.frozen_kernels — in our own history 2/20 kernels jumped 14.6×/1.5× after 2 flat rounds.)"""
    hr = st.get("headroom")
    if st.get("frozen") and not (hr and hr > HEADROOM_HI and st.get("bound") == "compute"):
        return "OP-D"                       # freeze only on log-confirmed saturation (and not high-headroom-compute)
    if st.get("n_usable", 0) <= 1:
        return "OP-EXPLORE"                 # COLLAPSE: never found anything good → broad explore
    if st.get("improved_last_round"):
        return "OP-EXPLORE"                 # still improving (not dry) → don't stop early on a moving target, keep exploring
    # OP-D auto-escalation (2026-06-29): explore + refine both dry for DRY_FREEZE consecutive rounds = fully saturated
    # (broad explore finds no new structure, OP-B refinement finds nothing better) → freeze, stop synthesising it entirely
    # (saves budget, converged terminal state). One step beyond settle-refine: settle still synthesises under OP-B, freeze
    # does not. Monotone keeps the best, reversible (a later round may unfreeze and re-explore) → low risk. Takes priority
    # over near-sweet-region certification (freeze first).
    dry = st.get("dry_streak", 0)
    if dry >= DRY_FREEZE:
        return "OP-D"                       # explore + refine both saturated → freeze
    # Otherwise dry (no improvement last round) → three-signal certification of near-sweet-region → settle into refinement:
    # Certification changed from OR to [≥2 signals agree] (2026-07-30, based on own statistics, zero-leakage): settling on any
    #   single signal was too loose — signal 2 (carried_dependence) fires on **16 of 20 kernels = 80%**, almost always true → alone
    #   it has no discrimination, i.e. "most kernels lock into refinement the moment they go dry". Settle, like freeze, removes
    #   the kernel from broad exploration (asymmetric cost: a wrong certification stays at a local optimum forever, while one
    #   extra explore round only wastes budget + monotone floor), hence [at least two independent signals must hold together].
    _sig = ((st.get("bound") == "compute" and hr is not None and hr < HEADROOM_HI)  # signal 1: near the compute floor
            + (st.get("ii_reason") == "carried_dependence")                          # signal 2: dependency is the true lower bound
            + (dry >= DRY_SETTLE))                                                   # signal 3: multi-round saturation fallback
    near = _sig >= 2
    if near:
        return "OP-C" if st.get("is_boundary") else "OP-B"   # certified near sweet region → settle into refinement
    return "OP-EXPLORE"                     # dry but high headroom + fixable bottleneck (memory_port / low DSP) = real room → keep exploring


def pipe_helps(kernel: str, con=None):
    """OP-T real-vs-false lever check (zero-leakage, P1 fix). Among this kernel's [already synthesised] designs: is the
    feasible best of "more pipelining (>=2 PIPE-on)" faster than that of "less pipelining (<2)"?
      True  = real lever (pipe is faster) → assigning OP-T is worthwhile;
      False = false lever (pipe useless/slower, e.g. covariance 84844 vs pipe-on 86800) → [do NOT assign OP-T];
      None  = pipe-more never tried → unknown (insufficient support for OP-T; prefer OP-EXPLORE structural re-sweep).
    Must be checked before authorising: prevents the LLM from blindly assigning OP-T after seeing "bottleneck not pipelined"
    in diag (diag is a direction, not a guarantee). Reads only our own DB."""
    import re
    own = con is None
    if own:
        con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    def _f(r): return r["ret_code"] == "OK" and r["perf_cycles"] and all((r[f"util_{u}"] or 0) <= 1.0 for u in ["BRAM", "DSP", "LUT", "FF"])
    def _np(ck): return len([m for m in re.finditer(r"__PIPE__L\w+-(\w+)", ck) if m.group(1) != "off"])
    fk = [r for r in con.execute("SELECT * FROM synth_results WHERE kernel=?", (kernel,)).fetchall() if _f(r)]
    if own:
        con.close()
    hi = [r["perf_cycles"] for r in fk if _np(r["canonical_key"]) >= 2]
    lo = [r["perf_cycles"] for r in fk if _np(r["canonical_key"]) < 2]
    if not hi:
        return None                          # pipe-more never tried → unknown
    if not lo:
        return True
    return min(hi) < min(lo) * 0.97          # pipe-more faster = real lever


def bottleneck_ii_reason(kernel: str, max_dirs: int = 8):
    """The [dominant cause] of II-stall bottlenecks (carried_dependence / memory_port / None) among this kernel's synthesised
    designs (existing runs from R2/R1/R0) — the II-reason axis hook-up.
    Use = analysis / priority signal (not an "operator switch"):
      carried_dependence = inherent data dependence → exploring PARA/TILE configs can't reach II=1, but more parallelism can
                           still lower [total] latency (gemm-p-large is carried_dep yet explored into the good {4,220} structure)
                           → truly hard, low expectation;
      memory_port        = under-partitioned → more PARA/TILE triggers more Merlin partitioning → exploring configs is more likely to fix it.
    Key (why a signal, not an operator): FORGE only tunes PARA/PIPE/TILE (Merlin inserts array_partition automatically, no explicit
      array_partition pragma to target) → both causes are addressed by "exploring configs", no distinct action → ii_reason affects
      expectation/priority, not a separate operator. Zero-leakage: reads only FORGE's own per-round (R2/R1/R0) vitis logs."""
    from pathlib import Path
    import glob
    try:
        import diagnostic_fingerprint as _dfp
    except Exception:
        return None
    from collections import Counter
    cnt: Counter = Counter()
    # [FORGE-CoGNN] The original line hard-coded R2/R1/R0 here — an emergency workaround after its R0/R1 runs were
    # accidentally deleted (R3/R4 runs could never be read). This line's data is complete from R0, so the original
    # intent is restored: read all rounds, newest first (when max_dirs truncates, the latest round's diagnostics are kept).
    import re as _re
    def _rnum(p):
        m = _re.search(r"/R(\d+)/", p)
        return int(m.group(1)) if m else -1
    dirs = sorted(glob.glob(f"{FORGE_DIR}/../runs/{kernel}/R*/*"),
                  key=_rnum, reverse=True)
    for d in dirs[:max_dirs]:
        try:
            fp = _dfp.build_fingerprint(Path(d), ret_code="OK")
            for L in (fp.get("per_loop") or []):
                if (L.get("achieved_II") or 1) > 1 and L.get("ii_reason"):
                    cnt[L["ii_reason"]] += 1
        except Exception:
            pass
    if not cnt:
        return None
    return cnt.most_common(1)[0][0]


def _label_source_lines(kernel: str) -> dict:
    """{L-label: for-loop source line number} — scans the source: the first `for` after a `__PARA__L<n>` pragma line.
    Used to map vitis_loop source_line back to the pragma label (bottleneck loop → which L to attack)."""
    import re
    try:
        from egraph_pragma_merlin.feasibility_probe import find_src
        src = find_src(kernel)
        lines = open(src).read().splitlines()
    except Exception:
        return {}
    out = {}
    for i, ln in enumerate(lines):
        m = re.search(r"__PARA__(L\d+)", ln)
        if m:
            for j in range(i, min(i + 4, len(lines))):
                if re.search(r"\bfor\b", lines[j]):
                    out[m.group(1)] = j + 1               # 1-indexed
                    break
    return out


def bottleneck_loop_label(kernel: str, con=None, tol: int = 2):
    """Block C (2026-06-30, AutoDSE-style bottleneck guidance, zero-leakage = own R0/R1 vitis report): in the csynth report of
    this kernel's [best R0/R1 design], the [loop with the largest latency] (= bottleneck), mapped back to the source L label →
    the loop R2 should [attack] (add parallelism there).
    Returns (label, latency_share) or None. COLLAPSE kernels: best=baseline, fully serial → the bottleneck is the top level, not a
    specific loop → no mapping → None (rely on single-loop seeds). Non-COLLAPSE kernels → bottleneck maps to a concrete L
    (verified covariance→L0 / 3mm→L1 / mvt→L3 / corr→L1).
    Use: generate asymmetric directed seeds "best + raise the bottleneck loop's factor" (rather than blind exploration), giving
    direction to high-headroom kernels + independent per-loop factors."""
    from pathlib import Path
    try:
        import report_parser as _rp
        import diagnostic_fingerprint as _dfp
    except Exception:
        return None
    own = con is None
    if own:
        con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    def _f(r): return r["ret_code"] == "OK" and r["perf_cycles"] and all((r[f"util_{u}"] or 0) <= 1.0 for u in ["BRAM", "DSP", "LUT", "FF"])
    rows = [r for r in con.execute("SELECT * FROM synth_results WHERE kernel=?", (kernel,)).fetchall() if _f(r)]
    if own:
        con.close()
    if not rows:
        return None
    best = min(rows, key=lambda r: r["perf_cycles"])
    runs = FORGE_DIR.parent / "runs"
    try:
        d = _dfp._canonical_key_to_dir(runs, kernel, best["canonical_key"])
        if not d:
            return None
        xml = list(Path(d).glob("project/solution1/syn/report/csynth.xml"))
        if not xml:
            return None
        pl = [L for L in (_rp.parse_csynth_xml(str(xml[0])).get("per_loop") or [])
              if L.get("latency") and L.get("source_line")]
        if not pl:
            return None
        bott = max(pl, key=lambda L: L["latency"])
        ll = _label_source_lines(kernel)
        cand = sorted((abs(bott["source_line"] - ln), lab) for lab, ln in ll.items())
        if not cand or cand[0][0] > tol:
            return None                                   # cannot map to a concrete L (e.g. COLLAPSE baseline top level)
        share = bott["latency"] / best["perf_cycles"] if best["perf_cycles"] else 0.0
        return (cand[0][1], round(share, 3))
    except Exception:
        return None


def point_para_loops(kernel: str, pt: dict) -> frozenset:
    """[Which loops this design parallelises] (set of loops with PARA factor>1) = structural-family signature. Used for
    targeted diversity: compare a candidate's structural similarity to R0/R1 feasible-fast designs. Lookup matches
    max_nest_copies (accepts both '__PARA__L' and 'L' key forms)."""
    out = set()
    for path in nest_paths(kernel):
        for L in path:
            v = pt.get("__PARA__" + L, pt.get(L, 1))
            try:
                if int(v) > 1:
                    out.add(L)
            except (TypeError, ValueError):
                pass
    return frozenset(out)


def feasible_fast_points(kernel: str, con=None, k_factor: float = 1.5, cap: int = 10):
    """R0/R1 designs that are [feasible and near-best] (cycles ≤ best×k_factor, best ≤cap of them) → their
    (parallel-loop set, copies). = the "good structure region" learned from [real synthesis results] (zero-leakage). Used for
    [targeted diversity sampling]: bias R2 exploration toward candidates whose "structure + parallelism resemble R0/R1 fast
    designs", instead of blind farthest-first sampling (which systematically misses good structures on high-headroom kernels
    such as covariance). Callers should [skip this function] for COLLAPSE kernels (best is bad too) and use blind + hard gate
    (otherwise the "good region" = bad region). k_factor=1.5 (tight: only truly near-best structures, keeps weak designs out).
    zero-leakage: reads only FORGE's own R0/R1."""
    own = con is None
    if own:
        con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    def _f(r): return r["ret_code"] == "OK" and r["perf_cycles"] and all((r[f"util_{u}"] or 0) <= 1.0 for u in ["BRAM", "DSP", "LUT", "FF"])
    rows = [r for r in con.execute("SELECT * FROM synth_results WHERE kernel=?", (kernel,)).fetchall() if _f(r)]
    if own:
        con.close()
    if not rows:
        return []
    rows.sort(key=lambda r: r["perf_cycles"])
    best = rows[0]["perf_cycles"]
    good = [r for r in rows if r["perf_cycles"] <= best * k_factor][:cap]    # near-best good structures, at most cap
    out = []
    for r in good:
        pt = _parse_ck(r["canonical_key"])
        out.append((point_para_loops(kernel, pt), max_nest_copies(kernel, pt)))
    return out


def best_feasible_cyc(kernel: str, con=None):
    """This kernel's R0/R1 best feasible cycles — reference for the GNN-slow-cut (drop designs the GNN predicts >> best).
    zero-leakage: reads only FORGE's own R0/R1 real synthesis."""
    own = con is None
    if own:
        con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    def _f(r): return r["ret_code"] == "OK" and r["perf_cycles"] and all((r[f"util_{u}"] or 0) <= 1.0 for u in ["BRAM", "DSP", "LUT", "FF"])
    rows = [r["perf_cycles"] for r in con.execute("SELECT * FROM synth_results WHERE kernel=?", (kernel,)).fetchall() if _f(r)]
    if own:
        con.close()
    return min(rows) if rows else None


def blind_heavy(kernel: str, con=None) -> bool:
    """Should this kernel's R2 targeted sampling [give more to blind] (lower FRAC_NEAR)? High-headroom compute kernel or
    memory kernel → True.
    Rationale (answering "high-headroom kernels' best-found may be sub-optimal"): high headroom = best-found is far from floor
    = it may not be a good structure → biasing toward it (refine) may be the wrong direction, a better structure may lie
    elsewhere → hedge with more blind broad exploration. Memory kernels' floor is distorted/untrustworthy → also more blind.
    Low-headroom compute kernel (near-optimal) → False → refine the good region more (best-found is right). Zero-leakage (roofline + own R0/R1)."""
    own = con is None
    if own:
        con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    def _f(r): return r["ret_code"] == "OK" and r["perf_cycles"] and all((r[f"util_{u}"] or 0) <= 1.0 for u in ["BRAM", "DSP", "LUT", "FF"])
    rows = [r for r in con.execute("SELECT * FROM synth_results WHERE kernel=?", (kernel,)).fetchall() if _f(r)]
    if own:
        con.close()
    if not rows:
        return True                                        # no good design → more blind to find structure
    best = min(r["perf_cycles"] for r in rows)
    try:
        fi = floor_info(kernel) or {}
    except Exception:
        fi = {}
    if fi.get("bound") == "memory":
        return True                                        # memory floor distorted → more blind
    hr = (best / fi["floor"]) if fi.get("floor") else None
    return not (hr is not None and hr < HEADROOM_HI)       # high headroom → more blind; low headroom → more refine


def _config_factors(pt: dict, kernel: str) -> dict:
    """Per-loop [resource aggressiveness] vector {("PARA",L):factor} ∪ {("PIPE",L):level} (off/NA=0 not counted, on=1, flatten=2).
    For element-wise dominance comparison — must include PIPE: DSP overflow is often caused by PIPE_flatten (flatten unrolls
    more → more DSP), not only PARA (otherwise the winner {L6:60,L7:80,L8:50}+PIPE_off would be misjudged by the same-PARA+flatten
    overflow). Only aggressive entries (>0) are collected."""
    out = {}
    for path in nest_paths(kernel):
        for L in path:
            v = pt.get("__PARA__" + L, pt.get(L, 1))
            try:
                iv = int(v)
                if iv > 1:
                    out[("PARA", L)] = iv
            except (TypeError, ValueError):
                pass
    for k, v in pt.items():
        if k.startswith("__PIPE__"):
            lvl = {"flatten": 2, "on": 1, "": 1}.get(str(v).lower(), 0)
            if lvl > 0:
                out[("PIPE", k[len("__PIPE__"):])] = lvl
    return out


def bad_structures(kernel: str, con=None, cap: int = 40):
    """Per-loop parallel factors {loop:factor} of R0/R1 designs that [actually went bad]: ① DSP/resource overflow (ret_code=OK but
    util>1.0 = doesn't fit); ② TIMEOUT. Used by [smarter-blind] to filter candidates whose "per-loop factors are element-wise ≥
    some bad design" (= at least as parallel on every loop → at least as bad) → the blind half also avoids known junk.
    element-wise (not max-copies) → no false kills of winners (winners have smaller factors, never ≥ the overflow ones).
    Takes the cap least-parallel bad designs (they cover more in the dominance check). Zero-leakage: FORGE's own R0/R1 measured bad results."""
    own = con is None
    if own:
        con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM synth_results WHERE kernel=?", (kernel,)).fetchall()
    if own:
        con.close()
    # Exclude bad designs whose "PARA signature appears in any feasible design": if the same PARA has a feasible version (e.g.
    #   winner {L6:60,L7:80,L8:50} PIPE_off=6705 feasible, but same PARA + PIPE_flatten overflows/times out) → the culprit is
    #   PIPE/TILE not PARA → filtering by PARA would kill the winner → excluded. Keep only [PARA itself is bad] (no feasible version
    #   of that PARA signature, e.g. overflow {L4:5,L6:60,L7:80,L8:50}).
    #   Also handles timeout non-determinism (the winner's same-PARA timeout rows are excluded).
    feasible_sigs = {tuple(sorted(_config_factors(_parse_ck(r["canonical_key"]), kernel).items()))
                     for r in rows
                     if r["ret_code"] == "OK" and all((r[f"util_{u}"] or 0) <= 1.0 for u in ["BRAM", "DSP", "LUT", "FF"])}
    # Keep only [DSP overflow util_DSP>1.0]: only DSP is [monotone] in PARA (DSP = number of parallel compute units; more parallel →
    #   more DSP → more overflow) → element-wise dominance is SOUND. BRAM/LUT/FF overflow is [non-monotone] (depends on memory
    #   layout/control, e.g. {L6:60,L8:50} exceeds BRAM but adding L7 does not) → filtering by PARA would kill winners. TIMEOUT is
    #   non-deterministic → not used either (left to the copies-ceiling to cut extreme high copies).
    seen, out = set(), []
    for r in rows:
        over = r["ret_code"] == "OK" and (r["util_DSP"] or 0) > 1.0
        if over:
            f = _config_factors(_parse_ck(r["canonical_key"]), kernel)
            key = tuple(sorted(f.items()))
            if f and key not in seen and key not in feasible_sigs:   # PARA itself overflows (no feasible version)
                seen.add(key); out.append(f)
    out.sort(key=lambda f: sum(f.values()))                # least parallel first (wider dominance-check coverage)
    return out[:cap]


def dominated_by_bad(kernel: str, pt: dict, bad_factors) -> bool:
    """Candidate is [element-wise dominated by some known bad design] = on [every loop] the bad design parallelises, the candidate's
    factor ≥ the bad design's (candidate at least as parallel everywhere → at least as much DSP → at least as bad = overflow/timeout)
    → smarter-blind filter.
    SOUND (no false kills): a winner with a smaller factor on any loop than the bad design → not dominated → kept (e.g. 3mm winner {L6:60} < overflow {L6:80})."""
    cf = _config_factors(pt, kernel)
    for bf in bad_factors:
        # candidate ≥ bad design on every (PARA/PIPE,loop) where the bad design is aggressive (PARA default 1=not parallel, PIPE default 0=off)
        if all(cf.get(key, 1 if key[0] == "PARA" else 0) >= v for key, v in bf.items()):
            return True
    return False


def near_good(kernel: str, pt: dict, good_pts, jac_min: float = 0.5) -> bool:
    """Is this candidate (point) [close to some R0/R1 feasible-fast design]: parallel-loop-set Jaccard ≥ jac_min (similar structure)
    and copies within [0.5×, 2×] of the good design's copies (similar parallelism tier). Both must hold to count as near-good."""
    cl = point_para_loops(kernel, pt)
    cc = max_nest_copies(kernel, pt)
    for gl, gc in good_pts:
        if cl or gl:
            inter, union = len(cl & gl), len(cl | gl)
            jac = inter / union if union else 1.0
        else:
            jac = 1.0                                      # neither has parallelism (baseline-like) → treated as a match
        if jac >= jac_min and (not gc or 0.5 * gc <= cc <= 2.0 * gc):
            return True
    return False


def _parse_ck(ck: str) -> dict:
    """canonical_key '__PARA__L0-1.__PIPE__L0-off...' → point dict {pragma: value}."""
    pt = {}
    for part in ck.split("."):
        if "-" in part:
            k, v = part.rsplit("-", 1)
            pt[k] = v
    return pt


# hard-compute OP-EXPLORE copies gate constants (host-calibrated, zero-leakage; see explore_copies_gate)
HARD_COPIES_FLOOR  = 16          # = bucket-0 upper bound: cuts low-parallelism junk (roofline prior: compute-bound must parallelise)
HARD_COPIES_MARGIN = 1.5         # ceiling = max(feasible copies) × this (cuts timeout monsters beyond measured feasible)
# Hardness thresholds share their source with build_designs_round0._HARD_OPS/_HARD_REUSE (inlined here to keep state.py light, no torch);
# if those change, update here too.
_HARD_OPS, _HARD_REUSE = 5_000_000, 65


def _is_hard_compute_local(kernel: str) -> bool:
    """Hard compute kernel (size>5M or reduction reuse>65), inline version (no build_designs_round0/torch import)."""
    try:
        fi = floor_info(kernel) or {}
    except Exception:
        return False
    if fi.get("bound") != "compute":
        return False
    total_ops = (fi.get("total_mult", 0) or 0) + (fi.get("total_add", 0) or 0)
    return total_ops > _HARD_OPS or (fi.get("reuse", 0) or 0) > _HARD_REUSE


def explore_copies_gate(kernel: str, con=None):
    """The copies window OP-EXPLORE/OP-C candidates (both near and blind) should stay in, cutting the [known bad region] — applied to
    the whole pool [before] the near/blind split, so the blind half avoids it too (answering "blind must not run wild either;
    filter what is known junk"):
      · CEIL = max(R0/R1 feasible copies) × HARD_COPIES_MARGIN (1.5): cuts DSP overflow + timeout monsters. Overflow designs have
        copies > the feasible ceiling (they exceed 100% util, infeasible) → cut them; copies far beyond feasible almost surely time
        out. [Applies to all kernels] (not only hard) → cures 3mm's {L4,L6,L7,L8} 547% overflow (copies 400 > 80×1.5=120 cut) and
        the blind half's monsters.
      · FLOOR = HARD_COPIES_FLOOR (16) only for hard-compute (large kernel at low parallelism = astronomical-latency junk; all good
        ones have copies>16); other kernels FLOOR=1 (only cut the copies=1 pure-serial baseline, not low copies — protects
        low-copies good structures such as covariance@16).
    Returns (floor, ceil), or None with zero feasible references. Zero-leakage: roofline + FORGE's own R0/R1 feasible copies.
    ⚠️ Limits: ① reuse kernels (syrk/syr2k) time out from reduction depth, not copies → this gate is basically a no-op for them (left for R3);
       ② copies↔DSP gap: a few deep combos with "moderate nominal copies but real overflow" (high per-copy DSP) may have copies < ceil →
       missed (this gate mainly cuts high-copies overflow; those are corner cases)."""
    own = con is None
    if own:
        con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    def _f(r): return r["ret_code"] == "OK" and r["perf_cycles"] and all((r[f"util_{u}"] or 0) <= 1.0 for u in ["BRAM", "DSP", "LUT", "FF"])
    rows = [r for r in con.execute("SELECT * FROM synth_results WHERE kernel=?", (kernel,)).fetchall() if _f(r)]
    if own:
        con.close()
    cps = [c for c in (max_nest_copies(kernel, _parse_ck(r["canonical_key"])) for r in rows) if c]
    if not cps:
        return None                          # no feasible reference → no ceiling can be set → no gate
    floor = HARD_COPIES_FLOOR if _is_hard_compute_local(kernel) else 1   # hard kernels cut low parallelism; others only the baseline
    return (floor, max(cps) * HARD_COPIES_MARGIN)


def kernel_state(kernel: str, upto_round: int, con) -> dict:
    """State for one kernel over cumulative R0..R{upto_round} real synthesis."""
    usable = []                              # (cyc, copies, point, round)
    for r in range(upto_round + 1):
        cat = _catalog_points(r)
        for ck in _round_keys(r).get(kernel, []):
            row = con.execute("SELECT * FROM synth_results WHERE kernel=? AND canonical_key=?",
                              (kernel, ck)).fetchone()
            if row and _eq1(row):
                pt = cat.get((kernel, ck))
                cp = max_nest_copies(kernel, pt) if pt else None
                usable.append((row["perf_cycles"], cp, pt, r))

    if not usable:
        return {"kernel": kernel, "n_usable": 0, "best_cyc": None, "best_copies": None,
                "best_round": None, "is_boundary": None, "usable_copies": [],
                "improved_last_round": False, "frozen": False, "headroom": None,
                "bound": None, "suggested_op": "OP-EXPLORE"}     # 0 usable = COLLAPSE → structural-diversity broad sweep

    best_cyc, best_cp, best_pt, best_r = min(usable, key=lambda x: x[0])
    usable_cps = sorted(c for _, c, _, _ in usable if c is not None)
    is_boundary = (best_cp == max(usable_cps)) if (usable_cps and best_cp is not None) else None

    hist = cumulative_best_history(kernel, upto_round, con)
    improved = (len(hist) >= 2 and hist[-1] is not None
                and (hist[-2] is None or hist[-1] < hist[-2]))
    # improve_ratio = by how much the cumulative best dropped last round (breakthrough vs fine-tuning, see STRUCT_IMPROVE).
    # First USABLE found only last round (hist[-2]=None) = real progress → inf (no re-explore); no history / no drop → 1.0.
    if len(hist) >= 2 and hist[-1]:
        improve_ratio = float("inf") if hist[-2] is None else (hist[-2] / hist[-1])
    else:
        improve_ratio = 1.0
    # dry_streak = trailing consecutive rounds [without cumulative-best improvement] (loop-until-dry convergence counter, signal 3).
    # dry_streak≥DRY_SETTLE = several rounds of exploration found nothing better → empirical saturation → settle even without
    # roofline/dependency certification (prevents the "high headroom + fixable bottleneck" kernel from looping forever).
    dry_streak = 0
    for i in range(len(hist) - 1, 0, -1):
        improved_i = hist[i] is not None and (hist[i - 1] is None or hist[i] < hist[i - 1])
        if improved_i:
            break
        dry_streak += 1
    frozen = kernel in frozen_kernels(f"R{upto_round + 1}")

    # headroom = best / roofline compute-floor (zero-leakage: source÷DSP + datasheet). floor is loose →
    # only used to trigger re-explore when compute-bound; memory-bound is left to OP-T bottleneck guidance (suggest_operator).
    try:
        fi = floor_info(kernel) or {}
    except Exception:
        fi = {}
    floor, bound = fi.get("floor"), fi.get("bound")
    headroom = (best_cyc / floor) if (floor and best_cyc) else None

    st = {"kernel": kernel, "n_usable": len(usable), "best_cyc": best_cyc,
          "best_copies": best_cp, "best_point": best_pt, "best_round": best_r,
          "is_boundary": is_boundary, "usable_copies": usable_cps,
          "improved_last_round": improved, "improve_ratio": improve_ratio, "frozen": frozen,
          "dry_streak": dry_streak, "ii_reason": bottleneck_ii_reason(kernel),  # signal 3 + signal 2 (for certification)
          "headroom": round(headroom, 1) if headroom else None, "bound": bound}
    st["suggested_op"] = suggest_operator(st)
    return st


def all_states(upto_round: int) -> dict:
    """{kernel: state} for every kernel with synthesis history."""
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    out = {k: kernel_state(k, upto_round, con) for k in _all_kernels(con)}
    con.close()
    return out


def collapse_kernels(upto_round: int) -> set:
    """COLLAPSE kernels = over cumulative R0..R{upto_round}, the **best USABLE design is still the baseline** (best_copies==1) →
    no parallel design has beaten the baseline = severely under-sampled → R1+ should open explore (structural-diversity
    re-sampling) for them instead of pure exploitation.
    Criteria come entirely from FORGE's own DB (zero-leakage): best_copies / n_usable, never any external version / HARP.
    Used by build_round's explore gate (R1: explore = is_r0 or kernel in collapse)."""
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    out = set()
    for k in _all_kernels(con):
        st = kernel_state(k, upto_round, con)
        if st.get("best_copies") in (None, 1) or st.get("n_usable", 0) <= 1:
            out.add(k)
    con.close()
    return out


# weak-anchor thresholds (zero-leakage: only roofline headroom + own DB timeout rate):
HEADROOM_HI_WEAK = 50.0   # >50× from the compute floor = best is nowhere near the physical floor = a "false summit"
WEAK_TO_RATE = 0.6        # >60% of synthesised designs time out = the kernel's aggressive structures don't hold, the remaining feasible-best is weak


def _kernel_timeout_rate(kernel: str, upto_round: int, con) -> float:
    """Fraction of this kernel's R0..R{upto} synthesised designs that timed out (perf_cycles IS NULL). zero-leakage: own DB."""
    rows = []
    for r in range(upto_round + 1):
        for ck in _round_keys(r).get(kernel, []):
            row = con.execute("SELECT perf_cycles FROM synth_results WHERE kernel=? AND canonical_key=?",
                              (kernel, ck)).fetchone()
            if row:
                rows.append(row)
    if not rows:
        return 0.0
    return sum(1 for x in rows if x["perf_cycles"] is None) / len(rows)


def weak_anchor_kernels(upto_round: int) -> set:
    """Weak-anchor kernels = best_usable has parallelism (copies>1, not COLLAPSE) but is still a "false summit": compute-bound
    with far headroom (>HEADROOM_HI_WEAK) and high timeout rate (>WEAK_TO_RATE) → the kernel's good (aggressive) structures all
    timed out, the remaining feasible-best is weak. For such kernels, promoting best_usable steers toward the weak/timeout
    region (counter-productive); switch to explore instead (structural re-sweep to find moderate feasible structures that may
    exist in the pool). zero-leakage: roofline + own DB.
    (COLLAPSE kernels with best_copies==1 are handled separately by collapse_kernels; skipped here to avoid duplication.)"""
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    out = set()
    for k in _all_kernels(con):
        st = kernel_state(k, upto_round, con)
        if st.get("best_copies") in (None, 1):     # COLLAPSE → handled by collapse_kernels
            continue
        if st.get("bound") != "compute":           # memory floor is loose → headroom distorted, don't judge on it
            continue
        hr = st.get("headroom")
        if hr and hr > HEADROOM_HI_WEAK and _kernel_timeout_rate(k, upto_round, con) > WEAK_TO_RATE:
            out.add(k)
    con.close()
    return out


def _latest_synth_round() -> int:
    """Highest R{n} whose catalog has any synthesised row (so state reflects real data)."""
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    r = 0
    while True:
        keys = _round_keys(r + 1)
        if not keys:
            break
        any_done = any(con.execute("SELECT 1 FROM synth_results WHERE kernel=? AND canonical_key=?",
                                   (k, ck)).fetchone() for k, cks in keys.items() for ck in cks)
        if not any_done:
            break
        r += 1
    con.close()
    return r


if __name__ == "__main__":
    upto = int(sys.argv[1].lstrip("Rr")) if len(sys.argv) > 1 else _latest_synth_round()
    st = all_states(upto)
    print(f"=== per-kernel STATE over R0..R{upto} (for operator assignment) ===")
    print(f"{'kernel':16}{'#usable':>8}{'best_cyc':>11}{'best_cp':>9}{'headroom':>9}"
          f"{'position':>8}{'impr?':>6}  suggested op")
    from collections import Counter
    opc = Counter()
    for k in sorted(st):
        s = st[k]
        loc = "—" if s["is_boundary"] is None else ("boundary" if s["is_boundary"] else "interior")
        hr = f"{s['headroom']}x" if s.get("headroom") else "—"
        opc[s["suggested_op"]] += 1
        print(f"{k:16}{s['n_usable']:>8}{s['best_cyc'] and int(s['best_cyc']) or '—'!s:>11}"
              f"{s['best_copies']!s:>9}{hr:>9}{loc:>8}{'✓' if s['improved_last_round'] else '·':>6}"
              f"  {s['suggested_op']}")
    print(f"\noperator distribution: {dict(opc)}  (OP-EXPLORE=COLLAPSE / converged-high-headroom structural-diversity re-sweep / "
          f"OP-B=interior sweet-spot bracket / OP-C=boundary breadth / OP-D=freeze only on log-confirmed saturation; OP-T assigned by the LLM from diag)")
