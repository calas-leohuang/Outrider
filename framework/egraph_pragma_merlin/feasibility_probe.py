#!/usr/bin/env python3
"""feasibility_probe.py — Offline verification probe for the R0 board-capacity feasibility forbid (read-only / pure computation).

Purpose: before wiring the feasibility forbid into R0, use the real xcu200 resources + the
kernel source loop nesting to verify:
  (1) whether each kernel's "insane design" (all PARA at max) gets pruned;
  (2) whether known-feasible high-parallelism designs get falsely killed.

Resource grounding (xcu200 / VU9P, from Vitis csynth reports, = datasheet physical quantities):
    DSP=6840   LUT=1,182,240   BRAM_18K=4,320   FF=2,364,480   URAM=960

Structural resource estimate (no synthesis / no GNN queries):
  - Treat a loop with PARALLEL=F as replicating its body F times; nested unrolls multiply,
    sibling nests take the max (HLS can share resources between sequential loops -> max rather
    than sum, guaranteeing a resource **lower bound**).
  - est_copies(nest) = prod(unroll of each loop on that nest path)
  - Criterion (lower bound -> only prunes what "definitely cannot fit", never kills feasible designs):
      Tier-A (operator-agnostic, LUT physical cap):    max_nest_copies            > LUT_CAP
      Tier-B (multiply-heavy kernels, DSP cap):        max_nest_copies x mults_in -> > DSP_CAP
    Either trigger -> forbid.

NO HARP GT / NO answers from any other run. Only the xcu200 datasheet + kernel .c source + our own ds_config.
"""
from __future__ import annotations
import json, os, re, sys
from pathlib import Path

# ---- xcu200 real available resources (datasheet / csynth) ----
DSP_CAP, LUT_CAP = 6840, 1_182_240
BRAM18K_CAP, FF_CAP, URAM_CAP = 4320, 2_364_480, 960

ROOT = Path(os.environ.get("OUTRIDER_WORKSPACE", Path(__file__).resolve().parents[3]))
KERNELS = ["3mm","gemver","covariance","adi","mvt","correlation","fdtd-2d-large",
           "fdtd-2d","gemver-medium","2mm","jacobi-2d","mvt-medium","symm-opt",
           "gemm-p-large","symm-opt-medium","gemm-p","syrk","syr2k","stencil","jacobi-1d"]

def find_src(k):
    for p in (f"generated_graphs/poly/{k}/{k}.c",
              f"generated_graphs/machsuite/stencil_stencil2d/stencil_stencil2d.c" if k=="stencil" else None):
        if p and (ROOT/"HARP/dse_database"/p).is_file():
            return ROOT/"HARP/dse_database"/p
    import glob
    h = glob.glob(str(ROOT/f"HARP/dse_database/**/{k}/{k}.c"), recursive=True)
    return Path(h[0]) if h else None

def find_cfg(k):
    for d in ("poly/config","machsuite/config"):
        p = ROOT/"HARP/dse_database"/d/f"{k}_ds_config.json"
        if p.is_file(): return p
    return None

# ---------------------------------------------------------------------------
# 1) Parse the loop nest tree:  returns leaves = [ {path:[Lk...], trips:[...], mults:int} ]
# ---------------------------------------------------------------------------
# Recognize all pragma types PARA/PIPE/TILE (otherwise PIPE-only loops like covariance L5 /
# stencil L2 are missed) + (\w+) captures compound labels (fdtd-2d/correlation L0_1_0/L7_0; the
# old (\d+) truncated them to L0 -> wrong nest structure).
LABEL_RE = re.compile(r"__(?:PARA|PIPE|TILE)__L(\w+)")
FOR_RE  = re.compile(r"\bfor\s*\(")
# trip count: upper bound of the for condition. Ascending <N/<=N takes N (N may be arithmetic,
# 60-2); descending for(V=INIT;V>=LO;V--) takes INIT (adi).
# Variable/macro bounds (i<n) or triangular (j=i) -> None (handled by the caller).
_NUM = r"(\d+(?:\s*[+\-*]\s*\d+)*)"   # number or simple two-term arithmetic (60-2)

