#!/usr/bin/env python3
"""prepare_bench.py — generate the 20-kernel bench files for the LLM-DSE reproduction ([FORGE-repro]).

Two files per kernel, placed in bench/:
  <kernel>.c    = HARP merlin_prj template source (with auto{__KEY__} placeholders) —
                  the same file synth_runner injects into, so the code the LLM sees == the code synthesized.
  <kernel>.json = verbatim copy of CoGNN's <kernel>_ds_config.json —
                  the same design space searched by CoGNNs_FORGE / CoGNNs_LLMMH
                  (the HARP version differs materially on atax/mvt/gesummv/gemm-ncubed/seidel-2d and cannot be used).

sanity: the config slot set == the auto{...} placeholder set in the .c; any mismatch is a hard error.
"""
import json
import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_ROOT / "forge_backend"))
from synth_runner import get_kernel_template_c, WORKSPACE  # noqa: E402

COGNN_DS = WORKSPACE / "CoGNNs_LLMMH" / "dse_database"
assert COGNN_DS.is_dir(), COGNN_DS

KERNELS = ["2mm", "3mm", "adi", "atax", "bicg", "doitgen", "fdtd-2d",
           "gemm-blocked", "gemm-ncubed", "gemm-p", "gemver", "gesummv",
           "heat-3d", "jacobi-1d", "jacobi-2d", "mvt", "seidel-2d",
           "spmv-crs", "spmv-ellpack", "stencil"]

BENCH = _ROOT / "bench"
BENCH.mkdir(exist_ok=True)


def find_ds_config(kernel: str) -> Path:
    for sub in ("poly", "machsuite"):
        p = COGNN_DS / sub / "config" / f"{kernel}_ds_config.json"
        if p.is_file():
            return p
    raise FileNotFoundError(f"{kernel}_ds_config.json not in CoGNN dse_database")


def main():
    bad = []
    for k in KERNELS:
        c_src = get_kernel_template_c(k)
        cfg_src = find_ds_config(k)
        code = c_src.read_text()
        cfg = json.loads(cfg_src.read_text())
        slots = set(cfg["design-space.definition"].keys())
        holes = set(re.findall(r"auto\{(__\w+?)\}", code))
        if slots != holes:
            bad.append((k, slots ^ holes))
            continue
        (BENCH / f"{k}.c").write_text(code)
        (BENCH / f"{k}.json").write_text(json.dumps(cfg, indent=2))
        print(f"[ok] {k:14s} slots={len(slots):2d}  c={c_src.name}  cfg={cfg_src}")
    if bad:
        for k, diff in bad:
            print(f"[MISMATCH] {k}: {sorted(diff)}", file=sys.stderr)
        sys.exit(1)
    print(f"\nAll {len(KERNELS)} kernel bench files ready → {BENCH}")


if __name__ == "__main__":
    main()
