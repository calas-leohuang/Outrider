"""roofline.py — Roofline **compute floor**, zero-leakage (kernel source + xcu200 datasheet only, no torch).

Floor (Williams CACM'09 inverted into a minimum cycle count; FPGA variant Zhang FPGA'15 DSP compute peak):
    T_floor_cycles = total DSP-work / DSP_CAP ;  total DSP-work = sum_leaf (prod trips) x (n_mult x DSP_mult + n_add x DSP_add)
Per-op DSP cost (DSP48E2): double(11,3) float(3,2) int(3,0 = adds go to LUT).

Properties:
  - **Lower bound** (assumes 100% DSP occupancy / II=1 / no fill): real HLS cannot reach it -> loose.
  - **One-sided**: best close to floor => provably near-optimal; best far from floor => undecided
    (there is room OR the floor is unreachable).
  - **reuse = totMAC / data elements** classifies compute- vs memory-bound: reuse>=8 -> compute-bound,
    floor is **trustworthy**; reuse<8 -> memory-bound, the true binding is BRAM ports (not modeled here)
    -> compute floor is **loose**, best/floor **inflated**.

Division of labor with feasibility.py: feasibility = physical feasibility / resource forbid (DSP_CAP hard
prune); roofline = distance from the physical limit (R1 priority / trust / freeze gate). Both zero-leakage
(source + datasheet, never touches HARP or any other arm's results).

NOT an estimator: it gives a **floor** (no design can go below it), it does not predict the cycles of a
specific design.
"""
from __future__ import annotations
import re
from functools import lru_cache
from pathlib import Path

from .feasibility_probe import find_src, DSP_CAP, _loop_trip

# Per-op DSP cost (xcu200 / DSP48E2): double is the most expensive, int adds go to LUT (0 DSP)
DSP_COST = {"double": (11, 3), "float": (3, 2), "int": (3, 0)}   # (mult, add)

FOR_RE  = re.compile(r"\bfor\s*\(")
BOUND_RE = re.compile(r"[<]=?\s*(\d+)")
INIT_RE  = re.compile(r"\bfor\s*\(\s*\w+\s*=\s*([A-Za-z0-9_]+)")   # init RHS: number = normal, variable = triangular


_MATHFN_RE = re.compile(r"\b(?:sqrt|pow|exp|log|fabs|sin|cos|tan)\s*\(")  # library functions = DSP / multi-cycle, counted as mult-class

def count_flops(body: str) -> tuple[int, int]:
    """Count (mult-class, add/sub) after stripping [] index arithmetic, so address arithmetic like
    i-1/j+1 is not counted as FLOPs. Mult-class = '*' + '/' (division, adi) + math library
    functions (sqrt/pow/exp..., correlation's pow)."""
    b = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    b = re.sub(r"//[^\n]*", "", b)
    b = re.sub(r"\[[^\]]*\]", "", b)            # drop [i] [j-1] [k+1] -> only data arithmetic remains
    b = b.replace("++", "").replace("--", "")
    n_mult = b.count("*") + b.count("/") + len(_MATHFN_RE.findall(b))
    return n_mult, b.count("+") + b.count("-")


