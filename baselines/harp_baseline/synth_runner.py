#!/usr/bin/env python3
"""
Phase 2b: synth_runner.py  (Vitis HLS direct, no Merlin)
========================================================

Loops over designs in ``designs_to_synthesize.json`` and runs the full pipeline:

    HARP/dse_database/merlin_prj/<kernel>/.../<kernel>.c   (template with auto{...})
        |  pragma_inject.inject_pragmas(point)
        v
    src/<kernel>.c          (concrete pragma values, still ACCEL style)
        |  accel_to_hls.translate()
        v
    src/<kernel>_hls.c      (Vitis HLS pragma style, placed inside loop bodies)
        |  vitis_hls -f run_hls.tcl   (set_part xcu200, 100 MHz, csynth_design)
        v
    project/solution1/syn/report/<top_func>_csynth.xml
        |  parse: cycles + util_BRAM + util_DSP + util_LUT + util_FF + Fmax
        v
    SQLite row (kernel, canonical_key, ...)

Features:
- Resumable: skips designs already in DB.
- Per-design isolation: any single failure does not stop the batch.
- Progress log: appends one line per START/DONE/FAIL to synthesis_loop/progress.log
- Optional parallelism (--jobs N) via multiprocessing.
- Tail any per-design log: synthesis_loop/runs/<kernel>/<design>/stdout.log
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

# Make sibling modules importable when run as script
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pragma_inject import inject_pragmas        # noqa: E402

# ACCEL → HLS translator (Merlin-equivalent: TILE strip-mining + ARRAY_PARTITION auto-emit).
from accel_to_hls import translate as accel_to_hls_translate  # noqa: E402


# ============================================================================
# Configuration
# ============================================================================

# [FORGE-CoGNN] This file lives under FORGE/baselines/forge_cognn/, two levels deeper than the original, so paths must be recomputed.
#   The original ROOT=parent.parent would resolve to FORGE/baselines/, and then
#     · WORKSPACE becomes FORGE/  -> looks for merlin templates in FORGE/HARP/dse_database (does not exist) -> everything fails
#     · SYNTH_LOOP becomes FORGE/baselines/synthesis_loop/ -> runs/ and the DB land in the wrong place
#   RUNS_ROOT decides where hundreds of GB of synthesis logs go; it must stay inside this copy and never touch the original line's runs/.
_HERE      = Path(__file__).resolve().parent          # = FORGE/baselines/forge_cognn/
ROOT       = _HERE.parent.parent                      # = FORGE/
WORKSPACE  = ROOT.parent                              # = workspace/ (sibling directory of HARP/)
SYNTH_LOOP = _HERE                                    # this copy's own working root
CATALOG    = SYNTH_LOOP / "designs_to_synthesize.json"
# NOTE (2026-05-26): the master results DB has been split into two physically
# isolated databases to prevent any accidental HARP knowledge leakage into
# FORGE development:
#   pg_synth/results.sqlite       — FORGE's own real-synth data (R0 FORGE-selected +
#                                   all future R1+ rounds). Default writer.
#   harp_baseline/results.sqlite  — HARP baseline ONLY (read-only, comparison).
# Pass --db <path> on the CLI to override the default below.
DB_PATH    = SYNTH_LOOP / "db" / "harp_cognn20.sqlite"
RUNS_ROOT  = SYNTH_LOOP / "runs"
PROGRESS_LOG = SYNTH_LOOP / "progress.log"

# HARP repo lives outside FORGE (it is third-party code/data).
HARP_DSE_DB = WORKSPACE / "HARP" / "dse_database"

# kernel name in catalog -> directory name in HARP/dse_database/merlin_prj/
KERNEL_DIR_ALIAS: Dict[str, str] = {
    "stencil": "stencil_stencil2d",
}

# External tool (not part of this repo). Default assumes `vitis_hls` is on PATH
# (e.g. after `source <Vitis>/settings64.sh`). Override with env vars if needed:
#   export VITIS_HLS_BIN=/path/to/Vitis_HLS/2022.1/bin/vitis_hls
VITIS_HLS_BIN = os.environ.get("VITIS_HLS_BIN", "vitis_hls")
VITIS_HLS_SETTINGS = os.environ.get("VITIS_HLS_SETTINGS", "")
FPGA_PART = os.environ.get("FPGA_PART", "xcu200-fsgd2104-2-e")
CLOCK_PERIOD_NS = float(os.environ.get("CLOCK_PERIOD_NS", "10"))   # 100 MHz

# Per-design wall-clock timeout (seconds)
SYNTH_TIMEOUT = int(os.environ.get("SYNTH_TIMEOUT", str(60 * 30)))  # 30 min default. All rounds (R0-R4) and every baseline run at 30min so cross-round AND vs-baseline comparisons stay apples-to-apples. TRADEOFF (measured): ~20% of designs usable under a 90min cap synthesize in 30-90min (e.g. syrk 30409 @82min, mvt 942 @68min, adi 394681 @82min) and become TIMEOUT under 30min — accepted, results are framed as "best design within a 30min synthesis budget". Override via SYNTH_TIMEOUT env var.


# ============================================================================
# DB schema
# ============================================================================

SCHEMA = """
CREATE TABLE IF NOT EXISTS synth_results (
    kernel        TEXT NOT NULL,
    canonical_key TEXT NOT NULL,
    perf_cycles   REAL,
    fmax_mhz      REAL,
    util_BRAM     REAL,
    util_DSP      REAL,
    util_LUT      REAL,
    util_FF       REAL,
    res_BRAM      INTEGER,
    res_DSP       INTEGER,
    res_LUT       INTEGER,
    res_FF        INTEGER,
    avail_BRAM    INTEGER,
    avail_DSP     INTEGER,
    avail_LUT     INTEGER,
    avail_FF      INTEGER,
    valid         INTEGER,        -- 1 if csynth.xml parsed successfully
    ret_code      TEXT,           -- OK / TIMEOUT / NO_REPORT / EXCEPTION / SET_PART_FAIL ...
    eval_time_s   REAL,
    started_at    TEXT,
    finished_at   TEXT,
    part          TEXT,
    clock_ns      REAL,
    notes         TEXT,
    PRIMARY KEY (kernel, canonical_key)
);
CREATE INDEX IF NOT EXISTS idx_kernel ON synth_results(kernel);
CREATE INDEX IF NOT EXISTS idx_valid  ON synth_results(valid);
"""


def db_connect(path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=60)
    conn.executescript(SCHEMA)
    return conn


def is_already_done(conn: sqlite3.Connection, kernel: str, ck: str) -> bool:
    cur = conn.execute(
        "SELECT 1 FROM synth_results WHERE kernel=? AND canonical_key=?",
        (kernel, ck),
    )
    return cur.fetchone() is not None


def upsert_result(conn: sqlite3.Connection, kernel: str, ck: str, fields: Dict[str, Any]):
    cols = ["kernel", "canonical_key"] + list(fields.keys())
    placeholders = ",".join("?" * len(cols))
    vals = [kernel, ck] + list(fields.values())
    conn.execute(
        f"INSERT OR REPLACE INTO synth_results ({','.join(cols)}) VALUES ({placeholders})",
        vals,
    )
    conn.commit()


# ============================================================================
# Helpers — paths
# ============================================================================

def merlin_prj_dirname(kernel: str) -> str:
    return KERNEL_DIR_ALIAS.get(kernel, kernel)


def get_kernel_template_c(kernel: str) -> Path:
    """Locate HARP's <kernel>.c with auto{...} placeholders."""
    d = merlin_prj_dirname(kernel)
    p = HARP_DSE_DB / "merlin_prj" / d / "xilinx_dse" / d / f"{d}.c"
    if not p.is_file():
        # Some HARP repos put the file as <kernel>.c inside <alias>/ subdir
        alt = HARP_DSE_DB / "merlin_prj" / d / "xilinx_dse" / d / f"{kernel}.c"
        if alt.is_file():
            return alt
        raise FileNotFoundError(f"kernel template not found for {kernel}: {p}")
    return p


