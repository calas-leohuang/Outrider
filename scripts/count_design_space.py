#!/usr/bin/env python3
"""Exact size of each kernel's legal pragma design space (paper Table 1: loops, slots, space).

Counts every assignment that the kernel's ds_config accepts, with the same slot order and option
expressions as the enumerator in framework/egraph_pragma_merlin/ds_config_loader.py. Instead of
enumerating (3mm alone has 1.8e13 designs), the count is memoized on the values of the already
assigned slots that the remaining option expressions still reference, so it is exact and fast.

Usage:
    FORGE_DS_ROOT=<CoGNNs_LLMMH>/dse_database python scripts/count_design_space.py
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "framework"))
from egraph_pragma_merlin.ds_config_loader import eval_options, load_ds_config, topo_sort_slots  # noqa: E402

KERNELS = ["2mm", "3mm", "adi", "atax", "bicg", "doitgen", "fdtd-2d", "gemm-p", "gemver", "gesummv",
           "heat-3d", "jacobi-1d", "jacobi-2d", "mvt", "seidel-2d",
           "gemm-blocked", "gemm-ncubed", "spmv-ellpack", "stencil"]


def ds_path(root, kernel):
    hits = glob.glob(os.path.join(root, "**", f"{kernel}_ds_config.json"), recursive=True)
    if not hits:
        sys.exit(f"no ds_config for {kernel} under {root}")
    return hits[0]


def count_space(ds):
    order = topo_sort_slots(ds)
    names = list(ds.slots)
    refs = {n: ds.slots[n].referenced_slots(names) for n in names}
    # state at position i = values of assigned slots referenced by any slot at position >= i
    need = []
    for i in range(len(order) + 1):
        later = set().union(*[refs[n] for n in order[i:]]) if i < len(order) else set()
        need.append(tuple(sorted(s for s in later if s in order[:i])))
    memo = {}

    def count(i, asg):
        if i == len(order):
            return 1
        key = (i, tuple(repr(asg[s]) for s in need[i]))
        if key in memo:
            return memo[key]
        try:
            opts = eval_options(ds.slots[order[i]].options_expr, asg, names)
        except RuntimeError:
            memo[key] = 0
            return 0
        total = 0
        for v in opts:
            asg[order[i]] = v
            total += count(i + 1, asg)
            del asg[order[i]]
        memo[key] = total
        return total

    return count(0, {})


def main():
    root = os.environ.get("FORGE_DS_ROOT")
    if not root:
        sys.exit("set FORGE_DS_ROOT to the dse_database directory released with CoGNNs_LLMMH")
    sys.setrecursionlimit(10000)
    print(f"{'kernel':14s} {'loops':>5s} {'slots':>5s} {'space':>20s}")
    for k in KERNELS:
        ds = load_ds_config(ds_path(root, k), k)
        loops = {re.sub(r"^__(PARA|PIPE|TILE)__", "", n) for n in ds.slots}
        print(f"{k:14s} {len(loops):5d} {len(ds.slots):5d} {count_space(ds):20,d}")


if __name__ == "__main__":
    main()
