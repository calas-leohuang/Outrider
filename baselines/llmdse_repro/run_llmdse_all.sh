#!/bin/bash
# [FORGE-repro] LLM-DSE reproduction driver: run CoGNN's 20 kernels one by one (≤5 concurrent vitis per kernel).
# Resume semantics:
#   - kernel finished (converged or budget full, exit=0) → write work/<k>/DONE, skipped forever after;
#   - at startup, rebuild historical DONE markers from logs/chain.log (kernels finished by older instances);
#   - interrupted kernel (no DONE and count>0) → reset the budget and rerun a full clean 50
#     (the search tree lives in memory, so an interrupted run must re-search; the reset guarantees that
#      the kernel's final run is a single clean full-budget run).
# Usage:  setsid bash run_llmdse_all.sh > logs/chain.log 2>&1 &   (append mode, see below)
set -u
cd "$(dirname "$0")/src"

KERNELS=(doitgen spmv-crs spmv-ellpack gesummv atax bicg jacobi-1d
         gemm-blocked gemm-ncubed stencil seidel-2d heat-3d gemm-p
         mvt jacobi-2d gemver 2mm adi fdtd-2d 3mm)

# Rebuild DONE markers from the historical chain log (kernels finished by older instances may lack the marker file).
# NOTE: the grep pattern below and the "===== $k finished exit=$rc" echo at the end are a matched pair
#       (historical chain.log files contain that exact marker); they are intentionally left unchanged.
for k in "${KERNELS[@]}"; do
    if [ ! -f "../work/$k/DONE" ] && grep -q "===== $k finished exit=0" ../logs/chain.log 2>/dev/null; then
        mkdir -p "../work/$k"; touch "../work/$k/DONE"
        echo "[chain] $k confirmed finished from historical log, DONE marker rebuilt"
    fi
done

for k in "${KERNELS[@]}"; do
    if [ -f "../work/$k/DONE" ]; then
        echo "[chain] $k already finished (DONE), skipping"
        continue
    fi
    n=$(cat "../work/$k/synth_count" 2>/dev/null || echo 0)
    if [ "$n" -gt 0 ]; then
        echo "[chain] $k was interrupted last time ($n used, no DONE), resetting budget for a clean rerun"
        rm -f "../work/$k/synth_count"
    fi
    echo "[chain] ===== $k start $(date) ====="
    /usr/bin/python3 -u main.py --benchmark "$k" --folder ../bench \
        > "../logs/dse_${k}.log" 2>&1     # -u: unbuffered, log visible in real time
    rc=$?
    if [ "$rc" -eq 0 ]; then
        touch "../work/$k/DONE"
    fi
    echo "[chain] ===== $k finished exit=$rc $(date) ====="
done
echo "[chain] all 20 kernels finished $(date)"