def _eval_int(expr: str):
    expr = expr.replace(" ", "")
    if expr.isdigit():
        return int(expr)
    m = re.fullmatch(r"(\d+)([+\-*])(\d+)", expr)
    if m:
        a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
        return {"+": a + b, "-": a - b, "*": a * b}[op]
    return None

def _loop_trip(s: str):
    m = re.search(r"<\s*=?\s*" + _NUM, s)                       # ascending: < N / <= N
    if m:
        v = _eval_int(m.group(1))
        if v is not None:
            return v
    if re.search(r">\s*=?", s):                                 # descending: take init (must not match the = of >=)
        mi = re.search(r"(?<![<>=!])=\s*" + _NUM + r"\s*;", s)
        if mi:
            v = _eval_int(mi.group(1))
            if v is not None:
                return v
    return None

def count_mults(body: str) -> int:
    """Heuristically count binary multiplications '*' in the body (excluding /* */ comments and pointer declarations)."""
    b = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    b = re.sub(r"//[^\n]*", "", b)
    # only count '*' that appears in an expression (identifier/number/]/) on both sides)
    n = 0
    for m in re.finditer(r"[\w\]\)]\s*\*\s*[\w\(]", b):
        n += 1
    return n

def parse_nests(src: Path, include_unlabeled: bool = False):
    """include_unlabeled=False (default): path only contains loops with a __PARA__ label (used by
    max_nest_copies/DSP -- unlabeled loops have PARA=1 and do not affect the product).
    include_unlabeled=True: include **all** nested loops (incl. unlabeled triangular/intermediate
    loops), for the eff_parallel/timeout axis -- otherwise triangular kernels
    (covariance/correlation) miss a whole dimension and stencil misses the 3x3 window."""
    text = src.read_text(errors="ignore")
    lines = text.splitlines(keepends=True)
    # Character-level brace scan, recording each for's { } range + label + trip
    # Simplified: line-level state machine maintaining an open-loop stack (label, trip, brace_depth_at_body_open)
    pending_label = None
    pending_trip = None
    depth = 0
    stack = []          # [(label, trip, body_open_depth, start_char_idx)]
    leaves = []
    have_child = {}     # id(frame)->bool
    full = "".join(lines)
    i = 0
    # character scanning is more robust
    n = len(full)
    # pre-locate each __PARA__Lk
    # state: char by char, track { } ; on 'for(' record it, the next '{' starts the body
    awaiting_brace = None   # (label, trip) waiting for its '{'
    pos = 0
    # scan line by line to capture the pragma label and the for upper bound
    char_idx = 0
    pending = None  # (label, trip)
    open_frames = []
    leaf_records = []
    for ln in lines:
        # pragma label
        mlab = LABEL_RE.search(ln)
        if mlab:
            pending_label = f"L{mlab.group(1)}"
        # for loop?
        if FOR_RE.search(ln):
            trip = _loop_trip(ln)
            pending = (pending_label, trip)
            pending_label = None
        # process braces char by char in this line
        for ch in ln:
            if ch == '{':
                if pending is not None:
                    frame = {"label": pending[0], "trip": pending[1],
                             "depth": depth, "start": char_idx+1, "children": 0}
                    open_frames.append(frame)
                    if len(open_frames) >= 2:
                        open_frames[-2]["children"] += 1
                    pending = None
                depth += 1
            elif ch == '}':
                depth -= 1
                if open_frames and depth == open_frames[-1]["depth"]:
                    fr = open_frames.pop()
                    if fr["children"] == 0:   # leaf for-loop (innermost; label may be None)
                        body = full[fr["start"]:char_idx]
                        if include_unlabeled:
                            # include all loops; unlabeled loops get sentinel label _U<depth> (never collides with real L*),
                            # point.get takes defaults (PARA=1, PIPE=off): never triggers pipeline itself, but unrolls by trip under a pipelined ancestor
                            chain = open_frames + [fr]
                            path  = [f["label"] or f"_U{f['depth']}" for f in chain]
                            trips = [f["trip"] for f in chain]
                        else:
                            anc = [f for f in open_frames if f["label"]]
                            # unlabeled innermost loop: attribute the nest to the deepest ancestor that has a PARA label
                            path  = [f["label"] for f in anc] + ([fr["label"]] if fr["label"] else [])
                            trips = [f["trip"]  for f in anc] + ([fr["trip"]]  if fr["label"] else [])
                        if path:
                            leaf_records.append({"path": path, "trips": trips,
                                                 "mults": max(1, count_mults(body))})
            char_idx += 1
    return leaf_records

