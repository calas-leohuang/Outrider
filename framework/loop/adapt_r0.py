#!/usr/bin/env python3
"""loop/adapt_r0.py — phase 2 (adapt) of the two-phase R0; pure selection, no GNN / no regeneration (no GPU).

Reads probe synthesis results (forge.sqlite) → per-kernel ceiling (= max max-unroll among synthesisable probe
designs) → from the tiered pool cached by the probe build (_pool_cache_r0/<kernel>.json) select (TOP_N - n_probe)
designs with aggressiveness capped by the ceiling → write the adapt catalog (designs_round0_adapt_forge.json), and
merge probe+adapt → designs_round0_forge.json (final TOP_N=10 per kernel).

Zero-leakage: ceilings come entirely from FORGE's own probe-phase real synthesis; nothing from HARP is touched.

Usage (called automatically by run_r0.sh phase 2; can also run standalone, no GPU needed):
    python synthesis_loop/loop/adapt_r0.py
"""
from __future__ import annotations
import functools
import json
import sqlite3
import sys
from pathlib import Path

print = functools.partial(print, flush=True)
_HERE = Path(__file__).resolve().parent                  # .../synthesis_loop/loop
_SL  = _HERE.parent                                      # .../synthesis_loop
_PROJ = _SL.parent                                       # .../FORGE
for _p in (_HERE, _SL, _PROJ):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from build_designs_round0 import _adapt_select, _adapt_cap, _eff_parallel, TOP_N  # noqa: E402
from egraph_pragma_merlin.ground_truth_db import canonical_key_from_point  # noqa: E402
from egraph_pragma_merlin.kernels import KERNELS_ALL                       # noqa: E402

FORGE         = _SL / "forge"
DB         = FORGE / "forge.sqlite"
CACHE_DIR  = FORGE / "_pool_cache_r0"
PROBE_CAT  = FORGE / "designs_round0_probe_forge.json"
ADAPT_PART = FORGE / "_partial_round0_adapt_forge"
FINAL_CAT  = FORGE / "designs_round0_forge.json"


def _ck_to_point(ck: str) -> dict:
    """canonical_key '__PARA__L0-4.__PIPE__L1-flatten...' → point dict. PARA/TILE→int, PIPE→str.
    (PIPE values off/flatten/NA contain no '-', so rpartition is safe)."""
    pt: dict = {}
    for tok in ck.split('.'):
        kk, _, vv = tok.rpartition('-')
        pt[kk] = int(vv) if (kk.startswith('__PARA__') or kk.startswith('__TILE__')) else vv
    return pt


def ceilings_from_db() -> dict:
    """Per-kernel ceiling = max **effective parallelism** (_eff_parallel, incl. pipeline auto full-unroll) among synthesisable
    (valid=1 and cycles>0) designs. Missing / all failed → 1 (the caller uses this to flag hard kernels). During the adapt phase
    the DB holds only probe results, so this is exactly the probe ceiling."""
    ceil: dict = {}
    if not DB.is_file():
        return ceil
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        for k, ck, cyc, valid in conn.execute(
                "select kernel,canonical_key,perf_cycles,valid from synth_results"):
            if valid == 1 and cyc and cyc > 0:
                ceil[k] = max(ceil.get(k, 1), _eff_parallel(k, _ck_to_point(ck)))
    finally:
        conn.close()
    return ceil


def main() -> int:
    if not PROBE_CAT.is_file():
        sys.exit(f"probe catalog not found {PROBE_CAT}\n"
                 f"  run first: build_round.py --round R0 --phase probe  → synth probe  then run this step.")
    ceil = ceilings_from_db()
    probe = json.loads(PROBE_CAT.read_text())
    probe_by_k: dict = {}
    for r in probe:
        probe_by_k.setdefault(r["kernel"], []).append(r)
    ADAPT_PART.mkdir(parents=True, exist_ok=True)

    print(f"R0 adapt phase: probe {len(probe)} designs / {len(probe_by_k)} kernels; kernels with a ceiling in DB {len(ceil)}")
    n_adapt_total = 0
    for k in KERNELS_ALL:
        probe_cks = set(r["canonical_key"] for r in probe_by_k.get(k, []))
        n_adapt = TOP_N - len(probe_cks)
        cache_f = CACHE_DIR / f"{k}.json"
        if n_adapt <= 0 or not cache_f.is_file():
            (ADAPT_PART / f"{k}.json").write_text("[]")
            why = "probes already fill TOP_N" if n_adapt <= 0 else "no pool cache"
            print(f"  {k:16} probe={len(probe_cks)} adapt=0  ({why})")
            continue
        pool = [(d["pragma_dict"], float(d["pg_pred_perf"]))
                for d in json.loads(cache_f.read_text())]
        cu = ceil.get(k, 1)
        picked = _adapt_select(k, pool, cu, n_adapt, skip_cks=probe_cks)
        recs = [{"kernel": k, "canonical_key": canonical_key_from_point(pt), "pragma_dict": pt,
                 "source": "forge_r0_adapt", "pg_rank": len(probe_cks) + i + 1, "pg_pred_perf": perf}
                for i, (pt, perf) in enumerate(picked)]
        (ADAPT_PART / f"{k}.json").write_text(json.dumps(recs, indent=2, ensure_ascii=False))
        n_adapt_total += len(recs)
        capv = _adapt_cap(cu)                       # single source of truth (same formula as _adapt_select seed selection)
        captag = "none" if capv is None else f"≤{capv}"
        tag = "robust" if capv is None else "hard"
        print(f"  {k:16} ceiling={cu:>3}({tag}) cap{captag:>5} probe={len(probe_cks)} adapt={len(recs)}")

    final = list(probe)
    for k in KERNELS_ALL:
        af = ADAPT_PART / f"{k}.json"
        if af.is_file():
            final.extend(json.loads(af.read_text()))
    FINAL_CAT.write_text(json.dumps(final, indent=2, ensure_ascii=False))
    ks = sorted(set(r["kernel"] for r in final))
    print(f"\nmerged probe({len(probe)}) + adapt({n_adapt_total}) → {len(final)} designs / {len(ks)} kernels "
          f"→ {FINAL_CAT.name}")
    print(f"  next: synth_runner.py real synthesis on {FINAL_CAT.name} (DB dedup auto-skips already-synthesised probes, only new adapt designs run)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
