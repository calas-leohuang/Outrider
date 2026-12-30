#!/usr/bin/env python3
"""r1_prompt.py — build the LLM rule-gen prompt from a per-kernel R0 evidence bundle (FORGE / R1).

The LLM consumes ONLY this FORGE-internal evidence and returns promote/demote rules in JSON,
which are then checked by r1_validate.py before release to the e-graph.

`python r1_prompt.py <kernel>` prints the prompt for that kernel.
"""
from __future__ import annotations
import json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVIDENCE_DIR = HERE.parent / "forge" / "r0_evidence"

DSL_DOC = """\
Condition types (CLOSED enum — use ONLY these; each is evaluated on a design's pragma point):
- nest_copies_gt {threshold:int}        : product of PARALLEL factors along any loop-nest path > threshold (DSP-RESOURCE monster → over-resource; use for resource, NOT for timeout)
- eff_parallel_gt {threshold:int}        : EFFECTIVE parallelism > threshold = PARALLEL factors × loops auto-fully-unrolled by an ancestor PIPELINE (a PIPE!=off loop fully unrolls its inner loops). This is the TIMEOUT-relevant size (scheduling explosion). Use THIS for the combo_cliff timeout fence; use nest_copies_gt only for DSP over-resource.
- multi_flatten_same_nest {count:int}   : >= count loops with PIPE=flatten in the same nest tree (scheduling explosion → timeout)
- ancestor_flatten_descendant_off {}    : an ancestor loop PIPE=flatten AND a descendant loop PIPE=off (inconsistent → timeout/NA)
- inner_para_ge_sibling_off {value:int} : an innermost loop PARALLEL>=value AND a sibling loop PIPE=off
- slot_value_ge {slot:str, value:int}   : point[slot] >= value     (slot is e.g. "__PARA__L3")
- slot_value_le {slot:str, value:int}   : point[slot] <= value
- slot_value_in {slot:str, values:[..]} : point[slot] in values
- and {subs:[cond,cond,...]}            : ALL sub-conditions hold (use to DEMOTE a BAD COMBINATION
                                          without down-ranking designs that use either slot alone, e.g.
                                          demote (__PARA__L0>=2 AND __PIPE__L2=flatten))
"""

SCHEMA_DOC = """\
Return STRICT JSON: a list of rule objects, nothing else. Each rule:
{
  "id": "<short_unique_id>",
  "kind": "promote" | "demote",
  "kernel": "<kernel_name>" | "*",
  "condition": { "type": <one condition type above>, ...its params },
  "rationale": "<one sentence grounded in the evidence>",
  "evidence_keys": ["<canonical_key from the bundle that motivates this rule>"]
}
promote = re-rank designs matching the condition HIGHER (they tend to be USABLE and low-latency).
demote  = re-rank designs matching the condition LOWER (they tend to time out / overflow / have no fixed
          latency). REVERSIBLE: it never removes a design, so a wrongly-demoted region is still sampled
          when locally best and self-corrects. More independent supporting failures in 'evidence_keys'
          = a stronger demote. There is NO hard `forbid`: the only hard prune is physical infeasibility on
          TWO framework-applied axes — (a) resource: copies>DSP_CAP (xcu200), and (b) synthesis
          tractability: IR_complexity (eff_parallel × ops_per_iter) > IR_MAX (designs the HLS tool can't
          build → OOM/timeout). Both are auto-applied — you do not emit them; so monster designs are
          already gone before you see the evidence (don't waste a demote on them).
"""

