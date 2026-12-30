#!/bin/bash
# Outrider R0: build (default + probes + GNN pool, CPU inference) -> synth (5 parallel Vitis HLS jobs).
# Run from framework/:  bash run_r0.sh > logs/r0_chain.log 2>&1   (run_r1_r4.sh waits for this log)
# GNN_PY: python interpreter with torch + the GNN predictor (default: python on PATH)
set -u
cd "$(dirname "$0")"
mkdir -p logs forge
echo "[R0] build start $(date)"
args=()
if [ -n "${FORGE_KERNELS:-}" ]; then args+=(--kernels "$FORGE_KERNELS"); fi
"${GNN_PY:-python}" build_designs_round0.py --device cpu "${args[@]}" \
  > logs/r0_build.log 2>&1
rc=$?
echo "[R0] build end exit=$rc $(date)"
[ $rc -ne 0 ] && exit $rc
echo "[R0] synth start $(date)"
${SYS_PY:-/usr/bin/python3} synth_runner.py --catalog forge/designs_round0_forge.json \
  --round-tag R0 --jobs 5 > logs/r0_synth.log 2>&1
rc=$?
echo "[R0] synth end exit=$rc $(date)"
exit "$rc"
