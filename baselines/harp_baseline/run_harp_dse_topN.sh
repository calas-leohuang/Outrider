#!/bin/bash
# run_harp_dse_topN.sh — [HARP baseline @ CoGNN 20 kernels] run DSE with the current HARP model to get top-N.
#   Adapted from the same-named script in synthesis_loop/harp_baseline (2026-08-23); three differences:
#   (1) kernel set is the CoGNN-line 20 kernels (15 poly + 5 machsuite; spmv-crs is also run, naturally zero-feasible after synthesis);
#   (2) the ds_config of the 5 differing kernels (atax/gesummv/gemm-ncubed/seidel-2d/mvt) is temporarily swapped to the CoGNN version
#      (source=baselines/llmdse/bench/<k>.json, same space as CoGNNs_FORGE, CoGNNs_LLMMH, LLM-DSE), restored afterwards;
#   (3) during the GPU outage HARP GNN inference falls back to CPU automatically: the search is a 3600s time box -> fewer explored points than on GPU,
#      symmetric with FORGE generation (same hardware, same 3600s time box); disclosed in the report.
#   Usage: bash run_harp_dse_topN.sh 50
set -u
N="${1:-50}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/../../.." && pwd)"
cd "$REPO"

export HARP_NUM_TOP="$N"

POLY=(2mm 3mm adi atax bicg doitgen fdtd-2d gemm-p gemver gesummv heat-3d \
      jacobi-1d jacobi-2d mvt seidel-2d)
MACHSUITE=(stencil gemm-blocked gemm-ncubed spmv-crs spmv-ellpack)

CFG="$REPO/HARP/src/config.py"
BAK="$REPO/HARP/src/config.py.bak_cognn20_$(date +%s)"
LOG_DIR="$SCRIPT_DIR/logs/harp_dse_top${N}_logs"
mkdir -p "$LOG_DIR"
cp "$CFG" "$BAK"
echo "[harp-cognn20] backed up config.py -> $BAK ; HARP_NUM_TOP=$N ; logs=$LOG_DIR"

# ── (2) override ds_config of differing kernels (CoGNN version), restored via trap ─────────────────────────
DIFF_KERNELS=(atax gesummv seidel-2d mvt gemm-ncubed)
CFG_BAK_DIR="$SCRIPT_DIR/logs/_dsconfig_bak_$(date +%s)"
mkdir -p "$CFG_BAK_DIR"
harp_cfg_path() {   # $1=kernel -> HARP's ds_config path
    for sub in poly machsuite; do
        p="$REPO/HARP/dse_database/$sub/config/$1_ds_config.json"
        [ -f "$p" ] && { echo "$p"; return; }
    done
}
for k in "${DIFF_KERNELS[@]}"; do
    hp="$(harp_cfg_path "$k")"
    if [ -n "$hp" ] && [ -f "$SCRIPT_DIR/../llmdse_repro/bench/$k.json" ]; then
        cp "$hp" "$CFG_BAK_DIR/$(basename "$hp")"
        cp "$SCRIPT_DIR/../llmdse_repro/bench/$k.json" "$hp"
        echo "[harp-cognn20] ds_config overridden with CoGNN version: $k"
    fi
done

CONDA_BASE="$(conda info --base 2>/dev/null || echo "${HOME}/anaconda3")"
source "$CONDA_BASE/etc/profile.d/conda.sh"
conda activate GNN-DSE

restore_all() {
    cp "$BAK" "$CFG" && echo "[harp-cognn20] restored config.py"
    for f in "$CFG_BAK_DIR"/*.json; do
        [ -f "$f" ] || continue
        k="$(basename "$f")"
        hp="$(harp_cfg_path "${k%_ds_config.json}")"
        [ -n "$hp" ] && cp "$f" "$hp" && echo "[harp-cognn20] restored ds_config: $k"
    done
}
trap restore_all EXIT

run_one() {                       # $1=kernel  $2=poly|machsuite
    local kname="$1" fam="$2" logf="$LOG_DIR/$1.log"
    if [ -s "$logf" ] && grep -q "Design 1" "$logf"; then
        echo "[harp-cognn20] $kname already has results, skipping"; return
    fi
    echo "================================================================"
    echo "[harp-cognn20] >>> $kname ($fam)   log=$logf"
    if [ "$fam" = "poly" ]; then
        sed -i "s/^MACHSUITE_KERNEL = .*/MACHSUITE_KERNEL = []/" "$CFG"
        sed -i "s/^poly_KERNEL = .*/poly_KERNEL = ['$kname']/" "$CFG"
    else
        sed -i "s/^poly_KERNEL = .*/poly_KERNEL = []/" "$CFG"
        sed -i "s/^MACHSUITE_KERNEL = .*/MACHSUITE_KERNEL = ['$kname']/" "$CFG"
    fi
    sed -i "s/^target_kernel = .*/target_kernel = '$kname'/" "$CFG"
    ( cd "$REPO/HARP/src" && python -u -W ignore main.py ) > "$logf" 2>&1
    local rc=$?
    echo "[harp-cognn20] $kname rc=$rc  Design lines: $(grep -c 'Design [0-9]' "$logf" 2>/dev/null)"
}

for k in "${POLY[@]}";      do run_one "$k" poly      || true; done
for k in "${MACHSUITE[@]}"; do run_one "$k" machsuite || true; done

echo "[harp-cognn20] DONE — logs in $LOG_DIR"
echo "  next step: python baselines/harp/parse_harp_topN.py $N"