INSTRUCTION = """\
You are the rule generator inside FORGE (FORGE), a self-improving HLS design-space-exploration
framework. The previous round has been synthesised with REAL Vitis HLS. Learn promote/demote rewrite
rules for the next round from the diagnostics below.

STRICT POLICY (zero-leakage):
1. Use ONLY the FORGE-internal evidence below (FORGE's own synthesis). NEVER reference HARP, any external
   baseline, ground-truth corpus, oracle cycles, or hand-known answers. (Auto-rejected.)
2. Output ONLY the JSON list. No prose.

RULE-DESIGN PRINCIPLES (LOOP_PROTOCOL §4 — three tiers: PROMOTE re-ranks UP, DEMOTE re-ranks DOWN, both
REVERSIBLE and neither removes anything; the ONLY hard prune is physical infeasibility, applied
automatically — you cannot emit it. Because nothing is ever permanently walled, the old "an
over-aggressive forbid bans a good region forever" failure cannot happen; the residual risk is only
mis-ranking, which self-corrects as the demoted region keeps being sampled when locally best):
3. PROMOTE THE EXACT WINNING COMBINATION — not independent single slots. Read `pragma_signal.best_usable
   .parallelised`: it is the precise loop+factor combo of the FASTEST design. Promote THAT combo as ONE
   rule (an `and` of its slots, e.g. and[__PARA__L1>=20, __PARA__L6>=24]).
   DO NOT emit separate single-slot `slot_value_ge` promotes for two slots that BOTH appear in the winner.
   Why this is forbidden: promotes STACK multiplicatively, so `promote L1>=8` + `promote L6>=8` double-boosts
   any design that is high on BOTH — and "high on many compute loops at once" is exactly the joint-parallel
   region that EXPLODES array_partition / scheduling and TIMES OUT. Independent single-slot promotes
   silently rank the timeout cliff to the very top. A single combination promote boosts the proven-good
   point without inflating its over-aggressive neighbours. (A lone single-slot promote is fine ONLY when
   that slot is the kernel's sole parallel axis and does not co-occur with another promoted slot.)
4. DEMOTE, DON'T WALL. For a learned failure pattern, emit a DEMOTE (soft, reversible down-rank):
   - Prefer a COMBINATION (`and`) demote of the slots that CO-OCCUR in the failure — e.g.
     demote (__PARA__L5>=2 AND __PIPE__L1=flatten) — over a single-slot demote: a slot that fails with
     one partner is often GOOD with another. (A single-slot demote is allowed since it is reversible,
     but a combination is sharper and wastes less ranking.)
   - Demote only the UNCAUGHT failures (the 'covered_by' ones are already handled); be mechanism-grounded:
     read 'root_cause_hint' and demote the MECHANISM. List the failing 'evidence_keys' that motivate it —
     more independent supporting failures = a stronger demote.
5. SPARSE USABLE → lean harder on PROMOTE. With demote there is no permanent wall, but a too-aggressive
   demote still wastes ranking on a region that might be good. If this kernel has <=1 non-baseline USABLE
   design, emit mostly PROMOTE and keep any demote gentle (few evidence_keys): the optimum is probably in
   a region you have NOT sampled yet, so down-rank it only lightly.
6. CALIBRATE AGGRESSION TO ROOFLINE HEADROOM (read `roofline` FIRST — it is a zero-leakage PHYSICS prior:
   kernel compute volume / xcu200 DSP, NOT any baseline). `headroom_vs_floor` = R0_best / physical-floor =
   how far R0 is from the speed limit (an UPPER bound on room, not a reachable target):
   - compute-bound + headroom > 50× → R0 barely scratched the limit; its best is NOT an established
     structure → lean PROMOTE, explore broadly, and IGNORE a low-eff combo_cliff fence (the `COLLAPSE`
     hint means under-sampling, not a real ceiling — do NOT emit eff_parallel_gt there).
   - 10×–50× → moderate room → promote the winning combo + attack the bottleneck loop (diag), demotes sharp.
   - < 10× → R0 is already near the floor (near-optimal) → emit only GENTLE tuning, do not churn.
   - bound_type = memory → floor is LOOSE (true bind is BRAM ports, unmodelled) → headroom is INFLATED;
     discount a big number, do not over-promote on it alone.
"""

DIAG_DOC = """\
Each design carries `diag` distilled from its REAL Vitis HLS report — use it to target rules
MECHANISTICALLY (not by guessing from the pragma point):
- `diag.bottleneck` = the loop where latency concentrates: {loop, src_line, latency, pct, achieved_II,
  target_II, pipelined, trip}. The thing to attack is a bottleneck that is `pipelined:false` (not
  pipelined → latency ≈ trip×depth) or `achieved_II > target_II` (a stall). PROMOTE more parallelism /
  pipelining on THAT loop's slot.
- `diag.max_util` + `diag.bind_resource` = the binding resource and its utilisation (headroom = 1 −
  max_util). A USABLE design with LOW max_util has lots of room → its structure can be pushed harder
  (promote it, raise the factor); a design near 1.0 on `bind_resource` is at the cliff → demote pushing
  that resource.
- `root_cause_hint` names the mechanism (II violation / limited memory ports / stage explosion). Demote
  the MECHANISM; if it says 'partitioning may help', the missing transform is array_partition on that array.
- `diag.nolat` (only on NOLAT / cycles=NA designs) = the loop that lost FIXED LATENCY (the design
  synthesised but has no usable cycle count → NOT USABLE). DEMOTE the pragma combination that produced
  it — read its `pipelined`/`trip` for the cause (variable/unknown trip = data-dependent bound; or an
  un-pipelined loop over a variable-latency body).
"""