def detect_top_function(c_text: str) -> str:
    """Find first top-level 'void <name>(...)' definition."""
    m = re.search(r"^\s*void\s+(\w+)\s*\(", c_text, re.MULTILINE)
    if not m:
        raise ValueError("no 'void <name>(' found in kernel C source")
    return m.group(1)


def safe_design_dirname(canonical_key: str) -> str:
    """Make a filesystem-safe short name from canonical key."""
    s = canonical_key.replace("__", "").replace(".", "_")
    if len(s) > 100:
        s = s[:100] + "_HASH" + str(abs(hash(canonical_key)) % 10000)
    return s


# ============================================================================
# Pipeline — single design
# ============================================================================

def write_run_hls_tcl(tcl_path: Path, top_function: str, hls_c_path: Path, design_name: str):
    """hls_c_path is the relative path (e.g. Path('src/jacobi-1d_hls.c')) used as-is in add_files."""
    tcl = f"""# Auto-generated by synth_runner.py — Vitis HLS 2022.1 direct csynth
set project_name "project"
set solution_name "solution1"
set top_function  "{top_function}"

open_project -reset $project_name
add_files "{hls_c_path.as_posix()}"

set_top $top_function
open_solution $solution_name

# FPGA part: {FPGA_PART}
set_part {{{FPGA_PART}}}

# Clock: {1000.0/CLOCK_PERIOD_NS:.0f} MHz
create_clock -period {CLOCK_PERIOD_NS} -name default

csynth_design

close_project
exit
"""
    tcl_path.write_text(tcl)


