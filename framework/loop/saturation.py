#!/usr/bin/env python3
"""loop/saturation.py — saturation freeze (PROTOCOL §3.4) + round-health guard (§4).

Pure-stdlib, reads only FORGE's own catalogs + DB (zero-leakage). Two public functions:
  - frozen_kernels(round_tag)  → kernels to SKIP this round (no improvement for k rounds);
  - round_health(round_tag)    → score a just-synthesised round; flags an unhealthy (collapse) round.

Both are dormant early: frozen_kernels needs ≥ k+1 synthesised rounds of history (k=3 → first
freezes at R4); round_health works from R1 on. Engaging automatically as the loop progresses.
"""
from __future__ import annotations
import json, sqlite3, sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SL  = _HERE.parent
FORGE_DIR = _SL / "forge"
DB    = FORGE_DIR / "forge.sqlite"
_UTILS = ("util_DSP", "util_LUT", "util_BRAM", "util_FF")


def _rnum(rt: str) -> int:
    return int(rt.lstrip("Rr"))

def _eq1(row) -> bool:
    return (row["ret_code"] == "OK" and row["perf_cycles"] is not None
            and all((row[f] or 0) <= 1.0 for f in _UTILS))

def _all_kernels(con) -> list:
    return [r[0] for r in con.execute("SELECT DISTINCT kernel FROM synth_results ORDER BY kernel")]

def _round_keys(round_num: int) -> dict:
    """{kernel: [canonical_key,...]} for one round's catalog (empty if catalog missing)."""
    p = FORGE_DIR / f"designs_round{round_num}_forge.json"
    out = defaultdict(list)
    if p.is_file():
        for rec in json.loads(p.read_text()):
            out[rec["kernel"]].append(rec["canonical_key"])
    return out


def cumulative_best_history(kernel: str, upto_round: int, con) -> list:
    """[best_after_R0, best_after_R1, ...] — cumulative min USABLE cycles for one kernel."""
    hist, best, cum = [], None, set()
    for r in range(upto_round + 1):
        cum.update(_round_keys(r).get(kernel, []))
        cur = best
        for ck in cum:
            row = con.execute("SELECT * FROM synth_results WHERE kernel=? AND canonical_key=?",
                              (kernel, ck)).fetchone()
            if row and _eq1(row):
                c = row["perf_cycles"]
                if cur is None or c < cur:
                    cur = c
        best = cur
        hist.append(best)
    return hist


def frozen_kernels(round_tag: str, k_no_improve: int = 3) -> set:
    """Kernels to SKIP when selecting round_tag (cumulative best flat for the last k rounds).

    Needs ≥ k+1 synthesised rounds (R0..R(r-1)) of history → returns {} for early rounds.

    k raised from 2 to 3 (2026-07-30, based on FORGE's own history, zero-leakage): mining the R0→R1→R2
      cumulative-best trajectories showed **2/20 kernels still jumped after "2 flat rounds"** — gemm-p-large
      R0=R1=5,372,801 flat for 2 rounds → R2=368,401 (**14.6×**), jacobi-2d R0=R1=15,681 → R2=10,365 (1.5×).
      With k=2, R3 would have frozen 6 kernels at once, while history proves "2 flat rounds" is not saturation
      — it would have killed FORGE's largest single-kernel win to date.
      Freezing is an [irreversible] budget removal (the kernel is never synthesised again), whereas one more explore
      round only wastes budget with the monotone floor intact; the costs are highly asymmetric → the threshold
      must be conservative. Stronger evidence (3 consecutive flat rounds) is required to freeze.
    """
    r = _rnum(round_tag)
    if r < k_no_improve + 1:
        return set()
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    frozen = set()
    for kernel in _all_kernels(con):
        hist = cumulative_best_history(kernel, r - 1, con)     # history over R0..R(r-1)
        tail = hist[-(k_no_improve + 1):]
        if (len(tail) == k_no_improve + 1 and tail[0] is not None
                and all(x == tail[0] for x in tail)):
            frozen.add(kernel)
    con.close()
    return frozen


def round_health(round_tag: str) -> dict | None:
    """Score a just-synthesised round (§4). Returns None if that round isn't synthesised yet."""
    r = _rnum(round_tag)
    keys = _round_keys(r)
    if not keys:
        return None
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    by_k = defaultdict(list); n = n_to = 0
    for kernel, cks in keys.items():
        for ck in cks:
            row = con.execute("SELECT * FROM synth_results WHERE kernel=? AND canonical_key=?",
                              (kernel, ck)).fetchone()
            if row is None:
                continue
            n += 1
            if row["ret_code"] == "TIMEOUT":
                n_to += 1
            by_k[kernel].append(row)
    n_improved, zero_usable = 0, []
    for kernel, rws in by_k.items():
        us = [row["perf_cycles"] for row in rws if _eq1(row)]
        if not us:
            zero_usable.append(kernel)
        prior = cumulative_best_history(kernel, r - 1, con)[-1] if r >= 1 else None
        if us and (prior is None or min(us) < prior):
            n_improved += 1
    con.close()
    to_rate = round(n_to / n, 3) if n else 0.0
    unhealthy = (to_rate > 0.45) or bool(zero_usable)   # R0 (diversity)=0.38, collapsed R1=0.54 → 0.45 boundary
    return {"round": round_tag, "n_synth": n, "timeout_rate": to_rate,
            "n_kernels_improved": n_improved, "zero_usable_kernels": sorted(zero_usable),
            "unhealthy": unhealthy,
            "reason": (["timeout_rate>0.45"] if to_rate > 0.45 else [])
                      + (["kernel(s) with 0 USABLE this round"] if zero_usable else [])}


if __name__ == "__main__":
    rt = sys.argv[1] if len(sys.argv) > 1 else "R0"
    print(f"frozen_kernels({rt}) =", sorted(frozen_kernels(rt)) or "{} (dormant — insufficient history)")
    h = round_health(rt)
    if h:
        flag = "UNHEALTHY" if h["unhealthy"] else "healthy"
        print(f"round_health({rt}): {flag}  timeout_rate={h['timeout_rate']} "
              f"improved={h['n_kernels_improved']} kernels  zero_usable={h['zero_usable_kernels']}")
    else:
        print(f"round_health({rt}): round not synthesised yet")
