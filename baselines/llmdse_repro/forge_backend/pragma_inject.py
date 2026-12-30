#!/usr/bin/env python3
"""Pragma injector: replace placeholders such as auto{__PARA__L0} with concrete values, producing a synthesizable .c file.

Inputs:
  - kernel_template_c: HARP/dse_database/merlin_prj/<kernel>/xilinx_dse/<kernel>/<kernel>.c
  - point: dict, e.g. {'__PARA__L0': 40, '__PIPE__L0': 'off', ...}
  - output_path: output file path

Replacement rules (consistent with HARP/AutoDSE's mcc_acc):
  auto{__PARA__L0}  → 40         (integers converted to str directly)
  auto{__PIPE__L0}  → off        (strings kept as-is; 'NA' treated as the empty string)
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict


# NOTE: loop labels may be compound, e.g. L7_0 / L0_1 / L0_2_0 (produced by Merlin loop splitting/transformation),
# not only plain numeric L\d+. L[\d_]+ is required to match them; otherwise those placeholders are not injected → the
# translator reads 'auto' → the loop's pragma is dropped (this was the earlier correlation/fdtd-2d bug).
PLACEHOLDER_PATTERN = re.compile(r"auto\{(__[A-Z_]+__L[\d_]+)\}")


def inject_pragmas(template_text: str, point: Dict[str, Any]) -> str:
    """Replace all auto{__XXX__Lk} placeholders with concrete values from `point`.

    The NA / '' "empty pipeline" marker: HARP internally uses 'NA' or '' for a #pragma ACCEL PIPELINE without any mode,
    and Merlin's default behavior is no pipelining (=off). We follow HARP's convention and keep it as-is.
    """
    missing = []

    def _sub(m: re.Match) -> str:
        var = m.group(1)
        if var not in point:
            missing.append(var)
            return m.group(0)  # leave as-is
        v = point[var]
        if isinstance(v, bool):
            return str(v).lower()
        if v is None:
            return "off"
        return str(v)

    out = PLACEHOLDER_PATTERN.sub(_sub, template_text)
    if missing:
        sys.stderr.write(f"[pragma_inject] WARN: missing keys in point: {sorted(set(missing))}\n")
    return out


def parse_canonical_key(key: str) -> Dict[str, Any]:
    """Parse a canonical_key back into a point dict.

    Format: '__PARA__L0-40.__PARA__L1-118.__PARA__L2-118.__PIPE__L0-off.__TILE__L0-1'
    """
    point: Dict[str, Any] = {}
    for tok in key.split("."):
        if "-" not in tok:
            continue
        # split at the last '-' (PARA__L0-40)
        idx = tok.rfind("-")
        var = tok[:idx]
        val_str = tok[idx + 1:]
        # try int
        try:
            point[var] = int(val_str)
        except ValueError:
            point[var] = val_str
    return point


def main() -> int:
    ap = argparse.ArgumentParser(description="Inject concrete pragma values into a kernel.c template")
    ap.add_argument("--template", required=True, type=Path, help="Source kernel.c with auto{__XXX__Lk} placeholders")
    ap.add_argument("--out", required=True, type=Path, help="Output .c path")
    grp = ap.add_mutually_exclusive_group(required=True)
    grp.add_argument("--point-json", type=str, help="JSON dict of pragma values")
    grp.add_argument("--canonical-key", type=str, help="Canonical key string, e.g. '__PARA__L0-40.__PIPE__L0-off...'")
    args = ap.parse_args()

    if args.point_json:
        point = json.loads(args.point_json)
    else:
        point = parse_canonical_key(args.canonical_key)

    print(f"[pragma_inject] template = {args.template}")
    print(f"[pragma_inject] point    = {point}")
    print(f"[pragma_inject] out      = {args.out}")

    src = args.template.read_text()
    dst = inject_pragmas(src, point)

    # verify that every placeholder has been replaced
    leftover = PLACEHOLDER_PATTERN.findall(dst)
    if leftover:
        sys.stderr.write(f"[pragma_inject] ERROR: leftover placeholders: {leftover}\n")
        return 2

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dst)
    print(f"[pragma_inject] OK: wrote {len(dst)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