def parse_csynth_xml(xml_path: Path) -> Dict[str, Any]:
    """Parse Vitis HLS csynth.xml, return cycles + resources."""
    tree = ET.parse(str(xml_path))
    root = tree.getroot()

    perf = root.find(".//PerformanceEstimates/SummaryOfOverallLatency")
    cycles = None
    if perf is not None:
        wc = perf.find("Worst-caseLatency")
        if wc is not None and wc.text and wc.text.strip().isdigit():
            cycles = float(wc.text.strip())

    timing = root.find(".//PerformanceEstimates/SummaryOfTimingAnalysis/EstimatedClockPeriod")
    fmax_mhz = None
    if timing is not None and timing.text:
        try:
            est_ns = float(timing.text.strip())
            if est_ns > 0:
                fmax_mhz = 1000.0 / est_ns
        except ValueError:
            pass

    res = root.find(".//AreaEstimates/Resources")
    avail = root.find(".//AreaEstimates/AvailableResources")

    def _txt(elt, name):
        if elt is None:
            return None
        c = elt.find(name)
        if c is None or c.text is None:
            return None
        try:
            return int(c.text.strip())
        except ValueError:
            return None

    res_BRAM = _txt(res, "BRAM_18K")
    res_DSP  = _txt(res, "DSP")
    res_LUT  = _txt(res, "LUT")
    res_FF   = _txt(res, "FF")

    av_BRAM  = _txt(avail, "BRAM_18K") or 4320   # xcu200 defaults
    av_DSP   = _txt(avail, "DSP")     or 6840
    av_LUT   = _txt(avail, "LUT")     or 1182240
    av_FF    = _txt(avail, "FF")      or 2364480

    def _ratio(num, denom):
        if num is None or denom in (None, 0):
            return None
        return num / float(denom)

    return {
        "perf_cycles": cycles,
        "fmax_mhz":    fmax_mhz,
        "util_BRAM":   _ratio(res_BRAM, av_BRAM),
        "util_DSP":    _ratio(res_DSP,  av_DSP),
        "util_LUT":    _ratio(res_LUT,  av_LUT),
        "util_FF":     _ratio(res_FF,   av_FF),
        "res_BRAM":    res_BRAM,
        "res_DSP":     res_DSP,
        "res_LUT":     res_LUT,
        "res_FF":      res_FF,
        "avail_BRAM":  av_BRAM,
        "avail_DSP":   av_DSP,
        "avail_LUT":   av_LUT,
        "avail_FF":    av_FF,
    }


def make_pragma_dict_native(d: Dict[str, Any]) -> Dict[str, Any]:
    """Convert torch tensors / 'NA' sentinel to native types."""
    out: Dict[str, Any] = {}
    for k, v in d.items():
        if hasattr(v, "item"):
            try:
                v = v.item()
            except Exception:
                v = str(v)
        if isinstance(v, str) and v == "NA":
            v = ""
        out[k] = v
    return out


def progress(msg: str):
    """Append a line to PROGRESS_LOG and also print."""
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    PROGRESS_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(PROGRESS_LOG, "a") as f:
        f.write(line + "\n")
    print(line, flush=True)