def _parse_with_body(src: Path):
    """Parse nesting: include **all** loops (incl. unlabeled triangular/intermediate loops) +
    triangular detection + return the leaf body. Same root as feasibility_probe.parse_nests, but
    additionally: (a) triangular loops get effective trip x0.5 (average iterations), (b) carries the body."""
    lines = src.read_text(errors="ignore").splitlines(keepends=True)
    full = "".join(lines)
    pending = None
    depth = 0
    open_frames = []
    out = []
    char_idx = 0
    for ln in lines:
        if FOR_RE.search(ln):
            trip = _loop_trip(ln)
            mi = INIT_RE.search(ln)
            tri = bool(mi) and not mi.group(1).isdigit()
            pending = (trip, tri)
        for ch in ln:
            if ch == '{':
                if pending is not None:
                    open_frames.append({"trip": pending[0], "tri": pending[1],
                                        "depth": depth, "start": char_idx + 1, "children": 0})
                    if len(open_frames) >= 2:
                        open_frames[-2]["children"] += 1
                    pending = None
                depth += 1
            elif ch == '}':
                depth -= 1
                if open_frames and depth == open_frames[-1]["depth"]:
                    fr = open_frames.pop()
                    if fr["children"] == 0:
                        body = full[fr["start"]:char_idx]
                        chain = open_frames + [fr]
                        trips = [f["trip"] for f in chain]
                        if any(t is None for t in trips):
                            eff = None
                        else:
                            eff = 1.0
                            for f in chain:
                                eff *= f["trip"] * (0.5 if f["tri"] else 1.0)
                        out.append({"trips": trips, "eff_iters": eff, "body": body})
            char_idx += 1
    return out


def _signature(kernel: str) -> str:
    src = find_src(kernel)
    if not src:
        return ""
    text = src.read_text(errors="ignore")
    m = re.search(r"void\s+\w+\s*\(([^)]*)\)", text, re.S)   # any function name (poly=kernel_*, machsuite=stencil)
    return m.group(1) if m else text[:2000]


def kernel_dtype(kernel: str) -> str:
    sig = _signature(kernel)
    if "double" in sig:
        return "double"
    if "float" in sig:
        return "float"
    return "int"


def data_elements(kernel: str) -> int:
    """Array declarations in the function signature -> total data elements (on-chip data footprint), used for compute/memory classification."""
    sig = _signature(kernel)
    tot = 0
    for decl in re.finditer(r"(double|float|int)\s+\w+\s*((?:\[\d+\])+)", sig):
        dims = [int(x) for x in re.findall(r"\[(\d+)\]", decl.group(2))]
        p = 1
        for d in dims:
            p *= d
        tot += p
    return tot


@lru_cache(maxsize=None)
def ops_per_iter(kernel: str) -> int:
    """Arithmetic op count (mult+add) of the heaviest leaf body. Used for synthesis IR complexity
    = eff_parallel x ops_per_iter (= node count of the unrolled schedule graph, roughly what blows
    up Vitis memory). See the calibration method for feasibility.IR_MAX."""
    src = find_src(kernel)
    if not src:
        return 1
    return max([1] + [sum(count_flops(lf["body"])) for lf in _parse_with_body(src)])


def total_work(kernel: str):
    """(n_leaves, total_mult, total_add) -- sum_leaf (prod effective trips) x (mult, add). None if no source."""
    src = find_src(kernel)
    if not src:
        return None
    tm = ta = 0
    n = 0
    for lf in _parse_with_body(src):
        n += 1
        eff = lf["eff_iters"]
        if eff is None:
            continue
        nm, na = count_flops(lf["body"])
        tm += eff * nm
        ta += eff * na
    return n, int(tm), int(ta)


@lru_cache(maxsize=None)
def floor_info(kernel: str):
    """Return {floor(cycles), dtype, total_mult, total_add, reuse, bound} in one call. None if no source."""
    tw = total_work(kernel)
    if not tw:
        return None
    n, tm, ta = tw
    dt = kernel_dtype(kernel)
    mult, add = DSP_COST[dt]
    floor = (tm * mult + ta * add) / DSP_CAP
    data = data_elements(kernel)
    reuse = (tm / data) if data else 0.0
    return {"floor": floor, "dtype": dt, "total_mult": tm, "total_add": ta,
            "reuse": round(reuse, 1), "bound": "compute" if reuse >= 8 else "memory"}


def compute_floor(kernel: str):
    fi = floor_info(kernel)
    return fi["floor"] if fi else None


def headroom(kernel: str, best_cycles: float):
    """best/floor = how many times R0's best is above the physical limit = upper bound on remaining room. None if data is missing."""
    fi = floor_info(kernel)
    if not fi or not best_cycles or not fi["floor"]:
        return None
    return best_cycles / fi["floor"]
