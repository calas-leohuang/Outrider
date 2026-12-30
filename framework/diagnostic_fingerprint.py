"""diagnostic_fingerprint.py — build the per-design diagnostic JSON.

Glues low-level parsers from ``report_parser.py`` together and applies
business logic (fail_class inference, root_cause hint composition).

Public functions
----------------
- ``build_fingerprint(design_dir, *, ret_code, synth_time_s, top_level=None)`` → dict
- ``main()`` — CLI: backfill fingerprints into ``pg_synth/results.sqlite``

See ``diagnostic_fingerprint_schema.md`` for the output JSON contract.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, List, Optional

from report_parser import (
    parse_csynth_xml,
    parse_vitis_hls_log,
    find_completed_modules,
    find_timeout_died_module,
)

SCHEMA_VERSION = "v1.0"


# ===========================================================================
# Main composer
# ===========================================================================

def build_fingerprint(
    design_dir: str | Path,
    *,
    ret_code: str,
    synth_time_s: Optional[float] = None,
    top_level_metrics: Optional[dict] = None,
) -> dict:
    """Build a complete diagnostic fingerprint for one design.

    Parameters
    ----------
    design_dir : str|Path
        Path to ``runs/<kernel>/<design_hash>/`` directory.
    ret_code : str
        Synth outcome — one of ``OK | TIMEOUT | NO_REPORT | EXCEPTION``.
    synth_time_s : float|None
        Wall-clock synthesis time (from sqlite).
    top_level_metrics : dict|None
        Optional override for top_level fields (from sqlite). Fields are merged
        with whatever csynth.xml provides, with sqlite taking priority when set.
    """
    ddir = Path(design_dir)

    # 1) Parse the raw reports
    csynth_path = ddir / "project" / "solution1" / "syn" / "report" / "csynth.xml"
    log_path = ddir / "vitis_hls.log"

    csynth = parse_csynth_xml(csynth_path) or {}
    log = parse_vitis_hls_log(log_path)

    # 2) Top-level metrics: prefer sqlite values when set, else fall back to csynth.xml
    top_level = {
        "cycles":   csynth.get("cycles"),
        "fmax_mhz": csynth.get("fmax_mhz"),
        "util_DSP":  csynth.get("util_DSP"),
        "util_BRAM": csynth.get("util_BRAM"),
        "util_LUT":  csynth.get("util_LUT"),
        "util_FF":   csynth.get("util_FF"),
    }
    if top_level_metrics:
        for k, v in top_level_metrics.items():
            if k in top_level and v is not None:
                top_level[k] = v

    # 3) Per-loop: enrich csynth per_loop with target_II from log's pipeline_results
    per_loop = list(csynth.get("per_loop", []))
    pr_by_loop = {pr["loop"]: pr for pr in log.get("pipeline_results", [])}
    for L in per_loop:
        pr = pr_by_loop.get(L["vitis_loop_name"])
        if pr is None:
            continue
        # Prefer target_II from log; achieved_II from csynth (but cross-check)
        if pr.get("target_II") is not None:
            L["target_II"] = pr["target_II"]
        if L["achieved_II"] is None and pr.get("final_II") is not None:
            L["achieved_II"] = pr["final_II"]

    # 3b) Enrich per_loop with the II-violation REASON + FIXABILITY (so the LLM/logic can decide if an II
    #     stall is fixable). memory_port → array_partition (OP-T fixable); carried_dependence → loop-carried
    #     data dependency, NOT pragma-fixable → needs a structural change (OP-EXPLORE). Matched by loop name.
    _ii_warn = {}
    for w in log.get("warnings", []):
        if w.get("loop") and str(w.get("category", "")).startswith("II_VIOLATION"):
            _ii_warn.setdefault(w["loop"], w)
    for L in per_loop:
        w = _ii_warn.get(L.get("vitis_loop_name"))
        if w and (L.get("achieved_II") or 1) > 1:
            cat = w["category"]
            if cat == "II_VIOLATION_MEMORY_PORT":
                L["ii_reason"], L["ii_fixable"] = "memory_port", "array_partition (more ports) → OP-T fixable"
            elif cat == "II_VIOLATION_CARRIED_DEP":
                L["ii_reason"], L["ii_fixable"] = "carried_dependence", "loop-carried data dep → NOT pragma-fixable, needs structural change (OP-EXPLORE)"
            else:
                L["ii_reason"], L["ii_fixable"] = "other", "unknown"
            if w.get("array"):
                L["ii_array"] = w["array"]

    # 4) fail_class inference
    fail_class = _infer_fail_class(
        ret_code=ret_code,
        per_loop=per_loop,
        log=log,
        has_csynth=bool(csynth),
    )

    # 5) TIMEOUT-specific fields
    timeout_died_at = None
    completed_modules: list[dict] = []
    if ret_code == "TIMEOUT":
        log_text = log_path.read_text(errors="replace") if log_path.is_file() else ""
        timeout_died_at = find_timeout_died_module(log_text)
        # Prefer log's pipeline_results for completed module info (more reliable)
        completed_from_log = [
            {"module": pr["loop"], "final_II": pr["final_II"], "depth": pr["depth"]}
            for pr in log.get("pipeline_results", [])
        ]
        if completed_from_log:
            completed_modules = completed_from_log
        else:
            completed_modules = find_completed_modules(ddir)

    # 6) Compose root_cause_hint
    root_cause_hint = _compose_root_cause_hint(
        fail_class=fail_class,
        per_loop=per_loop,
        warnings=log.get("warnings", []),
        error_codes=log.get("error_codes", []),
        timeout_died_at=timeout_died_at,
        completed_modules=completed_modules,
        peak_mb=log.get("peak_memory_mb"),
    )

    return {
        "ret_code":          ret_code,
        "fail_class":        fail_class,
        "synth_time_s":      synth_time_s,
        "memory_peak_mb":    log.get("peak_memory_mb"),
        "top_level":         top_level,
        "per_loop":          per_loop,
        "warnings":          log.get("warnings", []),
        "root_cause_hint":   root_cause_hint,
        "timeout_died_at":   timeout_died_at,
        "completed_modules": completed_modules,
        "schema_version":    SCHEMA_VERSION,
        "extracted_at":      _dt.datetime.utcnow().isoformat(timespec="seconds") + "Z",
    }


# ===========================================================================
# fail_class inference
# ===========================================================================

def _infer_fail_class(
    *,
    ret_code: str,
    per_loop: list[dict],
    log: dict,
    has_csynth: bool,
) -> str:
    """Map (ret_code, parsed reports) → fail_class enum."""
    error_codes = set(log.get("error_codes", []))
    last_lines = log.get("last_log_lines", [])
    last_text = "\n".join(last_lines)

    # --- OK path ---
    if ret_code == "OK" and has_csynth:
        # OK_WITH_II_VIOLATION (HARD): explicit target_II and achieved > target
        for L in per_loop:
            tgt = L.get("target_II")
            ach = L.get("achieved_II")
            if tgt is not None and ach is not None and ach > tgt:
                return "OK_WITH_II_VIOLATION"
        # OK_WITH_SOFT_II_VIOLATION: no explicit target, but Vitis emitted II_VIOLATION_*
        # warnings AND some loop ended at II > 1 (Vitis tried II=1..N internally and failed)
        ii_violation_warnings = [
            w for w in log.get("warnings", [])
            if w.get("category", "").startswith("II_VIOLATION_")
        ]
        if ii_violation_warnings:
            for L in per_loop:
                if L.get("achieved_II") is not None and L["achieved_II"] > 1:
                    # Does any warning match this loop?
                    if any(w.get("loop") == L["vitis_loop_name"] for w in ii_violation_warnings):
                        return "OK_WITH_SOFT_II_VIOLATION"
        return "OK"

    # --- NO_REPORT path ---
    if ret_code == "NO_REPORT":
        if "HLS 200-1715" in error_codes:
            return "SOURCE_SYNTH_ERROR"
        peak = log.get("peak_memory_mb")
        if peak is not None and peak > 10240:    # > 10 GB
            return "MEMORY_EXHAUST"
        return "UNKNOWN_FAILURE"

    # --- TIMEOUT path ---
    if ret_code == "TIMEOUT":
        # Inspect the last few log lines to guess what stage was running
        if "[SCHED 204-" in last_text or "Scheduling" in last_text:
            return "TIMEOUT_SCHED"
        if "[BIND 205-" in last_text or "Binding" in last_text:
            return "TIMEOUT_BIND"
        if "[HLS 200-10]" in last_text and "Synthesizing" in last_text:
            return "TIMEOUT_SYNTH"
        return "TIMEOUT_SCHED"    # Default — scheduling is the most common cause

    # --- EXCEPTION path ---
    if ret_code == "EXCEPTION":
        return "UNKNOWN_FAILURE"

    return "UNKNOWN_FAILURE"


# ===========================================================================
# Root cause hint composer (1-sentence summary for the LLM)
# ===========================================================================

def _compose_root_cause_hint(
    *,
    fail_class: str,
    per_loop: list[dict],
    warnings: list[dict],
    error_codes: list[str],
    timeout_died_at: Optional[str],
    completed_modules: list[dict],
    peak_mb: Optional[float],
) -> Optional[str]:
    """Build a concise human-readable root cause summary.

    Returns None for clean OK designs.
    """
    if fail_class == "OK":
        return None

    if fail_class in ("OK_WITH_II_VIOLATION", "OK_WITH_SOFT_II_VIOLATION"):
        if fail_class == "OK_WITH_II_VIOLATION":
            bad_loops = [
                L for L in per_loop
                if L.get("target_II") is not None
                   and L.get("achieved_II") is not None
                   and L["achieved_II"] > L["target_II"]
            ]
        else:    # SOFT
            ii_warn_loops = {
                w.get("loop") for w in warnings
                if w.get("category", "").startswith("II_VIOLATION_") and w.get("loop")
            }
            bad_loops = [
                L for L in per_loop
                if L.get("vitis_loop_name") in ii_warn_loops
                   and L.get("achieved_II") is not None and L["achieved_II"] > 1
            ]
        if bad_loops:
            # Worst loop = highest achieved_II/target_II ratio (use 1 as implicit target for SOFT)
            def _ratio(L):
                tgt = L.get("target_II") or 1
                return (L.get("achieved_II") or 0) / max(1, tgt)
            worst = max(bad_loops, key=_ratio)
            tgt_for_msg = worst.get("target_II") or 1
            ratio = worst["achieved_II"] / max(1, tgt_for_msg)
            soft_tag = " (no explicit target; Vitis tried II=1..N internally)" if fail_class == "OK_WITH_SOFT_II_VIOLATION" else ""

            mem_warns = [w for w in warnings
                         if w.get("category") == "II_VIOLATION_MEMORY_PORT"
                         and w.get("loop") == worst["vitis_loop_name"]]
            if mem_warns:
                arrays = sorted({w["array"] for w in mem_warns if w.get("array")})
                arr_str = ", ".join(arrays) if arrays else "an array"
                return (
                    f"Loop '{worst['vitis_loop_name']}' II={worst['achieved_II']} "
                    f"(target {tgt_for_msg}, {ratio:.0f}x slowdown){soft_tag} — "
                    f"array '{arr_str}' has limited memory ports; partitioning may help"
                )
            return (
                f"Loop '{worst['vitis_loop_name']}' II={worst['achieved_II']} "
                f"(target {tgt_for_msg}){soft_tag} — pipelining couldn't hit target"
            )

    if fail_class == "SOURCE_SYNTH_ERROR":
        peak_str = f"; peak memory {peak_mb:.0f} MB" if peak_mb else ""
        return (
            f"Source synthesis failed (ERROR code(s): {', '.join(error_codes)}){peak_str} "
            "— likely transform-stage explosion from aggressive PARALLEL / flatten"
        )

    if fail_class == "MEMORY_EXHAUST":
        return (
            f"Memory exhausted ({peak_mb:.0f} MB) during synthesis "
            "— reduce PARALLEL factors or disable flatten on large loops"
        )

    if fail_class.startswith("TIMEOUT"):
        n_done = len(completed_modules)
        if timeout_died_at:
            return (
                f"Vitis was killed during '{timeout_died_at}' "
                f"({n_done} prior sub-module(s) completed). "
                "Stage explosion — try lowering PARA factor or removing PIPE flatten on inner loops"
            )
        return f"Synthesis timed out; {n_done} sub-module(s) completed before being killed"

    if fail_class == "UNKNOWN_FAILURE":
        if error_codes:
            return f"Unclassified failure; Vitis emitted ERROR codes: {', '.join(error_codes)}"
        return None

    return None


# ===========================================================================
# CLI: backfill fingerprints into pg_synth/results.sqlite
# ===========================================================================

SYNTH_LOOP   = Path(__file__).resolve().parent
DEFAULT_DB = SYNTH_LOOP / "pg_synth" / "results.sqlite"
DEFAULT_RUNS = SYNTH_LOOP / "runs"


TABLE_NAME = "synth_results"


def _ensure_diagnostic_column(conn: sqlite3.Connection) -> None:
    """Add ``diagnostic_json`` TEXT column to ``synth_results`` table if missing."""
    cur = conn.execute(f"PRAGMA table_info({TABLE_NAME})")
    cols = {row[1] for row in cur.fetchall()}
    if "diagnostic_json" not in cols:
        conn.execute(f"ALTER TABLE {TABLE_NAME} ADD COLUMN diagnostic_json TEXT")
        conn.commit()


def _row_to_metric_overrides(row: sqlite3.Row) -> dict:
    """Pick fields out of sqlite row that we want to override csynth.xml with."""
    out = {}
    if "perf_cycles" in row.keys() and row["perf_cycles"] is not None:
        out["cycles"] = int(row["perf_cycles"])
    for k in ("util_DSP", "util_BRAM", "util_LUT", "util_FF", "fmax_mhz"):
        if k in row.keys() and row[k] is not None:
            out[k] = row[k]
    return out


def _canonical_key_to_dir(runs_root: Path, kernel: str, canonical_key: str) -> Optional[Path]:
    """Find the run directory for a canonical_key.

    ``safe_design_dirname`` uses Python's built-in ``hash()``, which is
    non-deterministic across processes (PYTHONHASHSEED is randomised per
    process). So we can't reconstruct the full dirname — instead we list the
    kernel's runs/ subdir and match by deterministic prefix.

    Layout: per-round subfolders ``runs/<kernel>/<round_tag>/<design>/`` (R0, R1, R2, ...).
    """
    base = canonical_key.replace("__", "").replace(".", "_")
    short_name = base if len(base) <= 100 else base[:100]
    kernel_runs = runs_root / kernel
    if not kernel_runs.is_dir():
        return None

    # Helper: look for matching design dirs under a given parent (one level only)
    def _scan(parent: Path) -> List[Path]:
        if not parent.is_dir():
            return []
        # Exact match (canonical_keys that didn't trigger 100-char hash truncation)
        exact = parent / base
        if exact.is_dir():
            return [exact]
        # Prefix match
        return [d for d in parent.iterdir()
                if d.is_dir() and d.name.startswith(short_name + "_HASH")]

    # Scan per-round subfolders ``R0`` ``R1`` ``R2`` ...
    candidates: List[Path] = []
    for sub in ("R0", "R1", "R2", "R3", "R4", "R5"):
        candidates.extend(_scan(kernel_runs / sub))

    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    # Multiple HASH suffixes collide on the same 100-char prefix (PYTHONHASHSEED was
    # different on the original run). Prefer the one with the real synthesis log;
    # the other is usually a leftover skeleton with only src/.
    with_log = [d for d in candidates if (d / "vitis_hls.log").is_file()]
    if len(with_log) == 1:
        return with_log[0]
    if len(with_log) > 1:
        # Still ambiguous: prefer the largest one (most artifacts on disk)
        return max(with_log, key=lambda d: sum(p.stat().st_size for p in d.rglob('*') if p.is_file()))
    # No candidate has a log — fallback to first
    return candidates[0]


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="Build diagnostic fingerprints from Vitis HLS reports."
    )
    p.add_argument("--db", type=Path, default=DEFAULT_DB,
                   help=f"Path to sqlite DB (default: {DEFAULT_DB})")
    p.add_argument("--runs", type=Path, default=DEFAULT_RUNS,
                   help=f"Path to runs/ directory (default: {DEFAULT_RUNS})")
    p.add_argument("--limit", type=int, default=None,
                   help="Limit processing to N designs (for testing)")
    p.add_argument("--only-missing", action="store_true",
                   help="Skip designs that already have diagnostic_json filled in")
    p.add_argument("--single", type=str, default=None,
                   help="Process a single (kernel, design_hash) — comma-separated")
    p.add_argument("--dump-only", action="store_true",
                   help="Build fingerprints but only print to stdout, don't write to DB")
    args = p.parse_args(argv)

    if not args.db.is_file():
        print(f"ERROR: DB not found at {args.db}", file=sys.stderr)
        return 1
    if not args.runs.is_dir():
        print(f"ERROR: runs/ directory not found at {args.runs}", file=sys.stderr)
        return 1

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    _ensure_diagnostic_column(conn)

    # Build WHERE clauses
    where = []
    params: list[Any] = []
    if args.single:
        kernel, ck = args.single.split(",", 1)
        where.append("kernel = ?")
        where.append("canonical_key = ?")
        params.extend([kernel.strip(), ck.strip()])
    if args.only_missing:
        where.append("(diagnostic_json IS NULL OR diagnostic_json = '')")
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
    limit_sql = f" LIMIT {args.limit}" if args.limit else ""

    rows = conn.execute(
        f"SELECT * FROM {TABLE_NAME}{where_sql}{limit_sql}",
        params,
    ).fetchall()

    print(f"[fingerprint] Processing {len(rows)} design(s) from {args.db}")

    ok_count = err_count = miss_count = 0
    fail_class_hist: dict[str, int] = {}
    for i, row in enumerate(rows, 1):
        kernel = row["kernel"]
        ck = row["canonical_key"]
        ret_code = row["ret_code"]
        stime = row["eval_time_s"]
        try:
            ddir = _canonical_key_to_dir(args.runs, kernel, ck)
            if ddir is None or not ddir.is_dir():
                print(f"  [{i}/{len(rows)}] {kernel}/{ck[:60]}...: SKIP (no run dir)")
                miss_count += 1
                continue
            fp = build_fingerprint(
                ddir,
                ret_code=ret_code,
                synth_time_s=stime,
                top_level_metrics=_row_to_metric_overrides(row),
            )
            fc = fp["fail_class"]
            fail_class_hist[fc] = fail_class_hist.get(fc, 0) + 1
            if args.dump_only:
                print(f"  [{i}/{len(rows)}] {kernel}/{ck[:50]}...: fail_class={fc}")
                if args.limit and args.limit <= 5:
                    print(json.dumps(fp, indent=2))
            else:
                conn.execute(
                    f"UPDATE {TABLE_NAME} SET diagnostic_json = ? "
                    "WHERE kernel = ? AND canonical_key = ?",
                    (json.dumps(fp, separators=(",", ":")), kernel, ck),
                )
                if i % 20 == 0 or i == len(rows):
                    print(f"  [{i}/{len(rows)}] {kernel}/{ck[:50]}...: fail_class={fc}")
            ok_count += 1
        except Exception as e:
            err_count += 1
            print(f"  [{i}/{len(rows)}] {kernel}: EXCEPTION {type(e).__name__}: {e}",
                  file=sys.stderr)
    if not args.dump_only:
        conn.commit()

    print(f"\n[fingerprint] Done: {ok_count} ok, {miss_count} missing-runs, {err_count} errors")
    print("[fingerprint] fail_class distribution:")
    for fc, n in sorted(fail_class_hist.items(), key=lambda x: -x[1]):
        print(f"  {fc:30s}  {n}")
    return 0 if err_count == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