def synth_one_design(design: Dict[str, Any], idx: int, total: int,
                     round_tag: Optional[str] = None) -> Tuple[str, str, Dict[str, Any]]:
    """Run the full pipeline on one design. Returns (kernel, canonical_key, fields_dict).

    If ``round_tag`` is provided (e.g. ``"R3"``), work directories are placed under
    ``runs/<kernel>/<round_tag>/<design>/`` instead of ``runs/<kernel>/<design>/``.
    """
    kernel = design["kernel"]
    ck     = design["canonical_key"]
    point  = make_pragma_dict_native(design["pragma_dict"])
    started_at = datetime.now().isoformat(timespec="seconds")

    design_name = safe_design_dirname(ck)
    if round_tag:
        work_dir = RUNS_ROOT / kernel / round_tag / design_name
    else:
        work_dir = RUNS_ROOT / kernel / design_name
    work_dir.mkdir(parents=True, exist_ok=True)
    src_dir = work_dir / "src"
    src_dir.mkdir(parents=True, exist_ok=True)

    progress(f"[START] [{idx}/{total}] {kernel} | {ck[:80]}")

    fields: Dict[str, Any] = {
        "started_at":  started_at,
        "part":        FPGA_PART,
        "clock_ns":    CLOCK_PERIOD_NS,
    }

    try:
        # Step 1: pragma inject
        template_path = get_kernel_template_c(kernel)
        template_text = template_path.read_text()
        accel_text = inject_pragmas(template_text, point)
        accel_c_path = src_dir / f"{kernel}.c"
        accel_c_path.write_text(accel_text)

        # Step 2: ACCEL → HLS pragma translate
        hls_text = accel_to_hls_translate(accel_text)
        hls_c_path = src_dir / f"{kernel}_hls.c"
        hls_c_path.write_text(hls_text)

        # Step 3: detect top function
        top_function = detect_top_function(hls_text)

        # Step 4: write Tcl
        tcl_path = work_dir / "run_hls.tcl"
        # vitis_hls is launched from work_dir, so add_files uses relative path
        # Make Tcl reference src/<kernel>_hls.c
        write_run_hls_tcl(
            tcl_path,
            top_function=top_function,
            hls_c_path=Path("src") / hls_c_path.name,
            design_name=design_name,
        )

        # Step 5: launch vitis_hls
        # NOTE: caller env must have sourced VITIS_HLS_SETTINGS already.
        # Spawn in its own process group (start_new_session=True) so that on
        # timeout we can kill the whole group, including grandchild clang/csynth
        # workers. Otherwise subprocess.run(timeout=) only kills the direct
        # child (bash loader) and grandchildren keep burning 100% CPU forever.
        stdout_path = work_dir / "stdout.log"
        cmd = [VITIS_HLS_BIN, "-f", "run_hls.tcl"]
        t0 = time.time()
        with open(stdout_path, "wb") as logf:
            proc = subprocess.Popen(
                cmd,
                cwd=str(work_dir),
                stdout=logf, stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            try:
                proc.wait(timeout=SYNTH_TIMEOUT)
            except subprocess.TimeoutExpired:
                # Kill the whole process group (vitis_hls + all clang grandchildren)
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
                # Give it 5s to exit cleanly, then SIGKILL
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        pass
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
                fields.update({
                    "valid": 0, "ret_code": "TIMEOUT",
                    "eval_time_s": time.time() - t0,
                    "finished_at": datetime.now().isoformat(timespec="seconds"),
                    "notes": f"timeout > {SYNTH_TIMEOUT}s (process group killed)",
                })
                progress(f"[FAIL]  [{idx}/{total}] {kernel} | TIMEOUT after {SYNTH_TIMEOUT}s")
                return kernel, ck, fields
        eval_time = time.time() - t0

        # Step 6: locate csynth.xml report
        report_xml = work_dir / "project" / "solution1" / "syn" / "report" / f"{top_function}_csynth.xml"
        if not report_xml.is_file():
            tail = ""
            try:
                with open(stdout_path, "rb") as f:
                    data = f.read()[-3000:]
                tail = data.decode(errors="ignore")
            except Exception:
                pass
            fields.update({
                "valid": 0, "ret_code": "NO_REPORT",
                "eval_time_s": eval_time,
                "finished_at": datetime.now().isoformat(timespec="seconds"),
                "notes": tail[-1500:],
            })
            progress(f"[FAIL]  [{idx}/{total}] {kernel} | NO_REPORT (see {stdout_path})")
            return kernel, ck, fields

        # Step 7: parse
        parsed = parse_csynth_xml(report_xml)
        fields.update(parsed)
        fields.update({
            "valid": 1 if parsed.get("perf_cycles") else 0,
            "ret_code": "OK",
            "eval_time_s": eval_time,
            "finished_at": datetime.now().isoformat(timespec="seconds"),
        })

        cyc = fields.get("perf_cycles")
        dsp = fields.get("util_DSP")
        cyc_str = f"{cyc:.0f}" if cyc else "NA"
        dsp_pct = (dsp * 100) if dsp else 0.0
        progress(
            f"[DONE]  [{idx}/{total}] {kernel} | cycles={cyc_str} "
            f"DSP={dsp_pct:.1f}% in {eval_time:.0f}s"
        )
        return kernel, ck, fields

    except Exception:
        tb = traceback.format_exc()
        fields.update({
            "valid": 0, "ret_code": "EXCEPTION",
            "finished_at": datetime.now().isoformat(timespec="seconds"),
            "notes": tb[-2000:],
        })
        progress(f"[FAIL]  [{idx}/{total}] {kernel} | EXCEPTION: {tb.splitlines()[-1][:160]}")
        return kernel, ck, fields


# ============================================================================
# Worker entry-point (must be top-level for multiprocessing pickling)
# ============================================================================

def _worker_synth(args):
    design, idx, total, round_tag = args
    return synth_one_design(design, idx, total, round_tag=round_tag)


# ============================================================================
# Driver
# ============================================================================

def main():
    ap = argparse.ArgumentParser(description="Phase 2b: Vitis HLS direct synthesis runner")
    ap.add_argument("--catalog", default=str(CATALOG),
                    help=f"designs JSON (default: {CATALOG})")
    ap.add_argument("--db", default=str(DB_PATH),
                    help=f"sqlite output (default: {DB_PATH})")
    ap.add_argument("--kernel", default=None,
                    help="Restrict to one kernel (e.g. --kernel jacobi-1d)")
    ap.add_argument("--limit", type=int, default=None,
                    help="Cap to first N designs (for smoke testing)")
    ap.add_argument("--jobs", type=int, default=1,
                    help="Parallel vitis_hls workers (RAM-heavy; xcu200 needs ~10GB each)")
    ap.add_argument("--rerun", action="store_true",
                    help="Ignore results already in the DB and rerun every design (DESTRUCTIVE)")
    ap.add_argument("--dry-run", action="store_true",
                    help="Only print the queue, do not synthesize")
    ap.add_argument("--round-tag", type=str, default=None,
                    help="Optional round subfolder tag (e.g. 'R3'). When set, work "
                         "directories become runs/<kernel>/<round-tag>/<design>/ "
                         "instead of runs/<kernel>/<design>/. Use this to keep each "
                         "round's output cleanly separated.")
    args = ap.parse_args()

    catalog_path = Path(args.catalog)
    with open(catalog_path) as f:
        all_designs = json.load(f)

    if args.kernel:
        all_designs = [d for d in all_designs if d["kernel"] == args.kernel]
    if args.limit:
        all_designs = all_designs[:args.limit]

    # Build the queue, skipping designs already in DB
    db_conn = db_connect(Path(args.db))
    queue = []
    skipped = 0
    for d in all_designs:
        if not args.rerun and is_already_done(db_conn, d["kernel"], d["canonical_key"]):
            skipped += 1
            continue
        queue.append(d)
    db_conn.close()

    progress("=" * 60)
    progress(f"BATCH START: {len(queue)} new designs, {skipped} already done, "
             f"jobs={args.jobs}, part={FPGA_PART}, clock={CLOCK_PERIOD_NS}ns"
             + (f", round_tag={args.round_tag}" if args.round_tag else ""))
    progress("=" * 60)

    if args.dry_run:
        for i, d in enumerate(queue, 1):
            print(f"  [{i}/{len(queue)}] {d['kernel']} | {d['canonical_key'][:80]}")
        # remove the BATCH START line we just appended for dry-run
        try:
            if PROGRESS_LOG.is_file():
                lines = PROGRESS_LOG.read_text().splitlines()
                trimmed = [ln for ln in lines if "BATCH START" not in ln and "=" * 60 not in ln]
                if not trimmed:
                    PROGRESS_LOG.unlink(missing_ok=True)
                else:
                    PROGRESS_LOG.write_text("\n".join(trimmed) + "\n")
        except Exception:
            pass
        return

    if not queue:
        progress("[DONE] queue empty, nothing to do")
        return

    n_ok = n_fail = 0

    if args.jobs <= 1:
        # Serial — simplest, easiest to debug
        for i, d in enumerate(queue, 1):
            kernel, ck, fields = synth_one_design(d, i, len(queue),
                                                   round_tag=args.round_tag)
            conn = db_connect(Path(args.db))
            upsert_result(conn, kernel, ck, fields)
            conn.close()
            if fields.get("valid"):
                n_ok += 1
            else:
                n_fail += 1
    else:
        # Parallel — use ProcessPoolExecutor
        wargs = [(d, i, len(queue), args.round_tag) for i, d in enumerate(queue, 1)]
        with ProcessPoolExecutor(max_workers=args.jobs) as ex:
            futures = [ex.submit(_worker_synth, wa) for wa in wargs]
            for fut in as_completed(futures):
                kernel, ck, fields = fut.result()
                conn = db_connect(Path(args.db))
                upsert_result(conn, kernel, ck, fields)
                conn.close()
                if fields.get("valid"):
                    n_ok += 1
                else:
                    n_fail += 1

    progress("=" * 60)
    progress(f"BATCH DONE: {n_ok} ok, {n_fail} fail, {skipped} previously-done")
    progress("=" * 60)


if __name__ == "__main__":
    main()
