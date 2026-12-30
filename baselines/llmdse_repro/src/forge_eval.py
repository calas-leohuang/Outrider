#!/usr/bin/env python3
"""forge_eval.py — evaluation bridge for the LLM-DSE reproduction ([FORGE-repro] new file).

## What it replaces

Upstream LLM-DSE `util.eval_design` goes through Merlin (`make mcc_estimate` → merlin.rpt).
Merlin is not available here; the three-way controlled comparison requires the **evaluation environment to be
identical to the other two arms**:
HARP template → auto{} injection → ACCEL→HLS translation → Vitis HLS 2022.1 / xcu200 / 30 min cap.
This module wraps forge_backend.synth_runner.synth_one_design behind an eval_design-compatible interface.
**Not a single line of the search agents (Router/Optimizer/Arbitrator/Critic) is changed** — that is what "controlled" means.

## Accounting notes

* The result dict is returned in upstream's format: cycles / 5 utilization entries ("N (P%)") / compilation time;
  timeout or no report → {} (upstream `is_timeout` semantics). warnings = WARNING lines of the vitis stdout
  (playing the role of upstream's parse_merlin_log).
* Budget: **50 evaluations per kernel** (same budget as CoGNNs_FORGE / CoGNNs_LLMMH). The counter is persisted in
  work/<kernel>/synth_count.
* LLM-DSE carries no learned component across kernels; other arms' designs are never fed to the agents.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
from pathlib import Path
from typing import Dict, List, Tuple

_SRC = Path(__file__).resolve().parent            # llmdse/src
_ROOT = _SRC.parent                               # llmdse/
_BK = _ROOT / "forge_backend"
for _p in (str(_BK), str(_SRC)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from synth_runner import (                         # noqa: E402  (forge_backend copy)
    synth_one_design, db_connect, upsert_result, DB_PATH)

MAX_REAL_SYNTH = int(os.environ.get("LLMDSE_SYNTH_BUDGET", "50"))
_LOCK = threading.Lock()


def canonical_key_from_point(point: Dict) -> str:
    """Canonical key fully isomorphic to the two LoopTailor arms (sorted slots, ''→NA)."""
    items = []
    for k in sorted(point.keys()):
        v = point[k]
        if isinstance(v, str) and v.strip() in ("", "NA"):
            v_str = "NA"
        else:
            try:
                v_str = str(int(str(v)))          # "4"/4 → "4"
            except (TypeError, ValueError):
                v_str = str(v)
            items.append(f"{k}-{v_str}")
            continue
        items.append(f"{k}-{v_str}")
    return ".".join(items)


def _design_to_point(design: Dict[str, str]) -> Dict:
    """Upstream design (all string values) → our point (int factors / string modes; ''→NA handled by the injection layer)."""
    pt = {}
    for k, v in design.items():
        s = str(v).strip()
        try:
            pt[k] = int(s)
        except ValueError:
            pt[k] = "NA" if s == "" else s
    return pt


# ---------------------------------------------------------------------------
# Budget counter (persisted; not reset across crashes/resumes)
# ---------------------------------------------------------------------------
def _count_file(kernel: str) -> Path:
    d = _ROOT / "work" / kernel
    d.mkdir(parents=True, exist_ok=True)
    return d / "synth_count"


def get_budget_used(kernel: str) -> int:
    f = _count_file(kernel)
    return int(f.read_text()) if f.is_file() else 0


def _try_take_budget(kernel: str):
    """Atomically check and take one budget slot; returns None when the budget is full.
    (Check and decrement must share the lock: under ThreadPoolExecutor, check-then-take over-issues — smoke test observed 6/3.)"""
    with _LOCK:
        n = get_budget_used(kernel)
        if n >= MAX_REAL_SYNTH:
            return None
        _count_file(kernel).write_text(str(n + 1))
        return n + 1


def budget_exhausted(kernel: str) -> bool:
    return get_budget_used(kernel) >= MAX_REAL_SYNTH


# ---------------------------------------------------------------------------
# Result format conversion: our fields → upstream merlin_results dict
# ---------------------------------------------------------------------------
def _fields_to_their_format(fields: Dict) -> Dict[str, str]:
    if fields.get("ret_code") != "OK" or not fields.get("perf_cycles"):
        return {}                                  # upstream is_timeout() semantics
    def u(key_res, key_util):
        n = fields.get(key_res) or 0
        r = fields.get(key_util) or 0.0
        return f"{int(n)} ({r * 100:.0f}%)"
    t = int(fields.get("eval_time_s") or 0)
    return {
        "compilation time": f"{t // 60:02d}min {t % 60:02d}sec",
        "cycles": f"{int(fields['perf_cycles'])} (0%)",
        "lut utilization":  u("res_LUT", "util_LUT"),
        "FF utilization":   u("res_FF", "util_FF"),
        "BRAM utilization": u("res_BRAM", "util_BRAM"),
        "DSP utilization":  u("res_DSP", "util_DSP"),
        "URAM utilization": "0 (0%)",              # our parser has no URAM; xcu200 designs do not use URAM
    }


def _row_to_fields(row: sqlite3.Row) -> Dict:
    return {k: row[k] for k in row.keys()}


def _lookup(kernel: str, ck: str):
    """Look up a design already evaluated in this arm's DB (resume after an interruption)."""
    for i, p in enumerate([DB_PATH]):
        if not Path(p).is_file():
            continue
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        r = con.execute("select * from synth_results where kernel=? and canonical_key=?",
                        (kernel, ck)).fetchone()
        con.close()
        if r:
            return _row_to_fields(r), "self"
    return None, None


