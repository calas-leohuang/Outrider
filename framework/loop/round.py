#!/usr/bin/env python3
"""loop/round.py — per-round driver for the R0→RN self-improving loop.

Run prep to build the per-kernel prompts, then run llm_rulegen.py.
The rules phase validates the merged rules. After checking proposals with
seed_guard.py, run build and synth. Manual mode prints the compute commands.

Usage:
  python loop/round.py status --round R2
  python loop/round.py prep   --round R2
  python loop/round.py rules  --round R2
  python loop/round.py build  --round R2 [--mode manual|auto]
  python loop/round.py synth  --round R2 [--mode manual|auto]

Interpreters: GNN_PY (env var, default "python") must resolve to the env with torch + the GNN
predictor; SYS_PY (env var, default /usr/bin/python3) runs the stdlib-only synthesis runner.
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys
from pathlib import Path

# Paths are relative to framework/ (this file is framework/loop/round.py).
_HERE = Path(__file__).resolve().parent            # framework/loop
_SL  = _HERE.parent                                # framework/
_PROJ = _SL.parent                                 # repository root
for _p in (_HERE, _SL, _PROJ):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

FORGE_DIR   = _SL / "forge"
GNN_PY  = os.environ.get("GNN_PY", "python")               # build (needs torch + HARP-GNN)
SYS_PY  = os.environ.get("SYS_PY", "/usr/bin/python3")     # synth (stdlib only)


def _n(round_tag: str) -> int:
    return int(round_tag.lstrip("Rr"))

def _prev(round_tag: str) -> str:
    return f"R{_n(round_tag) - 1}"

def _rules_dir(round_tag: str) -> Path:
    return _HERE / "rules" / round_tag

def _catalog(round_tag: str) -> Path:
    return FORGE_DIR / f"designs_round{_n(round_tag)}_forge.json"


# --- phases ----------------------------------------------------------------
def phase_prep(round_tag: str):
    """Build prompts from previous measurements and menu coverage."""
    import evidence, dsl, prompt
    from saturation import round_health
    prev = _prev(round_tag)
    print(f"[prep R{_n(round_tag)}]  extract evidence from previous round {prev} + annotate coverage + emit prompts")
    # PROTOCOL §4 — round-health guard: check whether the previous round collapsed
    h = round_health(prev)
    if h:
        flag = "UNHEALTHY (collapse risk!)" if h["unhealthy"] else "healthy"
        print(f"  [health {prev}] {flag}  timeout_rate={h['timeout_rate']} "
              f"improved={h['n_kernels_improved']} kernels  zero_usable={h['zero_usable_kernels']}")
        if h["unhealthy"]:
            print(f"    reason: {h['reason']}")
            print(f"    → this round's rules should focus on forbidding last round's timeout region; selection already biases to diversity")
    summ, ev_dir = evidence.build_bundles(prev)
    dsl.annotate_all(ev_dir)
    pdir = _rules_dir(round_tag) / "prompts"; pdir.mkdir(parents=True, exist_ok=True)
    n_uncaught_tot = 0
    print(f"\n  {'kernel':16}{'uncaught failures (to learn)':>30}  best_usable")
    _envk = {x.strip() for x in os.environ.get("FORGE_KERNELS", "").split(",") if x.strip()}  # optional kernel subset
    for f in sorted(ev_dir.glob("*.json")):
        if f.name.startswith("_"):
            continue
        b = json.loads(f.read_text()); k = b["kernel"]
        if _envk and k not in _envk:
            continue
        nu = len(b.get("uncaught_failures", []))
        n_uncaught_tot += nu
        if os.environ.get("FORGE_LLM_ROUND") == "1":                 # [looptailor] LLM round decision
            import llm_round
            (pdir / f"{k}.txt").write_text(llm_round.build_prompt_for(k, round_tag, evidence_dir=ev_dir))
        else:
            (pdir / f"{k}.txt").write_text(prompt.build_prompt_for(k, evidence_dir=ev_dir))
        if nu:
            print(f"  {k:16}{nu:>30}  {b['best_usable_cycles']}")
    print(f"\n  prompts written → {pdir}/  ({n_uncaught_tot} uncaught failures in total = what {round_tag} should learn)")

    # --- meta-level: per-kernel STATE + suggested search operator (LOOP_PROTOCOL §5; from R2) ---
    if _n(round_tag) >= 2:
        import state as _state
        from collections import Counter
        st = _state.all_states(_n(prev))               # state over R0..R{n-1}
        opc, suggested, optt_ok = Counter(), {}, {}
        # R2 = all kernels OP-EXPLORE broad discovery (answering "low headroom locks into a
        #   local optimum too early"): every kernel is broadly explored AT LEAST ONCE to confirm its sweet spot (R0 is
        #   coverage, R1 is exploitation; ordinary kernels have not been broad-explored yet) — never settle into refine
        #   early just because headroom is low. Hard-compute kernels (size>5M/reuse>65) get a copies SWEET-SPOT GATE
        #   (see the "hard sweet-spot" column) to avoid waste (cuts low-parallel junk + timeout monsters; fixes the old
        #   adi 0/10 and gemm-p-large time burn).
        #   Settling starts at R3+: suggest_operator uses THREE-SIGNAL CERTIFICATION (roofline near floor / bottleneck
        #   carried dependence / dry_streak saturation) and only switches to OP-B refine when confident the kernel is
        #   near its sweet spot; otherwise keep exploring (loop-until-dry, see state.suggest_operator).
        _explore_all = (_n(round_tag) == 2)
        print(f"\n  --- meta-level: per-kernel state + operator + hard sweet-spot (R0..{prev}){'  [R2 = broad-discovery round → all OP-EXPLORE]' if _explore_all else ''} ---")
        print(f"  {'kernel':16}{'best_cyc':>10}{'copies':>8}{'headroom':>9}{'locus':>7}{'impr':>5}{'II-reason':>10}{'operator':>11}{'hard-gate':>14}")
        for k in sorted(st):
            s = st[k]
            # R2 forces all-broad (discovery round); R3+ uses suggest_operator's three-signal certification to decide explore vs settle-refine
            op = "OP-EXPLORE" if _explore_all else s["suggested_op"]
            opc[op] += 1; suggested[k] = op
            loc = "—" if s["is_boundary"] is None else ("boundary" if s["is_boundary"] else "interior")
            bc = int(s["best_cyc"]) if s["best_cyc"] else "—"
            hr = f"{s.get('headroom')}x" if s.get("headroom") else "—"
            # OP-T true/false-lever check (still computed, written to optt_lever.json for reference)
            ph = _state.pipe_helps(k)
            optt_ok[k] = ph
            # Axis ② II reason (signal 2: carried = dependence-bound, certifies near-optimal; port = under-partitioned, fixable); reuse the value state already computed
            iir = s.get("ii_reason")
            iir_s = "carried" if iir == "carried_dependence" else ("port" if iir == "memory_port" else "—")
            # hard-compute broad (EXPLORE/C) sweet-spot gate
            gate = _state.explore_copies_gate(k) if op in ("OP-EXPLORE", "OP-C") else None
            gate_s = f"({gate[0]},{gate[1]:.0f}]" if gate else "—"
            print(f"  {k:16}{bc!s:>10}{s['best_copies']!s:>8}{hr:>9}{loc:>7}"
                  f"{'✓' if s['improved_last_round'] else '·':>5}{iir_s:>10}{op:>11}{gate_s:>14}")
        opfile = _rules_dir(round_tag) / "operators.json"
        opfile.write_text(json.dumps(suggested, indent=2, ensure_ascii=False))
        (_rules_dir(round_tag) / "optt_lever.json").write_text(json.dumps(optt_ok, indent=2, ensure_ascii=False))
        print(f"  operator suggestions {dict(opc)} → written {opfile}  (+ optt_lever.json: OP-T true/false lever)")
        print(f"  The LLM agent may override operators.json (LOOP_PROTOCOL §5.2.1 guard):")
        print(f"    · high headroom (>HI compute) already suggested OP-EXPLORE → DO NOT override to OP-T/OP-B (structure not found yet)")
        print(f"    · assign OP-T only when 'OP-T lever?' is true (verified by pipe_helps); a false lever must not get OP-T")
        print(f"    · OP-B = interior, bracket the sweet spot / OP-C = boundary breadth / OP-D = freeze only on log-proven saturation / overriding a suggestion needs DB evidence")

    print(f"  next: LLM agent reads prompts/ and proposes rules → {_rules_dir(round_tag)/'proposed.json'}")
    print(f"           then run: python loop/round.py rules --round {round_tag}")

def phase_rules(round_tag: str):
    """Merge prior-round rules with proposed.json, then re-run the guardrail on ALL of them
    against the latest cumulative USABLE → rules.json (LOOP_PROTOCOL §2 rule accumulation).

    Why accumulate: load_rules reads only rules/R{n}/rules.json, so R{n} must hold the FULL validated
    set or prior forbids are lost. Why re-validate: a later round's NEW USABLE design may make a prior
    forbid unsafe (e.g. R1 found syr2k 30329) — re-checking against cumulative USABLE auto-drops it, so
    the loop self-corrects. The LLM authors only the NEW rules each round (proposed.json)."""
    from validate import validate_rule, kernel_slots, load_cumulative_ok
    rd = _rules_dir(round_tag); prop = rd / "proposed.json"
    if not prop.is_file():
        print(f"  missing {prop} — have the LLM agent propose rules first"); return 1
    # carry forward the previous round's accepted rules (none for R1 → identical to old behaviour)
    prev = _prev(round_tag)
    prior_file = _HERE / "rules" / prev / "rules.json"
    prior = json.loads(prior_file.read_text()) if prior_file.is_file() else []
    new = json.loads(prop.read_text())
    prior_ids = {r["id"] for r in prior}
    by_id = {r["id"]: r for r in prior}            # merge by id; a re-authored rule overrides the carried one
    for r in new:
        by_id[r["id"]] = r
    rules = list(by_id.values())
    slots, ok = kernel_slots(), load_cumulative_ok()
    acc, rej = [], []
    for r in rules:
        good, errs = validate_rule(r, slots, ok)
        (acc if good else rej).append(r if good else {**r, "_rejected_because": errs})
    (rd / "rules.json").write_text(json.dumps(acc, indent=2, ensure_ascii=False))
    (rd / "rejected.json").write_text(json.dumps(rej, indent=2, ensure_ascii=False))
    dropped_prior = [r for r in rej if r["id"] in prior_ids]
    print(f"[rules {round_tag}]  carried {len(prior)} from {prev} + {len(new)} new proposals → {len(rules)} merged")
    print(f"  accepted {len(acc)} / rejected {len(rej)}  (cumulative USABLE dedup base={len(ok)})")
    if dropped_prior:
        print(f"  {len(dropped_prior)} prior {prev} rule(s) became unsafe due to new USABLE designs → auto-dropped (loop self-corrects)")
    for r in rej:
        print(f"  {r.get('id'):28} {r['_rejected_because'][:1]}")
    print(f"  → {rd/'rules.json'}")
    return 0

def phase_build(round_tag: str, mode: str):
    cmd = (f"cd {_SL} && {GNN_PY} loop/build_round.py --round {round_tag}")
    return _run_compute("build", round_tag, cmd, mode,
                        note="GPU, ~1.5–2hr; produces " + _catalog(round_tag).name)

def phase_synth(round_tag: str, mode: str):
    cat = f"forge/designs_round{_n(round_tag)}_forge.json"
    cmd = (f"cd {_SL} && {SYS_PY} synth_runner.py "
           f"--catalog {cat} --round-tag {round_tag} "
           f"--db forge/forge.sqlite --jobs 5")
    return _run_compute("synth", round_tag, cmd, mode,
                        note="Vitis HLS, ~14–30hr; writes runs/<k>/" + round_tag + "/ + DB")

def _run_compute(phase: str, round_tag: str, cmd: str, mode: str, note: str):
    rd = _rules_dir(round_tag); rd.mkdir(parents=True, exist_ok=True)
    (rd / f"CMD_{phase}.sh").write_text(cmd + "\n")
    if mode == "auto":
        print(f"[{phase} {round_tag}] (auto) running:\n  {cmd}\n")
        return subprocess.run(cmd, shell=True).returncode
    print(f"[{phase} {round_tag}] (manual) run in your terminal (so you can monitor it):\n")
    print(f"  {cmd}\n")
    print(f"  ({note})")
    print(f"  command also saved → {rd/f'CMD_{phase}.sh'}")
    return 0

def phase_status(round_tag: str):
    rd = _rules_dir(round_tag)
    def _exists(p, label, extra=""):
        print(f"  [{'✓' if p.exists() else ' '}] {label:32} {extra}")
    prop, rules, cat = rd/"proposed.json", rd/"rules.json", _catalog(round_tag)
    print(f"=== {round_tag} status ===")
    _exists(prop, "rules/proposed.json (agent proposal)")
    _exists(rules, "rules/rules.json (passed guardrail)",
            f"{len(json.loads(rules.read_text()))} rules" if rules.is_file() else "")
    _exists(cat, f"{cat.name} (candidates)",
            f"{len(json.loads(cat.read_text()))} designs" if cat.is_file() else "")
    # synth progress: this round's catalog ∩ DB
    if cat.is_file():
        import sqlite3
        con = sqlite3.connect(FORGE_DIR / "forge.sqlite")
        done = sum(1 for rec in json.loads(cat.read_text())
                   if con.execute("SELECT 1 FROM synth_results WHERE kernel=? AND canonical_key=?",
                                  (rec["kernel"], rec["canonical_key"])).fetchone())
        con.close()
        print(f"  [{'✓' if done else ' '}] real-synthesis progress          {done}/{len(json.loads(cat.read_text()))} in DB")
    return 0


PHASES = {"prep": lambda a: phase_prep(a.round), "rules": lambda a: phase_rules(a.round),
          "build": lambda a: phase_build(a.round, a.mode), "synth": lambda a: phase_synth(a.round, a.mode),
          "status": lambda a: phase_status(a.round)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=list(PHASES))
    ap.add_argument("--round", required=True, help="R1 / R2 / ...")
    ap.add_argument("--mode", default="manual", choices=["manual", "auto"],
                    help="build/synth: manual = print the command for you to run / auto = driver runs it via subprocess")
    args = ap.parse_args()
    sys.exit(PHASES[args.phase](args) or 0)
