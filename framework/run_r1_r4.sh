#!/bin/bash
# Outrider R1-R4 chain: per round prep -> LLM round decision (deepseek-v4-flash: diagnosis + seed proposals
# + rules) -> rule guardrail -> seed guard -> build -> synth. Any stage failure stops the chain and leaves logs
# (a guardrail rejection is a normal stop, awaiting manual review).
# Env: SYS_PY (stdlib python for the driver/synth), GNN_PY (torch env; consumed by loop/round.py build).
set -u
cd "$(dirname "$0")"
mkdir -p logs
SYS_PY=${SYS_PY:-/usr/bin/python3}
# the LLM makes the round decision: diagnosis + seed proposals + rules
export FORGE_LLM_ROUND=1      # prep writes the round-decision prompt (loop/llm_round.py)
export FORGE_LLM_SEEDS=1      # build takes the guard-validated LLM seeds; algorithmic ladder/family/refine off
export FORGE_N_LADDER=0
log(){ echo "[chain $(date '+%m-%d %H:%M:%S')] $*"; }

# wait for R0 synth to finish naturally (tail designs may grind up to the 30min wall)
until grep -q "\[R0\] synth end" logs/r0_chain.log 2>/dev/null; do sleep 60; done
grep -q "synth end exit=0 " logs/r0_chain.log || exit 1
log "R0 finished, starting R1-R4"

START="${START:-R1}"   # [looptailor] resume: START=R2 ./run_r1_r4.sh skips rounds before R2 (rulegen resumes from saved replies)
for R in R1 R2 R3 R4; do
  r=$(echo $R | tr 'A-Z' 'a-z')
  [[ "$R" < "$START" ]] && { log "skip $R (START=$START)"; continue; }
  log "===== $R prep ====="
  $SYS_PY loop/round.py prep  --round $R > logs/${r}_prep.log 2>&1 \
    || { log "$R prep failed"; exit 1; }
  log "===== $R rulegen ====="
  $SYS_PY llm_rulegen.py --round $R --model deepseek-v4-flash > logs/${r}_rulegen.log 2>&1 \
    || { log "$R rulegen failed (see logs/${r}_rulegen.log; resumable)"; exit 1; }
  log "===== $R rules guardrail check ====="
  $SYS_PY loop/round.py rules --round $R > logs/${r}_rules.log 2>&1 \
    || { log "$R guardrail check failed, chain stopped pending manual review"; exit 1; }
  log "===== $R seed guard (legality / physical / dedup) ====="
  $SYS_PY loop/seed_guard.py --round $R > logs/${r}_seedguard.log 2>&1 \
    || { log "$R seed guard failed"; exit 1; }
  log "===== $R build ====="
  $SYS_PY loop/round.py build --round $R --mode auto > logs/${r}_build.log 2>&1 \
    || { log "$R build failed"; exit 1; }
  log "===== $R synth ====="
  $SYS_PY loop/round.py synth --round $R --mode auto > logs/${r}_synth.log 2>&1 \
    || { log "$R synth failed"; exit 1; }
  log "===== $R done ====="
done
log "R1-R4 all done"
