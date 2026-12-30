"""report_parser.py — low-level parsers for Vitis HLS 2022.1 report files.

Each parser returns a plain dict / list (JSON-safe). No business logic
about "what is a failure" lives here — that is the job of
``diagnostic_fingerprint.py``.

Public functions
----------------
- ``parse_csynth_xml(path)`` → dict | None
- ``parse_vitis_hls_log(path)`` → dict (warnings, info_lines, peak_mb, last_lines)
- ``find_completed_modules(design_dir)`` → list of {module, final_II, depth}
- ``find_timeout_died_module(log_text)`` → str | None
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Optional


# ===========================================================================
# 1) csynth.xml — per-loop II / latency / cycles / utilization
# ===========================================================================

def parse_csynth_xml(path: str | Path) -> Optional[dict]:
    """Parse a Vitis HLS ``csynth.xml`` (top-level synthesis report).

    Returns dict shape::

        {
            "cycles": int | None,
            "fmax_mhz": float | None,
            "util_DSP": float | None,    # 0.0 - 1.0
            "util_BRAM": float | None,
            "util_LUT": float | None,
            "util_FF": float | None,
            "per_loop": [
                {"vitis_loop_name": str, "module": str|None, "trip_count": int|None,
                 "target_II": int|None, "achieved_II": int|None, "latency": int|None,
                 "depth": int|None, "pipeline_type": "yes"|"no"|"stp"|None}
            ]
        }

    Returns ``None`` if the file doesn't exist or fails to parse.
    """
    p = Path(path)
    if not p.is_file():
        return None
    try:
        tree = ET.parse(p)
        root = tree.getroot()
    except Exception:
        return None

    out: dict[str, Any] = {
        "cycles": None,
        "fmax_mhz": None,
        "util_DSP": None,
        "util_BRAM": None,
        "util_LUT": None,
        "util_FF": None,
        "per_loop": [],
    }

    # Top-level cycles + fmax
    perf = root.find("PerformanceEstimates")
    if perf is not None:
        sol = perf.find("SummaryOfOverallLatency")
        if sol is not None:
            best = sol.find("Best-caseLatency")
            if best is not None and best.text and best.text.strip().isdigit():
                out["cycles"] = int(best.text)
        timing = perf.find("SummaryOfTimingAnalysis")
        if timing is not None:
            est = timing.find("EstimatedClockPeriod")
            if est is not None and est.text:
                try:
                    period_ns = float(est.text)
                    if period_ns > 0:
                        out["fmax_mhz"] = round(1000.0 / period_ns, 2)
                except ValueError:
                    pass

    # Utilization from <AreaEstimates> (top-level only)
    area = root.find("AreaEstimates")
    if area is not None:
        res = area.find("Resources")
        avail = area.find("AvailableResources")
        if res is not None and avail is not None:
            def _frac(name: str) -> Optional[float]:
                r = res.find(name)
                a = avail.find(name)
                if r is None or a is None:
                    return None
                try:
                    return round(int(r.text) / max(1, int(a.text)), 4)
                except (TypeError, ValueError):
                    return None
            out["util_DSP"] = _frac("DSP")
            out["util_BRAM"] = _frac("BRAM_18K")
            out["util_LUT"] = _frac("LUT")
            out["util_FF"] = _frac("FF")

    # Per-loop info — scan all <Module>/<SummaryOfLoopLatency>/<*>
    module_info = root.find("ModuleInformation")
    if module_info is not None:
        for module in module_info.findall("Module"):
            mname_el = module.find("Name")
            mname = mname_el.text if mname_el is not None else None
            perf_m = module.find("PerformanceEstimates")
            if perf_m is None:
                continue
            soll = perf_m.find("SummaryOfLoopLatency")
            if soll is None:
                continue
            for loop_el in list(soll):
                loop_name = _text(loop_el.find("Name")) or loop_el.tag
                tc        = _int(_text(loop_el.find("TripCount")))
                lat       = _int(_text(loop_el.find("Latency")))
                pii       = _int(_text(loop_el.find("PipelineII")))
                pdepth    = _int(_text(loop_el.find("PipelineDepth")))
                ptype     = _text(loop_el.find("PipelineType"))
                # target_II inferred from PipelineInitiationInterval at module level
                # (csynth.xml doesn't expose explicit target; achieved == final II)
                source_line = _vitis_loop_source_line(loop_name)
                out["per_loop"].append({
                    "vitis_loop_name": loop_name,
                    "module":          mname,
                    "source_line":     source_line,
                    "trip_count":      tc,
                    "target_II":       None,    # filled from log if available
                    "achieved_II":     pii,
                    "latency":         lat,
                    "depth":           pdepth,
                    "pipeline_type":   ptype,
                })

    return out


# ===========================================================================
# 2) vitis_hls.log — warnings, INFO lines, peak memory, last lines
# ===========================================================================

# Warning code patterns we recognise (others fall in "OTHER").
# Map: regex on first line of warning → category enum (see schema).
WARNING_CATEGORISERS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bHLS 200-885\b.*limited memory port",     re.I), "II_VIOLATION_MEMORY_PORT"),
    (re.compile(r"\bHLS 200-880\b|carried dependence",       re.I), "II_VIOLATION_CARRIED_DEP"),
    (re.compile(r"\bHLS 200-885\b",                          re.I), "II_VIOLATION_OTHER"),
    (re.compile(r"\bXFORM 203-503\b",                        re.I), "PARA_IGNORED"),
    (re.compile(r"\bHLS 200-1715\b",                         re.I), "SOURCE_SYNTH_ERROR"),
    (re.compile(r"\bBIND 205-\d+\b.*exceed",                 re.I), "RESOURCE_EXHAUST"),
]

# Regexes for parsing structured info from each warning line.
_RE_WARNING_LINE = re.compile(r"^WARNING:\s*\[([\w\s\-]+)\]\s*(.*)$")
_RE_INFO_LINE    = re.compile(r"^INFO:\s*\[([\w\s\-]+)\]\s*(.*)$")
_RE_ERROR_LINE   = re.compile(r"^ERROR:\s*\[([\w\s\-]+)\]\s*(.*)$")
_RE_PEAK_MEM     = re.compile(r"peak allocated memory:\s*([\d.]+)\s*([MG])B", re.I)
_RE_II_VIOLATION = re.compile(
    # The store variant has an extra ", of variable 'X', src/...:N" between the
    # first paren and "on array". We use a non-greedy ``.*?`` to skip whatever
    # appears between the close-paren and "on array".
    r"II Violation in module '([^']+)'\s*\(loop '([^']+)'\):\s*Unable to schedule '\w+' operation\s*\([^)]*src/[^:]+:(\d+)\).*?on array '([^']+)'.*?II\s*=\s*(\d+)",
    re.I,
)
# NOTE: Vitis emits one II Violation warning *per failed II attempt* (II=1, II=2, ..., until it gives up).
# The number in "(II = N)" is the value Vitis was *trying* — not the final achieved II.
# The TRUE final II comes from the matching `Pipelining result: Final II = X` line, captured separately.
_RE_PIPELINE_RESULT = re.compile(
    r"Pipelining result\s*:\s*Target II\s*=\s*([\w\-]+),?\s*Final II\s*=\s*([\w\-]+),?\s*Depth\s*=\s*([\w\-]+),?\s*loop '([^']+)'",
    re.I,
)
# II-violation common prefix — extracts ONLY the loop. Works for BOTH wordings:
#   memory-port:  "...Unable to schedule '<op>' operation ... on array 'X'"  (full _RE_II_VIOLATION above)
#   carried-dep:  "...Unable to enforce a carried dependence constraint (II=N) between ... on array 'X'"
# _RE_II_VIOLATION only matches the memory-port "Unable to schedule" form → carried-dep needs this fallback.
_RE_II_LOOP  = re.compile(r"II Violation in module '[^']+'\s*\(loop '([^']+)'\)", re.I)
_RE_ON_ARRAY = re.compile(r"on array '([^']+)'", re.I)


def parse_vitis_hls_log(path: str | Path) -> dict:
    """Parse a ``vitis_hls.log``.

    Returns dict shape::

        {
            "warnings": [
                {"code": "HLS 200-885", "category": "II_VIOLATION_MEMORY_PORT",
                 "loop": "VITIS_LOOP_35_4_VITIS_LOOP_39_5", "array": "D",
                 "source_line": 45, "final_II": 40,
                 "msg_short": "Unable to schedule ...", "occurrence": 7}
            ],
            "pipeline_results": [
                {"loop": "VITIS_LOOP_17_1", "target_II": None|int, "final_II": 1, "depth": 186}
            ],
            "peak_memory_mb":   float | None,
            "had_error":        bool,
            "error_codes":      [list of error codes like "HLS 200-1715"],
            "last_log_lines":   [last 20 non-empty lines]   # for TIMEOUT classification
        }
    """
    p = Path(path)
    if not p.is_file():
        return {"warnings": [], "pipeline_results": [], "peak_memory_mb": None,
                "had_error": False, "error_codes": [], "last_log_lines": []}

    text = p.read_text(errors="replace")
    lines = text.splitlines()

    # 1) Warnings — dedupe by (code, loop, array)
    raw_warnings: list[dict] = []
    for line in lines:
        m = _RE_WARNING_LINE.match(line)
        if not m:
            continue
        code = m.group(1).strip()
        msg = m.group(2).strip()
        # Categorise
        category = "OTHER"
        for pat, cat in WARNING_CATEGORISERS:
            if pat.search(line):
                category = cat
                break
        # Parse II violation specifics (if applicable)
        loop = array = None
        source_line = attempted_II = None
        miim = _RE_II_VIOLATION.search(line)
        if miim:
            _, loop, source_line_s, array, attempted_II_s = miim.groups()
            source_line = int(source_line_s)
            attempted_II = int(attempted_II_s)
        elif category.startswith("II_VIOLATION"):   # carried-dep etc.: _RE_II_VIOLATION misses → fallback
            lm = _RE_II_LOOP.search(line)            # extract loop from common "(loop 'X')" prefix
            if lm:
                loop = lm.group(1)
            am = _RE_ON_ARRAY.search(line)
            if am:
                array = am.group(1)
        raw_warnings.append({
            "code": code,
            "category": category,
            "loop": loop,
            "array": array,
            "source_line": source_line,
            "attempted_II": attempted_II,    # NOTE: this is the II Vitis was attempting; not the final.
            "msg_short": msg[:120],
        })

    # Dedupe by (code, loop, array) - keep first occurrence + count + max attempted_II
    dedup: dict[tuple, dict] = {}
    for w in raw_warnings:
        key = (w["code"], w["loop"], w["array"])
        if key not in dedup:
            w_copy = dict(w)
            w_copy["occurrence"] = 1
            w_copy["max_attempted_II"] = w_copy.pop("attempted_II")
            dedup[key] = w_copy
        else:
            dedup[key]["occurrence"] += 1
            if w["attempted_II"] is not None:
                cur = dedup[key]["max_attempted_II"]
                dedup[key]["max_attempted_II"] = max(cur or 0, w["attempted_II"])

    # 2) Pipelining INFO lines
    pipeline_results: list[dict] = []
    for line in lines:
        if "Pipelining result" not in line:
            continue
        m = _RE_PIPELINE_RESULT.search(line)
        if not m:
            continue
        tii_s, fii_s, depth_s, loop = m.groups()
        pipeline_results.append({
            "loop": loop,
            "target_II": None if tii_s.upper() in ("NA", "-") else _int(tii_s),
            "final_II":  _int(fii_s),
            "depth":     _int(depth_s),
        })

    # 3) Peak memory
    peak_mb = None
    for line in lines:
        m = _RE_PEAK_MEM.search(line)
        if m:
            val = float(m.group(1))
            unit = m.group(2).upper()
            if unit == "G":
                val *= 1024.0
            peak_mb = val  # last match wins (overall peak across solution)

    # 4) Errors
    error_codes: list[str] = []
    for line in lines:
        m = _RE_ERROR_LINE.match(line)
        if m:
            error_codes.append(m.group(1).strip())
    had_error = bool(error_codes)

    # 5) Last lines (filtered, for TIMEOUT classification)
    non_empty = [ln for ln in lines if ln.strip()]
    last_log_lines = non_empty[-20:]

    return {
        "warnings": list(dedup.values()),
        "pipeline_results": pipeline_results,
        "peak_memory_mb": peak_mb,
        "had_error": had_error,
        "error_codes": list(dict.fromkeys(error_codes)),  # dedupe preserving order
        "last_log_lines": last_log_lines,
    }


# ===========================================================================
# 3) TIMEOUT-specific: which sub-module did Vitis die on, and which finished
# ===========================================================================

_RE_SCHED_START = re.compile(r"\[SCHED 204-11\] Starting scheduling")
_RE_SCHED_DONE  = re.compile(r"\[SCHED 204-11\] Finished scheduling")
_RE_IMPLEMENT_MODULE = re.compile(r"-- Implementing module '([^']+)'")
_RE_BIND_DONE   = re.compile(r"\[BIND 205-100\] Finished micro-architecture")


def find_timeout_died_module(log_text: str) -> Optional[str]:
    """For a TIMEOUT run, identify the module Vitis was working on when killed.

    Returns the last "-- Implementing module 'X'" name that did NOT see a
    matching "Finished Binding" line.
    """
    last_starting = None
    finished_count = 0
    started_count = 0
    for line in log_text.splitlines():
        m = _RE_IMPLEMENT_MODULE.search(line)
        if m:
            last_starting = m.group(1)
            started_count += 1
        if _RE_BIND_DONE.search(line):
            finished_count += 1
    if last_starting is None:
        return None
    # If started_count > finished_count, the last `last_starting` is the one
    # that didn't finish (Vitis was killed mid-way).
    if started_count > finished_count:
        return last_starting
    return None


def find_completed_modules(design_dir: str | Path) -> list[dict]:
    """For a TIMEOUT run, list sub-modules that completed.

    Each sub-module has its own ``<top>_Pipeline_<LOOP>.verbose.sched.rpt.xml``
    file in ``.autopilot/db/``. Existence of this file = scheduling finished
    for that sub-module.
    """
    ddir = Path(design_dir)
    db_dir = ddir / "project" / "solution1" / ".autopilot" / "db"
    if not db_dir.is_dir():
        return []

    completed = []
    for xml_path in sorted(db_dir.glob("*.verbose.sched.rpt.xml")):
        name = xml_path.stem.replace(".verbose.sched.rpt", "")
        # Skip the top-level (e.g. "kernel_3mm.verbose.sched.rpt") - those are the WHOLE design
        # and only appear if the whole design completed. The sub-modules are like
        # "kernel_3mm_Pipeline_VITIS_LOOP_17_1.verbose.sched.rpt".
        if "_Pipeline_" not in name:
            continue
        # Try to read its <PipelineInitiationInterval>
        try:
            tree = ET.parse(xml_path)
            iir = tree.find(".//PipelineInitiationInterval")
            depth = tree.find(".//PipelineDepth")
            completed.append({
                "module": name,
                "final_II": _int(iir.text) if iir is not None else None,
                "depth":    _int(depth.text) if depth is not None else None,
            })
        except Exception:
            completed.append({"module": name, "final_II": None, "depth": None})
    return completed


# ===========================================================================
# Helpers
# ===========================================================================

_RE_VITIS_LOOP_LINE = re.compile(r"VITIS_LOOP_(\d+)_\d+")


def _vitis_loop_source_line(loop_name: str) -> Optional[int]:
    """For a ``VITIS_LOOP_<line>_<n>`` name, return the source line int.

    For source-labelled names (e.g. ``stencil_label1``), returns None.
    For flattened ``VITIS_LOOP_<a>_<x>_VITIS_LOOP_<b>_<y>``, returns the
    OUTER (first) loop's line ``<a>``.
    """
    if not loop_name:
        return None
    m = _RE_VITIS_LOOP_LINE.search(loop_name)
    return int(m.group(1)) if m else None


def _text(el: Optional[ET.Element]) -> Optional[str]:
    if el is None or el.text is None:
        return None
    s = el.text.strip()
    return s if s else None


def _int(s: Optional[str]) -> Optional[int]:
    if s is None:
        return None
    try:
        return int(s)
    except (TypeError, ValueError):
        return None
