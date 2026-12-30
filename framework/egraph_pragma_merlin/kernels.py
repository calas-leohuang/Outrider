"""kernels.py — 20-kernel evaluation set for the controlled **CoGNNs_FORGE** comparison.

This set is DIFFERENT from the 20 kernels of the original FORGE (HARP_FORGE line): it uses
the **CoGNNs_LLMMH (AI4DSE, TODAES 2026) benchmark**, i.e. its
`src/config.py: FORGE_EVAL_KERNELS` (= all benchmarks minus aes/nw, which are pure
integer/bit-op kernels that use no DSP, so the roofline compute-floor is meaningless for them).

Only 10 kernels overlap between the two sets:
    shared       2mm 3mm adi fdtd-2d gemm-p gemver jacobi-1d jacobi-2d mvt stencil
    new here     atax bicg doitgen gesummv heat-3d seidel-2d
                 gemm-blocked gemm-ncubed spmv-crs spmv-ellpack
    original-only correlation covariance fdtd-2d-large gemm-p-large gemver-medium
                 mvt-medium symm-opt symm-opt-medium syr2k syrk

The design space is always taken from **CoGNN's dse_database** (set `FORGE_DS_ROOT`) --
  measured ds_config differences exist on 5 kernels (total-parallelism cap of
  atax/mvt/gesummv/gemm-ncubed, seidel-2d option 118); if the two arms searched different
  spaces the controlled comparison would be invalid. See README.

Grouping only determines **run order** (small spaces first, to surface problems early);
it does not change search behavior.
The space sizes below were **measured** on CoGNN's ds_config on 2026-08-08
(`design_space_size(ds, hard_cap=2e6)`), not estimated.
"""

# 7 large spaces (>=2M, enumeration infeasible -> saturation of the rule-driven generator + sampling)
KERNELS_LARGE = [
    "3mm",        # >=2e6 (21 slots)
    "adi",        # >=2e6 (13 slots)
    "fdtd-2d",    # >=2e6 (16 slots)
    "2mm",        # >=2e6 (14 slots)
    "gemver",     # >=2e6 (13 slots)
    "jacobi-2d",  # >=2e6 (11 slots)
    "mvt",        # >=2e6 ( 8 slots)
]

# 10 medium spaces (1.5k - 410k, enumerable)
KERNELS_MEDIUM = [
    "gemm-p",        # 409,905
    "heat-3d",       #  71,511
    "seidel-2d",     #  10,919
    "gemm-ncubed",   #   7,792
    "stencil",       #   7,591  (machsuite)
    "atax",          #   3,354
    "bicg",          #   2,975
    "jacobi-1d",     #   2,871
    "gemm-blocked",  #   2,314  (machsuite)
    "gesummv",       #   1,581
]

# 3 small spaces (sanity, enumerable in seconds)
KERNELS_SMALL = [
    "doitgen",       #     179
    "spmv-crs",      #     114  (machsuite)
    "spmv-ellpack",  #     114  (machsuite)
]

KERNELS_ALL = KERNELS_LARGE + KERNELS_MEDIUM + KERNELS_SMALL  # 20

# Overlap with / additions to the original FORGE (HARP_FORGE line) 20 kernels -- used in
# reports to distinguish "seen" from "unseen" kernels
KERNELS_SHARED_WITH_HARP_LINE = [
    "2mm", "3mm", "adi", "fdtd-2d", "gemm-p",
    "gemver", "jacobi-1d", "jacobi-2d", "mvt", "stencil",
]
KERNELS_NEW_HERE = [
    "atax", "bicg", "doitgen", "gesummv", "heat-3d",
    "seidel-2d", "gemm-blocked", "gemm-ncubed", "spmv-crs", "spmv-ellpack",
]

assert len(KERNELS_ALL) == 20
assert set(KERNELS_ALL) == set(KERNELS_SHARED_WITH_HARP_LINE) | set(KERNELS_NEW_HERE)