def _warnings_from_run(kernel: str, ck: str) -> List[str]:
    from synth_runner import safe_design_dirname, RUNS_ROOT
    log = RUNS_ROOT / kernel / "LLMDSE" / safe_design_dirname(ck) / "stdout.log"
    if not log.is_file():
        return []
    out = []
    for line in log.read_text(errors="ignore").splitlines():
        if "WARNING" in line and "HLS" in line:
            out.append(line.strip()[:300])
    return out[:40]


# ---------------------------------------------------------------------------
# eval_design-compatible entry point
# ---------------------------------------------------------------------------
def forge_eval_design(kernel: str, design: Dict[str, str], idx: int
                      ) -> Tuple[Dict[str, str], List[str]]:
    pt = _design_to_point(design)
    ck = canonical_key_from_point(pt)

    n = _try_take_budget(kernel)
    if n is None:
        # Budget exhausted: no more evaluation. Return {} (upstream is_timeout semantics); the main loop is closed out by proceed().
        print(f"[forge_eval] {kernel} budget full ({MAX_REAL_SYNTH}), skipping evaluation {ck[:60]}")
        return {}, []

    fields, src = _lookup(kernel, ck)
    if fields is not None:
        print(f"[forge_eval] {kernel} [{n}/{MAX_REAL_SYNTH}] already in DB {ck[:60]}")
        con = db_connect()
        upsert_result(con, kernel, ck, {**{k: v for k, v in fields.items()
                                           if k not in ("kernel", "canonical_key")},
                                        "notes": f"llmdse:{src}"})
        con.close()
        return _fields_to_their_format(fields), []

    print(f"[forge_eval] {kernel} [{n}/{MAX_REAL_SYNTH}] real synthesis {ck[:60]}")
    dsn = {"kernel": kernel, "canonical_key": ck, "pragma_dict": pt}
    _, _, fields = synth_one_design(dsn, idx=n, total=MAX_REAL_SYNTH, round_tag="LLMDSE")
    con = db_connect()
    upsert_result(con, kernel, ck, {**fields, "notes": "llmdse:fresh"})
    con.close()
    return _fields_to_their_format(fields), _warnings_from_run(kernel, ck)
