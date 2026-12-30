#!/usr/bin/env python3
"""ACCEL → HLS pragma translator — Merlin-equivalent source rewrites.

Beyond simply re-locating pragmas inside loop bodies, it performs the two
source-level rewrites that Merlin Compiler does automatically and without
which Vitis HLS produces wildly under-performing RTL:

  Pass A: TILE strip-mining
    #pragma ACCEL TILE FACTOR=T              for (i_tile = 0; i_tile < N; i_tile += T)
    for (i = 0; i < N; i++) { body; }   →     for (i = i_tile; i < i_tile + T && i < N; i++)
                                                { body; }

  Pass B: ARRAY_PARTITION auto-emit
    For every PARALLEL FACTOR=N (>1) on a loop variable v, scan the loop
    body for array accesses A[...][v][...] and emit at the function entry:

        #pragma HLS array_partition variable=A cyclic factor=N dim=<idx>

    (Vitis uses 1-indexed dims; we map source dim k → HLS dim k+1.)

  Pass C: PIPELINE / UNROLL placement
    #pragma ACCEL PIPELINE flatten   →   #pragma HLS pipeline II=1   (in body)
    #pragma ACCEL PIPELINE           →   #pragma HLS pipeline        (in body)
    #pragma ACCEL PIPELINE off       →   (drop)
    #pragma ACCEL PARALLEL FACTOR=N  →   #pragma HLS unroll factor=N (in body)

  Also: drops `#pragma ACCEL kernel`, `#pragma ACCEL TILE FACTOR=1`,
  `#pragma ACCEL PARALLEL FACTOR=1`, `reduction=<var>` clauses (Vitis can
  detect simple reductions on its own).

Approach is regex + brace-matching (no pycparser). HARP polybench kernels
are uniform (`for (v = LO; v < HI; ++v)` form, constant or simple bounds,
arrays are function args with explicit shape) and this lightweight pass
handles all of them. Logs warnings for any pattern it doesn't recognise.

Import: `from accel_to_hls import translate as accel_to_hls_translate`.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# ============================================================================
# Optional partition factor cap  (default OFF — Merlin-equivalent behaviour)
# ============================================================================
# Default: PARTITION_CAP=0 (disabled). The translator emits `cyclic factor=N`
# matching the unroll factor exactly, which is what Merlin Compiler does and
# what HARP's published GT db reflects.
#
# When PARTITION_CAP is set to a positive int via the env var, we cap large
# partition factors (>cap) to that value, optionally switching from `cyclic`
# to `block` for very large unrolls. This is a *diagnostic* / *experimental*
# knob — using it changes the implementation semantics and the resulting
# cycles will not be directly comparable with HARP's GT.
#
# Use cases for enabling cap:
#   1. To confirm that a previously-timed-out design CAN converge in HLS at all
#   2. To compare "uncapped vs capped" cycles for a small set of designs
# DSE-level filtering (e.g., LLM forbid rules) is the *correct* place to
# avoid hopeless designs in production runs.
try:
    SAFE_PARTITION_CAP = int(os.environ.get("PARTITION_CAP", "0"))
except ValueError:
    SAFE_PARTITION_CAP = 0


def _safe_partition_strategy(para_factor: int) -> Tuple[str, int]:
    """Pick (mode, factor) for `array_partition` given the desired unroll factor.

    Default behaviour (cap=0): Merlin-equivalent — always emit
    ("cyclic", para_factor), no implementation tampering.

    With cap > 0 (experimental), apply the capping policy:
        * para ≤ cap        → ("cyclic", para)        — perfect II=1 match
        * cap < para ≤ 4×cap → ("cyclic", cap)         — capped; II = ⌈para/cap⌉
        * para > 4×cap      → ("block",  cap)         — cheaper for huge unrolls
    """
    cap = SAFE_PARTITION_CAP
    if cap <= 0:
        return ("cyclic", para_factor)
    if para_factor <= cap:
        return ("cyclic", para_factor)
    if para_factor <= 4 * cap:
        return ("cyclic", cap)
    return ("block", cap)


# ============================================================================
# Merlin Compiler partition policy  (ported from the real merlin-compiler:
#   trunk/source-opt/tools/memory_partition/{memory_partition.cpp,parallel_analysis.cpp})
# ============================================================================
# The original homegrown rule — `cyclic factor=<unroll>` on every accessed dim —
# is FAR more aggressive than the real Merlin Compiler and is what caused the
# bank-explosion timeouts (when inner-loop parallelism is high). Merlin instead:
#   1. caps every factor at XilinxThresh = 1024            (memory_partition.h:56)
#   2. dual_port_adjust: a BRAM has 2 ports, so ~half the banks suffice — halve the
#      factor (ceil) and align UP to a power of two if that is still < the original;
#      applied UNLESS a genuinely multi-dimensional array has >1 dim partitioned
#      (memory_partition.cpp:715, condition cache_var_dim>1 && size>1 → skip)
# Porting these makes the translator faithful to Merlin (and to HARP's GT, which
# Merlin produced) instead of a crude over-approximation.
# Toggle OFF with MERLIN_PARTITION=0 to recover the old uncapped behaviour (A/B test).
XILINX_THRESH = 1024  # merlin: #define XilinxThresh 1024
_MERLIN_PARTITION = os.environ.get("MERLIN_PARTITION", "1") != "0"

# Size-aware gate (the actual timeout fix). Empirically, for small/medium polybench
# arrays an EXPLICIT cyclic array_partition makes Vitis choke (30min timeout), while
# emitting NO partition lets Vitis auto-partition them (to registers, BRAM=0) — same or
# better QoR AND ~55s synth (parallelizing the inner loop usually gives better QoR and faster synth; e.g. covariance@100
# → 40521). So only emit an explicit partition for arrays Vitis can NOT auto-handle
# (element count > PARTITION_MIN_ELEMS); smaller arrays are left for Vitis to partition.
# Mirrors Merlin's own dim-size / heuristic-threshold gating in partition_factor_anal.
# 16384 covers every current kernel's arrays (max gemver A[120][120]=14400) → effectively
# no explicit partition here, while still partitioning genuinely huge future arrays.
PARTITION_MIN_ELEMS = int(os.environ.get("PARTITION_MIN_ELEMS", "16384"))


def _array_elems(dim_strs: List[str]) -> Optional[int]:
    """Total element count from declared dim sizes; None if any dim is non-constant
    (pointer / variable) — treated as large (→ partition) to be safe."""
    n = 1
    for d in dim_strs:
        try:
            n *= int(d)
        except (TypeError, ValueError):
            return None
    return n


def _is_po2(n: int) -> bool:
    return n >= 1 and (n & (n - 1)) == 0


def _dual_port_factor(factor: int) -> int:
    """Merlin dual_port_adjust (memory_partition.cpp:715-745): a dual-port BRAM serves
    2 accesses/cycle, so ~half the banks suffice. Halve (ceil), then round UP to the
    next power of two if that is still smaller than the original factor.
    e.g. 60->32, 80->64, 50->32, 100->64, 120->64."""
    if factor < 2:
        return factor
    local = factor // 2 + (factor % 2)          # ceil(factor / 2)
    po2 = local
    while not _is_po2(po2):
        po2 += 1
    if po2 < factor:
        local = po2
    return local


def _merlin_partition(arr_dims: int, dim_factors: Dict[int, int]) -> Dict[int, Tuple[str, int]]:
    """Apply Merlin's memory_partition policy to ONE array's {dim: raw_unroll_factor}:
      - cap each factor at XilinxThresh (1024)
      - dual_port_adjust the factor, SKIPPING the halve only when this is a genuinely multi-dim array
        AND more than one dim is partitioned (Merlin's cache_var_dim>1 && local_partitions.size()>1 guard)."""
    capped = {d: min(f, XILINX_THRESH) for d, f in dim_factors.items()}
    skip_dual = (arr_dims > 1 and len(capped) > 1)   # Merlin: multi-dim & multi-partition → no halve
    out: Dict[int, Tuple[str, int]] = {}
    for d, f in capped.items():
        out[d] = ("cyclic", f if skip_dual else _dual_port_factor(f))
    return out


# ============================================================================
# Regex bank
# ============================================================================

# Matches a #pragma ACCEL line and captures the directive + rest.
ACCEL_PRAGMA_RE = re.compile(
    r"^[ \t]*#[ \t]*pragma[ \t]+ACCEL[ \t]+(?P<directive>\w+)(?P<rest>[^\n]*)$",
    re.MULTILINE,
)

# A 'for' loop header (single-line form, which is what HARP uses):
#   for (var = LO; var < HI; var++) {            (HARP polybench style)
#   for (int var = LO; var < HI; var++) {        (C99 inline decl, emitted by Pass A)
# We also accept '++var' and 'var += N' as the step.
FOR_HEADER_RE = re.compile(
    r"^[ \t]*for[ \t]*\([ \t]*"
    r"(?:int[ \t]+)?"                                                       # NEW: optional 'int '
    r"(?P<var>\w+)[ \t]*=[ \t]*(?P<lo>[^;]+?)[ \t]*;[ \t]*"
    # [FORGE-CoGNN] Support '<=' (inclusive) bounds. The original regex only accepted '<'; for
    #   `t <= 39` it captured the bound as "= 39", and the tile transform then emitted `< {hi}`
    #   giving `t_tile < = 39` — invalid C, compile failure (NO_REPORT).
    #   Affected kernels: adi/heat-3d/seidel-2d/gemm-blocked (all 12 NO_REPORTs measured in R0 came from this).
    #   Note: adi in the original line (synthesis_loop) also has <= loops → the same latent bug exists there.
    r"(?P=var)[ \t]*<(?P<le>=)?[ \t]*(?P<hi>[^;=][^;]*?)[ \t]*;[ \t]*"
    r"(?:\+\+(?P=var)|(?P=var)[ \t]*\+\+|(?P=var)[ \t]*\+=[ \t]*\d+)[ \t]*\)",
    re.MULTILINE,
)

# Function definition (we use it to locate function entry for ARRAY_PARTITION emit
# and to extract array argument shapes).
# Captures up to the body's opening brace.
FUNC_DEF_RE = re.compile(
    r"^[ \t]*(?:[a-zA-Z_][a-zA-Z_0-9]*[ \t\*]+)+"   # return type modifiers
    r"(?P<name>kernel_\w+)[ \t]*\("                   # match only kernel_* (HARP polybench). Deliberately NOT matching the
                                                     # bare-named machsuite stencil function: the R0 controlled test (2026-06-19)
                                                     # showed that adding array_partition(cyclic-4) to stencil made parallel
                                                     # designs fail synthesis (sliding-window access + cyclic bank conflicts →
                                                     # no schedulable pipeline); without it Merlin's auto inference is better
                                                     # (without partition: 3×2=6730 / 7×4=5245 fine). The audit claim "missing
                                                     # partition → single-bank slowdown" was refuted. See memory pg-forge generation-fix.
    r"(?P<args>[^)]*)\)[ \t]*\n?[ \t]*\{",            # args, then '{'
    re.MULTILINE,
)

# Function arg of array form: e.g.  "double A[40][60]"  or  "int A[120]"
ARG_ARRAY_RE = re.compile(
    r"\b(?:const[ \t]+)?(?P<type>[a-zA-Z_][a-zA-Z_0-9]*)[ \t\*]+(?P<name>[a-zA-Z_]\w*)"
    r"(?P<dims>(?:[ \t]*\[[^\]]+\])+)"
)

# Array access:  A[expr]  /  A[expr1][expr2]  ...
# We use a permissive matcher that finds an identifier immediately followed by [...].
ARR_ACCESS_RE = re.compile(
    r"\b([A-Za-z_]\w*)((?:\[[^\[\]]*\])+)"
)


# ============================================================================
# Brace matching + simple comment-aware scanner
# ============================================================================

def find_matching_brace(text: str, open_idx: int) -> int:
    """Given index of '{', return index of the matching '}'.

    Comment- and string-literal aware (so we don't get fooled by '{' inside
    comments or strings).
    """
    if text[open_idx] != "{":
        raise ValueError(f"text[{open_idx}] is {text[open_idx]!r}, not '{{'")
    depth = 0
    i = open_idx
    n = len(text)
    in_str = in_chr = in_lc = in_bc = False
    while i < n:
        c = text[i]
        c2 = text[i:i+2]
        if in_lc:
            if c == "\n":
                in_lc = False
            i += 1
            continue
        if in_bc:
            if c2 == "*/":
                in_bc = False
                i += 2
                continue
            i += 1
            continue
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if in_chr:
            if c == "\\":
                i += 2
                continue
            if c == "'":
                in_chr = False
            i += 1
            continue
        if c2 == "//":
            in_lc = True
            i += 2
            continue
        if c2 == "/*":
            in_bc = True
            i += 2
            continue
        if c == '"':
            in_str = True
            i += 1
            continue
        if c == "'":
            in_chr = True
            i += 1
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError(f"Unmatched '{{' starting at {open_idx}")


# ============================================================================
# Loop info data class
# ============================================================================

@dataclass
class LoopInfo:
    """Information about one for-loop and the ACCEL pragmas attached to it."""
    var: str                         # loop variable
    lower: str                       # lower bound expression (string)
    upper: str                       # upper bound expression (string)
    header_start: int                # source index of 'for' keyword
    header_end: int                  # source index just after ')'
    body_open: int                   # index of '{'
    body_close: int                  # index of matching '}'
    pragma_block_start: int          # source index of FIRST attached ACCEL pragma line
    # Attached intent (parsed from ACCEL pragmas)
    pipe_mode: Optional[str] = None  # 'flatten' / 'off' / '' (empty = NA) / None (unset)
    para_factor: int = 1
    para_reduction: Optional[str] = None
    tile_factor: int = 1
    inclusive: bool = False          # True ⇔ bound is '<=' (inclusive); tile codegen must use the same comparator


# ============================================================================
# Parse all ACCEL pragmas + loops in source
# ============================================================================

def _parse_loops_with_pragmas(text: str) -> List[LoopInfo]:
    """Walk the source, pair each `for(...)` with the ACCEL pragmas immediately
    above it, and return a list of LoopInfo objects.

    'Immediately above' = the contiguous run of #pragma ACCEL lines directly
    preceding the `for` (with optional blank lines between them)."""
    loops: List[LoopInfo] = []

    # Find all `for(...)` headers and remember their position
    for m in FOR_HEADER_RE.finditer(text):
        for_start = m.start()
        # Find the '{' that opens the body — should be on the same line or next non-blank line
        # Look forward from end of match for first '{' (skipping whitespace and comments)
        i = m.end()
        n = len(text)
        # Skip whitespace/comments to find body brace
        while i < n:
            if text[i:i+2] == "//":
                # skip line
                nl = text.find("\n", i)
                if nl < 0:
                    i = n
                    break
                i = nl + 1
                continue
            if text[i:i+2] == "/*":
                end = text.find("*/", i)
                if end < 0:
                    i = n
                    break
                i = end + 2
                continue
            if text[i] in " \t\n\r":
                i += 1
                continue
            break
        if i >= n or text[i] != "{":
            sys.stderr.write(
                f"[accel_to_hls] WARN: cannot find '{{' after for at offset {for_start}; skipping.\n"
            )
            continue
        body_open = i
        try:
            body_close = find_matching_brace(text, body_open)
        except ValueError as e:
            sys.stderr.write(f"[accel_to_hls] WARN: brace match failed: {e}\n")
            continue

        # Now walk BACKWARDS from for_start over consecutive #pragma ACCEL lines
        pragma_block_start = for_start
        # Iterate over lines preceding for_start
        # A pragma block can be e.g.:
        #   #pragma ACCEL PIPELINE off
        #   <blank>
        #   #pragma ACCEL TILE FACTOR=4
        #   <blank>
        #   #pragma ACCEL PARALLEL FACTOR=8
        #   for (...) {
        cur = for_start
        # Step back over the line containing 'for'
        line_start = text.rfind("\n", 0, cur) + 1
        cur = line_start
        while cur > 0:
            # Move to start of previous line
            prev_end = cur - 1   # position of '\n'
            prev_line_start = text.rfind("\n", 0, prev_end) + 1
            prev_line = text[prev_line_start:prev_end + 1]
            stripped = prev_line.strip()
            if stripped == "" or stripped.startswith("//"):
                # blank or comment — skip but keep block alive
                cur = prev_line_start
                continue
            if re.fullmatch(r"\w+:", stripped):
                # loop label (machsuite style, e.g. 'stencil_label1:') sits between the
                # ACCEL pragma and its `for`. Skip it, else the backward walk stops here
                # and the whole pragma block is dropped (stencil → 0 pragmas → all designs
                # synthesize identically). poly kernels have no labels, unaffected.
                cur = prev_line_start
                continue
            if stripped.startswith("#") and "pragma" in stripped and "ACCEL" in stripped.upper():
                # part of the pragma block
                pragma_block_start = prev_line_start
                cur = prev_line_start
                continue
            # Anything else (statement, '}', '{', another for header) — block stops
            break

        info = LoopInfo(
            var=m.group("var"),
            lower=m.group("lo").strip(),
            upper=m.group("hi").strip(),
            inclusive=bool(m.group("le")),
            header_start=for_start,
            header_end=m.end(),
            body_open=body_open,
            body_close=body_close,
            pragma_block_start=pragma_block_start,
        )
        # Now parse the ACCEL pragmas in [pragma_block_start, for_start)
        block = text[pragma_block_start:for_start]
        for pm in ACCEL_PRAGMA_RE.finditer(block):
            d = pm.group("directive").upper()
            rest = pm.group("rest").strip()
            if d == "PIPELINE":
                # Possible forms:
                #   PIPELINE             -> auto (mode='')
                #   PIPELINE off
                #   PIPELINE flatten
                # Current behaviour: bare / "" / "auto" → active
                # pipeline. (Combined with the matching array_partition above, the unrolled
                # loop gets the memory ports it needs — no II-violation grind.)
                if rest == "" or rest.lower() == "auto":
                    info.pipe_mode = ""
                elif "off" in rest.lower():
                    info.pipe_mode = "off"
                elif "flatten" in rest.lower():
                    info.pipe_mode = "flatten"
                else:
                    info.pipe_mode = ""
            elif d == "PARALLEL":
                # PARALLEL [reduction=<var>] FACTOR=N
                # PARALLEL reduction (no var, no =) FACTOR=N    (bicg variant)
                rm = re.search(r"reduction\s*(?:=\s*(\w+))?", rest, re.IGNORECASE)
                if rm:
                    info.para_reduction = rm.group(1) or "_anon"
                fm = re.search(r"FACTOR\s*=\s*(\w+)", rest, re.IGNORECASE)
                if fm:
                    try:
                        info.para_factor = int(fm.group(1))
                    except ValueError:
                        sys.stderr.write(
                            f"[accel_to_hls] WARN: non-integer PARALLEL FACTOR='{fm.group(1)}', "
                            f"skipping (run pragma_inject first).\n"
                        )
            elif d == "TILE":
                fm = re.search(r"FACTOR\s*=\s*(\w+)", rest, re.IGNORECASE)
                if fm:
                    try:
                        info.tile_factor = int(fm.group(1))
                    except ValueError:
                        sys.stderr.write(
                            f"[accel_to_hls] WARN: non-integer TILE FACTOR='{fm.group(1)}', "
                            f"skipping (run pragma_inject first).\n"
                        )
            elif d == "KERNEL":
                pass   # marker, no semantic
            else:
                sys.stderr.write(
                    f"[accel_to_hls] WARN: unknown ACCEL directive '{d}', dropping.\n"
                )
        loops.append(info)
    return loops


# ============================================================================
# Pass B helper: detect arrays whose dim-k index is `loop_var`
# ============================================================================

def _arrays_indexed_by(text_slice: str, loop_var: str) -> Dict[str, int]:
    """Scan a snippet of C code and return {array_name: dim_index_zero_based}
    for every array access where dimension k of the access expression
    contains `loop_var` as a free identifier.

    Examples (loop_var = 'k'):
        E[i][k]      → {'E': 1}
        B[k][j]      → {'B': 0}
        A[i+1]       → {} (no k)
        D[2*k+1]     → {'D': 0}

    If different occurrences of the same array use different dims (rare),
    we record all of them; the caller can take min/all."""
    result: Dict[str, set] = {}
    var_re = re.compile(rf"\b{re.escape(loop_var)}\b")
    for m in ARR_ACCESS_RE.finditer(text_slice):
        arr = m.group(1)
        # Skip C keywords / common identifiers that aren't really arrays
        if arr in {"if", "for", "while", "switch", "return", "sizeof"}:
            continue
        dims_str = m.group(2)   # e.g. "[i][k]"
        dim_exprs = re.findall(r"\[([^\[\]]*)\]", dims_str)
        for k, expr in enumerate(dim_exprs):
            if var_re.search(expr):
                result.setdefault(arr, set()).add(k)
    # Reduce sets to a single dim per array (use min — outermost dim using var)
    return {arr: min(dims) for arr, dims in result.items()}


# ============================================================================
# Pass A: TILE strip-mining (rewrites the for loop)
# ============================================================================

def _strip_mine_one(text: str, loop: LoopInfo) -> Tuple[str, int]:
    """Rewrite `text` so that `loop` is strip-mined by `loop.tile_factor`.

    Returns (new_text, delta) where delta = len(new_text) - len(text).

    Caller is responsible for processing loops in REVERSE order (latest
    source position first) so that earlier indices stay valid."""
    if loop.tile_factor <= 1:
        return text, 0

    # Replacement spans the entire 'for (header) { ... }' block, NOT the pragmas
    # (those are still in the source, will be cleaned up by the later pass).
    block = text[loop.header_start:loop.body_close + 1]
    # Reindent: figure out the indentation of the 'for' line
    line_start = text.rfind("\n", 0, loop.header_start) + 1
    indent = text[line_start:loop.header_start]
    # New indent for the inner for after one extra level of nesting
    inner_indent = indent + "  "

    var = loop.var
    lo  = loop.lower
    hi  = loop.upper
    T   = loop.tile_factor
    tile_var = f"{var}_tile"

    # Extract the body (between '{' and matching '}')
    body = text[loop.body_open + 1:loop.body_close]
    # Build new loops:
    #   indent for (TILE_VAR = LO; TILE_VAR < HI; TILE_VAR += T) {
    #   indent   for (var = TILE_VAR; var < TILE_VAR + T && var < HI; var++) {
    #   <body, re-indented?>     (we leave body as-is — its lines already have indent)
    #   indent   }
    #   indent }

    # NOTE: declare tile_var inline (C99 style; Vitis HLS 2022.1 supports C99
    # in HLS sources). Avoids needing to insert a separate `int <var>_tile;`
    # declaration at the function entry.
    # [FORGE-CoGNN] Inclusive ('<=') loops use the same comparator; otherwise tiling silently drops
    #   the last iteration (semantic error) — and under the pre-fix parser hi carried the '=' and
    #   produced invalid C outright (compile failure).
    cmp = "<=" if loop.inclusive else "<"
    new_block = (
        f"for (int {tile_var} = {lo}; {tile_var} {cmp} {hi}; {tile_var} += {T}) {{\n"
        f"{inner_indent}for ({var} = {tile_var}; {var} < {tile_var} + {T} && {var} {cmp} {hi}; {var}++) {{"
        f"{body}"
        f"{inner_indent}}}\n"
        f"{indent}}}"
    )

    new_text = text[:loop.header_start] + new_block + text[loop.body_close + 1:]
    return new_text, len(new_block) - len(block)


# ============================================================================
# Pass C: emit HLS pragmas inside loop body
# ============================================================================

def _make_inner_hls_pragmas(loop: LoopInfo, indent: str) -> str:
    """Build the HLS pragma lines that should go at the top of `loop`'s body."""
    out: List[str] = []
    if loop.pipe_mode == "flatten":
        out.append(f"{indent}#pragma HLS pipeline II=1\n")
    elif loop.pipe_mode == "":
        out.append(f"{indent}#pragma HLS pipeline\n")
    elif loop.pipe_mode == "off":
        pass   # no pragma
    if loop.para_factor > 1:
        out.append(f"{indent}#pragma HLS unroll factor={loop.para_factor}\n")
    return "".join(out)


# ============================================================================
# Pass B: collect all (array, dim, factor) triples for a function
# ============================================================================

def _find_derived_vars(body: str, outer_var: str) -> List[str]:
    """Find inner-for-loop induction variables that are *derived* from
    `outer_var`, in the sense that the inner loop iterates a sub-range of
    the outer loop's iteration space.

    The canonical case is the strip-mine pattern (Pass A's output):

        for (i = i_tile; i < i_tile + 4 && i < 120; i++) { ... }

    Here `i` is derived from `i_tile`. When the OUTER loop has PARALLEL>1,
    the resulting unroll multiplies the inner loop body, and the array
    accesses *that we need to partition* are indexed by the derived var (`i`),
    NOT by the outer var (`i_tile`). Pass B uses this helper to follow that
    chain so the partition is correctly sized.

    Heuristic: the inner loop's lower bound expression must contain the
    outer var as a complete identifier.
    """
    derived: List[str] = []
    outer_re = re.compile(rf"\b{re.escape(outer_var)}\b")
    for m in FOR_HEADER_RE.finditer(body):
        lo_expr = m.group("lo")
        if outer_re.search(lo_expr):
            derived.append(m.group("var"))
    return derived


def _collect_partitions(
    text: str,
    loops: List[LoopInfo],
    func_args_arrays: Dict[str, List[str]],
) -> Dict[str, Dict[int, Tuple[str, int]]]:
    """For every loop with PARALLEL FACTOR>1, scan its body for array accesses
    indexed by the loop variable and return:
        {array_name: {dim_zero_based: (mode, factor)}}

    `(mode, factor)` is selected by `_safe_partition_strategy` from the
    largest unroll factor referencing this (array, dim).

    Two scans per loop:
      1. accesses indexed directly by `L.var`               (normal case)
      2. accesses indexed by any derived inner var          (strip-mine case)
         — see `_find_derived_vars` for the rationale.

    Only arrays declared as function parameters (in `func_args_arrays`) are
    eligible — local scalars don't need partitioning."""
    # First gather the largest raw para_factor per (array, dim).
    raw: Dict[str, Dict[int, int]] = {}
    for L in loops:
        if L.para_factor <= 1:
            continue
        body = text[L.body_open + 1:L.body_close]
        # Scan vars to consider for this loop's PARA factor:
        # the loop's own var, plus any inner-loop induction var derived from it.
        scan_vars = [L.var] + _find_derived_vars(body, L.var)
        merged_accesses: Dict[str, int] = {}
        for var in scan_vars:
            for arr, dim in _arrays_indexed_by(body, var).items():
                # Keep the smallest dim (matches existing _arrays_indexed_by tie-break)
                if arr not in merged_accesses or dim < merged_accesses[arr]:
                    merged_accesses[arr] = dim
        for arr, dim in merged_accesses.items():
            if arr not in func_args_arrays:
                continue
            arr_dims = len(func_args_arrays[arr])
            if dim >= arr_dims:
                continue
            raw.setdefault(arr, {})
            if L.para_factor > raw[arr].get(dim, 1):
                raw[arr][dim] = L.para_factor
    # Then apply the partition policy. DEFAULT = Merlin-faithful (cap 1024 + dual-port
    # halve + po2). MERLIN_PARTITION=0 falls back to the old _safe_partition_strategy
    # (uncapped cyclic=unroll, the over-aggressive rule that caused the timeouts).
    # Current behaviour: emit cyclic partition matching the
    # unroll factor so the design's parallelism is actually REALISED. High-factor designs
    # may explode/timeout — that is EXPECTED and is the search's job to demote (not the
    # translator's to neuter). The Merlin/size-aware helpers above are kept but unused.
    partitions: Dict[str, Dict[int, Tuple[str, int]]] = {}
    for arr, dims in raw.items():
        partitions[arr] = {}
        for dim, para in dims.items():
            partitions[arr][dim] = _safe_partition_strategy(para)
    return partitions


# ============================================================================
# Function arg parsing
# ============================================================================

def _parse_func_array_args(args_str: str) -> Dict[str, List[str]]:
    """Parse a function arg list. Returns {array_name: [dim_size_str, ...]}."""
    out: Dict[str, List[str]] = {}
    # Split on commas, but commas inside [] should not split (HARP doesn't use those though)
    # Simple top-level comma split is fine for HARP.
    for part in args_str.split(","):
        part = part.strip()
        m = ARG_ARRAY_RE.match(part)
        if m:
            dims = re.findall(r"\[([^\]]+)\]", m.group("dims"))
            out[m.group("name")] = [d.strip() for d in dims]
    return out


# ============================================================================
# Top-level translate()
# ============================================================================

def translate(text: str) -> str:
    """Translate ACCEL pragma source into Vitis HLS pragma source.

    Pipeline:
      1. Parse all (loop, attached pragmas) into LoopInfo list.
      2. Pass A: strip-mine TILE>1 loops (rewrite source).
      3. Re-parse loops on rewritten source (positions changed).
      4. Pass B: collect array_partition triples per function.
      5. Pass C: insert HLS pipeline/unroll pragmas inside loop bodies +
         emit array_partition pragmas at function entry.
      6. Drop all original ACCEL pragma lines.
    """
    # ---- Step 1: initial parse (used to find TILE>1 loops to rewrite) ----
    loops = _parse_loops_with_pragmas(text)

    # ---- Step 2: Pass A — strip-mine, processed in REVERSE source order ----
    # Sort by source position descending so earlier rewrites don't shift indices
    tile_loops = sorted([L for L in loops if L.tile_factor > 1],
                        key=lambda L: L.header_start, reverse=True)
    for L in tile_loops:
        text, _ = _strip_mine_one(text, L)

    # ---- Step 3: re-parse on rewritten source ----
    # (positions of loops changed; new tile_var loops were inserted)
    loops = _parse_loops_with_pragmas(text)

    # ---- Identify functions and their array args ----
    funcs: List[Tuple[int, int, Dict[str, List[str]]]] = []
    # (body_open, body_close, arr_args_dict)
    for fm in FUNC_DEF_RE.finditer(text):
        body_open = fm.end() - 1   # the '{' is the last char of the match
        if text[body_open] != "{":
            # FUNC_DEF_RE may include trailing whitespace/newline before {; locate explicitly
            body_open = text.find("{", fm.end() - 1)
        if body_open < 0:
            continue
        try:
            body_close = find_matching_brace(text, body_open)
        except ValueError:
            continue
        arrs = _parse_func_array_args(fm.group("args"))
        funcs.append((body_open, body_close, arrs))

    # ---- Step 4: per-function array_partition triples ----
    func_partitions: List[Tuple[int, Dict[str, Dict[int, Tuple[str, int]]]]] = []
    for body_open, body_close, arrs in funcs:
        # subset of loops inside this function
        in_func = [L for L in loops if body_open < L.header_start < body_close]
        parts = _collect_partitions(text, in_func, arrs)
        func_partitions.append((body_open, parts))

    # ---- Step 5+6: build the output by rewriting with (a) pragma drops,
    # (b) HLS pragma inserts, (c) array_partition inserts. ----
    # We do this with a list of (pos, kind, payload) edits.
    Edit = Tuple[int, int, str, str]   # (pos, length_to_replace, replacement, debug_kind)
    edits: List[Edit] = []

    # 5a. Insert HLS pragmas inside each loop body (right after '{')
    for L in loops:
        # Indent of body content = leading whitespace of the line containing '{'
        # plus 2 spaces. (Bugfix: previous version used text[line_start:body_open]
        # which incorrectly included the whole 'for (...)' header text.)
        line_start = text.rfind("\n", 0, L.body_open) + 1
        prefix = text[line_start:L.body_open]
        ws_m = re.match(r"^[ \t]*", prefix)
        leading_ws = ws_m.group(0) if ws_m else ""
        body_indent = leading_ws + "  "
        hls = _make_inner_hls_pragmas(L, body_indent)
        if hls:
            # Insert RIGHT AFTER '{'. C requires '#pragma' to start in column 1
            # of its own line, so we always prepend '\n' to push the pragma onto
            # a fresh line. (The original '{' sits at end-of-line in HARP code,
            # but adding extra '\n' is harmless.)
            ins_pos = L.body_open + 1
            payload = "\n" + hls
            edits.append((ins_pos, 0, payload, f"hls_inner({L.var})"))

    # 5b. Insert array_partition at each function entry
    for body_open, parts in func_partitions:
        if not parts:
            continue
        line_start = text.rfind("\n", 0, body_open) + 1
        prefix = text[line_start:body_open]
        ws_m = re.match(r"^[ \t]*", prefix)
        func_indent = ws_m.group(0) if ws_m else ""
        body_indent = func_indent + "  "
        chunk_lines = ["\n"]
        for arr in sorted(parts):
            for dim in sorted(parts[arr]):
                mode, factor = parts[arr][dim]
                # Vitis dim is 1-indexed
                hls_dim = dim + 1
                chunk_lines.append(
                    f"{body_indent}#pragma HLS array_partition variable={arr} {mode} factor={factor} dim={hls_dim}\n"
                )
        chunk = "".join(chunk_lines)
        edits.append((body_open + 1, 0, chunk, "array_partition"))

    # 5c. Drop kernel marker, drop ALL #pragma ACCEL lines (the entire line including the '\n')
    for m in ACCEL_PRAGMA_RE.finditer(text):
        # Erase the whole line: find line start and end
        start = text.rfind("\n", 0, m.start()) + 1
        end = text.find("\n", m.end())
        if end < 0:
            end = len(text) - 1
        else:
            end = end   # we'll keep the '\n' to preserve line count? No — drop it too
        # Replace [start, end+1) with empty string (drop the whole line)
        edits.append((start, (end + 1) - start, "", f"drop_accel({m.group('directive')})"))

    # Apply edits in REVERSE source order so positions stay valid
    edits.sort(key=lambda e: e[0], reverse=True)
    out = text
    for pos, length, repl, _ in edits:
        out = out[:pos] + repl + out[pos + length:]

    return out


# ============================================================================
# CLI
# ============================================================================

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--in",  dest="inp",  required=True, type=Path)
    ap.add_argument("--out", dest="outp", required=True, type=Path)
    args = ap.parse_args()
    src = args.inp.read_text()
    dst = translate(src)
    args.outp.parent.mkdir(parents=True, exist_ok=True)
    args.outp.write_text(dst)
    print(f"[accel_to_hls] OK: {args.inp} → {args.outp}  ({len(dst)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
