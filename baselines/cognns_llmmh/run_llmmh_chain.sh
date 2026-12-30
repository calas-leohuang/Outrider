#!/bin/bash
# run_llmmh_chain.sh — full chain of the CoGNNs_LLMMH arm (upstream code + reproduction patch, LLMACO):
#                      DSE -> catalog -> real synthesis
#
# Directories / file names:
#   code tree   repo/ (released upstream code with the [FORGE-repro FIXED] patches applied, see README)
#   DSE output  repo/best_result/LLMACO/deepseek-reasoner/
#   catalog     llmmh_catalog.json (top-3 + evaluated pool sliced to top-50 by the corrected quality)
#   DB          llmmh_synth.sqlite (statistics are computed over the designs of llmmh_catalog.json)
#   synth runs  ../../framework/runs/<kernel>/LLMMH/ (the round tag only adds a subdirectory)
# Other arms' directories and DBs are never written.
#
# Environment variables:
#   DEEPSEEK_API_KEY   required (use a login shell so it is exported)
#   PY_COGNN           python interpreter of the cognn conda env (default: python)
#
# Launch (login shell for DEEPSEEK_API_KEY; setsid nohup recommended to detach from the terminal):
#   cd <repo>/baselines/cognns_llmmh && setsid nohup bash -lc './run_llmmh_chain.sh' \
#       > logs/llmmh_chain.log 2>&1 < /dev/null &
# Resume: just re-run this script (DSE skips kernels with existing output; synth_runner skips designs already in the DB).
set -u
cd "$(dirname "$0")"
mkdir -p logs
log(){ echo "[llmmh-chain $(date '+%m-%d %H:%M:%S')] $*"; }
PY_COGNN="${PY_COGNN:-python}"

log "(1) DSE (LLMACO, repo) started"
PYTHONPATH="$PWD/repo:$PWD/repo/src:$PWD/repo/dse_database" \
  $PY_COGNN -u run_llmmh_dse.py > logs/llmmh_dse.log 2>&1
log "(1) DSE finished exit=$? (failed kernels: re-run this script to resume)"

log "(2) building catalog"
/usr/bin/python3 make_llmmh_catalog.py > logs/llmmh_catalog.log 2>&1 || { log "catalog failed"; exit 1; }

log "(3) real synthesis started (5 parallel vitis jobs, 30min/design)"
/usr/bin/python3 ../../framework/synth_runner.py \
  --catalog llmmh_catalog.json --round-tag LLMMH \
  --db llmmh_synth.sqlite --jobs 5 > logs/llmmh_synth.log 2>&1
log "(3) real synthesis finished exit=$? — CoGNNs_LLMMH chain complete"