# ---------------------------------------------------------------------------
# 2) ds_config -> max legal unroll for each __PARA__Lk
# ---------------------------------------------------------------------------
def para_max_options(cfg: Path):
    d = json.loads(cfg.read_text())
    defs = d.get("design-space.definition", d)
    out = {}
    for name, spec in defs.items():
        if not name.startswith("__PARA__"): continue
        expr = spec.get("options","[]")
        nums = [int(x) for x in re.findall(r"\d+", re.sub(r"<=?\s*\d+","",expr))]
        # take the maximum of the literal list as max unroll (= full unroll ~ trip count)
        out[name.replace("__PARA__","")] = max(nums) if nums else 1
    return out

# ---------------------------------------------------------------------------
# 3) Estimate + criterion
# ---------------------------------------------------------------------------
def est_for_design(leaves, para_unroll: dict):
    """para_unroll: {Lk: factor}. Returns (max_nest_copies, est_dsp, per-nest details)."""
    best_copies = 0; best_dsp = 0; detail = []
    for lf in leaves:
        prod = 1
        for L in lf["path"]:
            prod *= int(para_unroll.get(L, 1))
        dsp = prod * lf["mults"]
        detail.append((lf["path"], prod, lf["mults"], dsp))
        best_copies = max(best_copies, prod)
        best_dsp = max(best_dsp, dsp)
    return best_copies, best_dsp, detail

def verdict(max_copies, max_dsp):
    if max_copies > LUT_CAP:  return True, f"Tier-A copies {max_copies:,} > LUT {LUT_CAP:,}"
    if max_dsp   > DSP_CAP:   return True, f"Tier-B DSP {max_dsp:,} > DSP {DSP_CAP:,}"
    return False, f"OK (copies {max_copies:,}, dsp {max_dsp:,})"

def main():
    print(f"xcu200: DSP={DSP_CAP:,}  LUT={LUT_CAP:,}\n")
    rows = []
    for k in KERNELS:
        src, cfg = find_src(k), find_cfg(k)
        if not src or not cfg:
            print(f"{k:16} [MISS src/cfg]"); continue
        leaves = parse_nests(src)
        pmax = para_max_options(cfg)
        # monster design = all PARA = max
        monster = {L: pmax.get(L,1) for L in pmax}
        mc, md, det = est_for_design(leaves, monster)
        forb, why = verdict(mc, md)
        # baseline = all PARA = 1
        bc, bd, _ = est_for_design(leaves, {L:1 for L in pmax})
        rows.append((k, len(leaves), mc, md, forb, bc, bd, why, det, pmax))
        print(f"{k:16} leaves={len(leaves)}  monster: max_copies={mc:>12,}  max_dsp={md:>13,}  "
              f"forbid={'YES' if forb else 'no ':3}  | baseline copies={bc}")
    # detailed nest structure (for adi / 3mm / gemver / covariance)
    print("\n=== nest structure (key kernels) ===")
    for k, nleaf, mc, md, forb, bc, bd, why, det, pmax in rows:
        if k in ("3mm","adi","gemver","covariance","2mm","correlation"):
            print(f"\n{k}  (PARA max options: {pmax})")
            for path, prod, mult, dsp in det:
                print(f"    nest {'->'.join(path):28} prod(trips)*mult={prod:>10,}*{mult} = {dsp:,} DSP")
    return rows

if __name__ == "__main__":
    main()
