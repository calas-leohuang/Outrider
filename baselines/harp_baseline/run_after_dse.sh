#!/bin/bash
# HARP baseline steps 2-3, auto-chained: wait for DSE to finish -> parse (top-50 catalog) -> synth (5 parallel vitis jobs)
set -u
cd "$(dirname "$0")"
log(){ echo "[harp-chain $(date '+%m-%d %H:%M:%S')] $*"; }

until grep -q "\[harp-cognn20\] DONE" logs/dse_chain.log 2>/dev/null; do sleep 120; done
log "(1) DSE finished, starting (2) parse"
/usr/bin/python3 parse_harp_topN.py 50 > logs/parse.log 2>&1 \
  || { log "(2) parse failed (see logs/parse.log)"; exit 1; }
log "(2) parse done, starting (3) synth"
/usr/bin/python3 synth_runner.py --catalog designs_harp_cognn20_top50.json \
  --round-tag HARP --jobs 5 > logs/synth.log 2>&1
log "(3) synth end exit=$? -- HARP baseline chain complete"