SIGNAL_DOC = """\
`pragma_signal` is a kernel-level summary of WHICH pragma drives WHICH outcome — read it FIRST, it tells
you what to promote/demote directly (so you do NOT push parallelism blindly):
- `per_slot[slot]` = the slot's value range in USABLE vs FAILED designs + a `verdict`:
  `high→FAIL` ⇒ DEMOTE that slot being high (e.g. `__PARA__L0` high → timeout);
  `parallelism here→USABLE` ⇒ PROMOTE parallelism on that slot (the kernel's good axis).
- `best_usable.parallelised` = exactly which loops+factors the FASTEST design parallelises → promote THAT
  combo as ONE `and` rule. Do NOT decompose it into per-slot promotes (they stack → over-promote the
  cliff; see principle 3).
- `combo_cliff` = the joint-parallelism boundary on the EFFECTIVE-parallelism axis (`eff_parallel` =
  PARALLEL factors × loops auto-unrolled by an ancestor PIPELINE — the timeout-relevant size):
  `usable_max_eff_parallel` (how far combined parallelism goes while still USABLE) vs `fail_eff_parallel`
  (where timeouts/crashes sit), plus a `fence_hint`. If the hint says CLEAN, emit a soft
  `eff_parallel_gt {usable_max_eff_parallel}` demote (reversible fence so the loop stops ranking
  joint-over-aggressive designs to the top). If it says NOISY (ranges overlap → timeout is NON-MONOTONE in
  eff_parallel: a low-eff design timed out while a higher-eff one passed), do NOT hard-fence — rely on the
  exact-combo promote + per-design diag instead. (NOTE: soft hint only — timeout is driven by the specific
  partition/scheduling cost, which does not perfectly track eff_parallel.)
- `util_vs_cycles` — if it says "higher util → WORSE cycles", more resource is NOT better here: promote
  the specific winning structure, do not just raise every factor.
"""


def _compact(b: dict) -> dict:
    return {
        "kernel":              b["kernel"],
        "outcome_counts":      b["outcome_counts"],
        "best_usable_cycles":  b["best_usable_cycles"],
        "roofline":            b.get("roofline"),        # physical floor / remaining room: read first to set aggression + whether to trust R0's best
        "pragma_signal":       b.get("pragma_signal"),   # kernel-level pragma→outcome correlation: read this before emitting rules
        "uncaught_failures":   b.get("uncaught_failures", []),
        "usable_designs":      [{"point": d["point"], "cycles": d["cycles"], "diag": d.get("diag")}
                                for d in b["designs"] if d["outcome"] == "USABLE"],
        "failed_designs":      [{"point": d["point"], "outcome": d["outcome"],
                                 "covered_by": d.get("covered_by", []),
                                 "root_cause_hint": d["root_cause_hint"],
                                 "diag": d.get("diag"),
                                 "canonical_key": d["canonical_key"]}
                                for d in b["designs"] if d["outcome"] != "USABLE"],
    }

def build_prompt(bundle: dict, prior_rules: list | None = None) -> str:
    parts = [INSTRUCTION, "\n## Condition DSL\n", DSL_DOC, "\n## Output schema\n", SCHEMA_DOC,
             "\n## Reading each design's `diag` (its real Vitis report)\n", DIAG_DOC,
             "\n## Reading `pragma_signal` (kernel-level — which pragma drives which outcome)\n", SIGNAL_DOC]
    if prior_rules:
        parts += ["\n## Prior rounds' rules + post-mortems (do not repeat what already works)\n",
                  json.dumps(prior_rules, indent=2, ensure_ascii=False)]
    parts += [f"\n## R0 evidence for kernel '{bundle['kernel']}'\n",
              json.dumps(_compact(bundle), indent=2, ensure_ascii=False),
              "\n\n## Emit the promote/demote rules now as a JSON list:\n"]
    return "".join(parts)

def build_prompt_for(kernel: str, prior_rules: list | None = None, evidence_dir=None) -> str:
    ed = evidence_dir or EVIDENCE_DIR
    b = json.loads((ed / f"{kernel}.json").read_text())
    return build_prompt(b, prior_rules)


if __name__ == "__main__":
    k = sys.argv[1] if len(sys.argv) > 1 else "covariance"
    p = build_prompt_for(k)
    print(p)
    sys.stderr.write(f"\n[prompt for '{k}': {len(p)} chars]\n")
