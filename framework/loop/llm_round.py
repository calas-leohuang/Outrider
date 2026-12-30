#!/usr/bin/env python3
"""llm_round.py — [looptailor] per-round, per-kernel LLM decision prompt (final LoopTailor arm).

The runtime LLM replaces the algorithmic feedback channels of the earlier arm (winner lever-stacking,
probe classifier, weak-anchor/refinement decisions). Each round it receives ONLY this kernel's own
evidence (zero leakage) and returns a strict JSON object:

    {"diagnosis": "...", "seed_proposals": [{point, strategy, rationale}, ...], "rules": [...]}

`seed_proposals` are complete pragma assignments that will be REALLY synthesized (after the guard rails in
seed_guard.py); `rules` keep the existing promote/demote DSL. The paradigm the researcher specifies =
the evidence sections + the strategy menu + the output contract below.

    python loop/llm_round.py <kernel> --round R2     # print the prompt
"""
from __future__ import annotations
import json, os, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(ROOT))
import prompt as _rule_prompt                                          # noqa: E402  (existing rule prompt pieces)

FORGE_DIR = ROOT / "forge"
DB_PATH = FORGE_DIR / "forge.sqlite"
BUDGET_PER_KERNEL = 50
N_PROPOSALS = int(os.environ.get("FORGE_LLM_N_SEEDS", "5"))

STRATEGY_MENU = """\
## Strategy menu (pick per your diagnosis; justify every proposal from the evidence above)
S1 lever-stacking  : take the current best and push ONE more slot to its maximum legal value.
                     Use when a single lever (see probe gains) already paid off (>= ~1.8x) and the best
                     is not yet saturated. Prefer the slot with the largest remaining jump.
S2 structural family: propose a design from a DIFFERENT coupling family — e.g. all loops of one nesting
                     path (or one depth) parallelised together, or a pipeline-group flatten (several PIPE
                     slots = flatten). Use when no single lever helps, or when the best's structure looks
                     wrong (deep multi-loop restructuring needed).
S3 local refinement: 1-coordinate neighbours of the best (move ONE factor up/down one legal step, or
                     toggle ONE pipeline slot). Use when near the roofline floor, when headroom is low,
                     or in the last rounds.
S4 re-explore      : a structurally different region than the best. Use when the best is a weak anchor:
                     high headroom vs the floor AND many timeouts/overflows around it.
Rules of thumb (from real synthesis): parallelism only pays on compute-bound kernels (see roofline
bound_type); flatten of an outer pipeline usually realises inner parallelism; resource overflow and
timeouts come from stacking large factors on several nested loops at once.
META-RULE (non-additivity): marginal single-lever evidence does NOT determine joint effects — a
loop GROUP whose individual levers each measured NEGATIVE can still be the global winner when
opened together (measured fact on this toolchain), and a single toggle with no prior signal can
unlock >10x. Therefore: never rule out an untested structural-family menu item on single-lever
evidence alone, and when progress stalls, SWEEP the neighbour menu instead of re-arguing. Each
round one untested menu item is force-synthesized as a coverage probe; treat its real result as
ground truth that overrides your expectations.
"""

OUTPUT_CONTRACT = """\
## Output contract — return ONE strict JSON object, nothing else
{
  "diagnosis": "<ladder|valley|collapse|near-optimal> — one sentence why, citing evidence",
  "pool_mode": "refine|explore|mixed",           // how the OTHER half of this round's slots (picked by the
                                                   // predictor-screened candidate pool) should be filled:
                                                   // refine = only candidates structurally near this kernel's
                                                   // own fast designs; explore = only structurally distant
                                                   // candidates (farthest-first); mixed = half/half
  "seed_proposals": [
    {"point": {<EVERY slot name>: <value>},        // complete assignment; ints for __PARA__/__TILE__,
                                                   // "off" | "" | "flatten" for __PIPE__
     "strategy": "S1|S2|S3|S4",
     "rationale": "<one sentence grounded in the evidence>"},
    {"family": "F3",                               // OR, for S2: pick an id from the structural-family
     "strategy": "S2",                             // menu above — it expands to that complete design.
     "rationale": "..."},                          // Prefer this form for S2: the menu is enumerated
                                                   // systematically and already legal + feasible.
    {"neighbour": "N5",                            // OR, for S3: pick an id from the neighbour menu —
     "strategy": "S3",                             // one proposal per picked neighbour; picking several
     "rationale": "sweep"}                         // Ns sweeps the best's neighbourhood in one decision.
  ],                                               // 1..%d proposals, structurally distinct
  "rules": [ <promote/demote rule objects exactly as specified in the rule schema above> ]
}
HARD CONSTRAINTS: every proposal must give a value for EVERY slot; values must be legal under the
option expressions (including cross-slot constraints); never propose a design that is already in the
synthesized list; proposals violating any of these are rejected by a validator and waste your slots.
""" % N_PROPOSALS


def _ds(kernel):
    from egraph_pragma_merlin.egraph_builder import locate_ds_config
    from egraph_pragma_merlin.ds_config_loader import load_ds_config
    return load_ds_config(locate_ds_config(kernel), benchmark_name=kernel)


def design_space_text(kernel: str) -> str:
    ds = _ds(kernel)
    lines = ["## Design space (slot: default; legal options as a Python expression over other slots)"]
    for name, spec in sorted(ds.slots.items()):
        lines.append(f"- {name}: default={spec.default!r}; options={spec.options_expr}")
    return "\n".join(lines)


def nest_text(kernel: str) -> str:
    try:
        from egraph_pragma_merlin.feasibility import nest_paths_trips
        from egraph_pragma_merlin.roofline import floor_info
        paths = nest_paths_trips(kernel)
        fi = floor_info(kernel) or {}
    except Exception as e:                                             # noqa: BLE001
        return f"## Loop nests\n(unavailable: {e})"
    out = ["## Loop nests (outer → inner, with trip counts); a slot __PARA__Lk / __PIPE__Lk / __TILE__Lk refers to loop Lk"]
    for loops, trips in paths:
        out.append("- " + " > ".join(f"{l}(trip {t})" for l, t in zip(loops, trips)))
    if fi:
        out.append(f"Roofline: bound_type={fi.get('bound')}, compute_floor_cycles={fi.get('floor')}, "
                   f"arithmetic-intensity reuse={fi.get('reuse')}")
    return "\n".join(out)


def _db_results(kernel: str):
    """{canonical_key: (cycles|None, ret_code, max_util)} from this arm's own DB only."""
    res = {}
    if not DB_PATH.is_file():
        return res
    con = sqlite3.connect(DB_PATH)
    for ck, pc, rc, vb, vd, vl, vf in con.execute(
            "select canonical_key, perf_cycles, ret_code, util_BRAM, util_DSP, util_LUT, util_FF "
            "from synth_results where kernel=?", (kernel,)):
        utils = [u for u in (vb, vd, vl, vf) if u is not None]
        mu = max(utils) if utils else None
        ok = bool(pc) and (mu is None or mu <= 1.0)
        res[ck] = (pc if ok else None, rc if ok else ("OVERFLOW" if pc else rc), mu)
    return res


def _copies(kernel: str, pt: dict):
    """[looptailor] quantified cost signal: deepest-path unroll product of a design."""
    try:
        from egraph_pragma_merlin.feasibility import max_nest_copies
        return max_nest_copies(kernel, {k: (1 if v in ("NA", "") else v) for k, v in pt.items()})
    except Exception:                                              # noqa: BLE001
        return None


def lessons_text(kernel: str, round_tag: str, res: dict) -> str:
    """[looptailor] cross-round causal-lesson feedback (FPGAgent-style error pool, zero new state):
    for every PRIOR round, replay the LLM's own diagnosis + pool_mode verbatim and attach the REAL
    outcome of each of its accepted proposals. Without this the model re-derives 'why did that fail'
    from raw facts every round and repeats causal mistakes (measured: kernels kept over-stacking the
    same direction for three rounds). Everything comes from files this arm already writes — no leakage, no new state."""
    n = int(round_tag.lstrip("Rr"))
    out = []
    for r in range(1, n):
        rdir = HERE / "rules" / f"R{r}"
        try:
            diag = json.loads((rdir / "diagnosis.json").read_text()).get(kernel, "")
            pm = json.loads((rdir / "pool_mode.json").read_text()).get(kernel, "")
            seeds = json.loads((rdir / "seeds_validated.json").read_text()).get(kernel, [])
        except FileNotFoundError:
            continue
        if not (diag or seeds):
            continue
        out.append(f"R{r} — your diagnosis then: \"{diag}\" (pool_mode={pm})")
        for s in seeds:
            c = res.get(s["canonical_key"])
            outcome = (f"{int(c[0])} cycles, max util {c[2]:.0%}" if c and c[0] and c[2] is not None
                       else f"{int(c[0])} cycles" if c and c[0] else (c[1] if c else "not synthesized"))
            nz = {k: v for k, v in s["point"].items() if str(v) not in ("1", "NA", "off")}
            out.append(f"  - [{s.get('strategy', '?')}] {json.dumps(nz, separators=(',', ':'))[:80]} → {outcome}")
    if not out:
        return ""
    return ("## Your previous rounds' decisions and what REALLY happened\n"
            "Check your past causal claims against these outcomes before deciding: keep what was\n"
            "confirmed, and do NOT repeat a strategy whose outcome refuted its rationale.\n" + "\n".join(out))


def rejected_text(kernel: str, round_tag: str) -> str:
    """[looptailor] show the LLM its own proposals the guard rejected last round, with reasons —
    without this it re-proposed already-synthesized/over-limit points dozens of times."""
    n = int(round_tag.lstrip("Rr"))
    f = HERE / "rules" / f"R{n - 1}" / "seeds_rejected.json"
    if not f.is_file():
        return ""
    rows = json.loads(f.read_text()).get(kernel) or []
    if not rows:
        return ""
    out = [f"## Your R{n - 1} proposals the validator REJECTED (do not repeat these mistakes)"]
    for r in rows[:6]:
        nz = {k: v for k, v in (r.get("point") or {}).items() if str(v) not in ("1", "NA", "off")}
        out.append(f"- {json.dumps(nz, separators=(',', ':'))[:80]} → {'; '.join(r.get('_rejected_because', []))[:110]}")
    return "\n".join(out)


def probe_text(kernel: str, res: dict) -> str:
    cat = FORGE_DIR / "designs_round0_forge.json"
    if not cat.is_file():
        return ""
    rows = [d for d in json.loads(cat.read_text()) if d["kernel"] == kernel]
    tag = lambda d: d.get("origin_tag") or d.get("v2_tag") or ""
    base = next((d for d in rows if tag(d) == "baseline"), None)
    probes = [d for d in rows if tag(d).startswith("probe:")]
    if not base or not probes:
        return ""
    b = res.get(base["canonical_key"], (None,))[0]
    out = ["## Round-0 single-lever probes (real synthesis; gain = baseline cycles / probe cycles)"]
    out.append(f"- baseline (all defaults): {int(b) if b else 'not usable'} cycles")
    for d in probes:
        c = res.get(d["canonical_key"], (None, "?"))
        if c[0] and b:
            out.append(f"- {tag(d)[6:]}: {int(c[0])} cycles (gain {b / c[0]:.2f}x)")
        else:
            out.append(f"- {tag(d)[6:]}: {c[1]}")
    return "\n".join(out)


def history_text(kernel: str, round_tag: str, res: dict) -> str:
    n = int(round_tag.lstrip("Rr"))
    seen, best, rows = 0, None, []
    out = ["## Everything synthesized so far for this kernel (own runs; cycles or failure).",
           "## copies = deepest-path unroll product (the parallelism the design asks for): compare a failed",
           "## design's copies with the best OK design's to see HOW FAR past the wall it went."]
    for r in range(n):
        cat = FORGE_DIR / f"designs_round{r}_forge.json"
        if not cat.is_file():
            continue
        for d in json.loads(cat.read_text()):
            if d["kernel"] != kernel:
                continue
            seen += 1
            c = res.get(d["canonical_key"])
            pt = {k: v for k, v in d["pragma_dict"].items()}
            cp = _copies(kernel, pt)
            rows.append((r, pt, c, cp))
            if c and c[0] and (best is None or c[0] < best[0]):
                best = (c[0], pt, r)
    best_cp = _copies(kernel, best[1]) if best else None
    for r, pt, c, cp in rows:
        cps = f", copies={cp}" if cp else ""
        if c and c[0]:
            u = f", max util {c[2]:.0%}" if c[2] is not None else ""
            out.append(f"- R{r} {json.dumps(pt, separators=(',', ':'))} → {int(c[0])} cycles{u}{cps}")
        else:
            ratio = f" ({cp / best_cp:.1f}x the best-OK design's copies)" if cp and best_cp else ""
            out.append(f"- R{r} {json.dumps(pt, separators=(',', ':'))} → {c[1] if c else 'not synthesized'}{cps}{ratio}")
    left = max(0, BUDGET_PER_KERNEL - seen)
    head = [f"Round {round_tag}; designs synthesized so far: {seen}; budget left: {left} of {BUDGET_PER_KERNEL} "
            f"(this round: 10 — up to {N_PROPOSALS} are your seed proposals, the rest are filled from the "
            f"predictor-screened candidate pool in the pool_mode you choose)."]
    if best:
        head.append(f"CURRENT BEST: {int(best[0])} cycles (found in R{best[2]}): "
                    f"{json.dumps(best[1], separators=(',', ':'))}")
    else:
        head.append("CURRENT BEST: none usable yet (collapse — find any feasible structure first)")
    return "\n".join(head) + "\n" + "\n".join(out)


def build_prompt_for(kernel: str, round_tag: str, prior_rules=None, evidence_dir=None) -> str:
    """Full round prompt = role + evidence (space, nests, probes, history, last-round diagnostics
    with the existing DSL docs) + strategy menu + output contract."""
    res = _db_results(kernel)
    ed = evidence_dir or (FORGE_DIR / f"r{int(round_tag.lstrip('Rr')) - 1}_evidence")
    bundle = json.loads((Path(ed) / f"{kernel}.json").read_text())
    role = (f"You are the {round_tag} decision maker of LoopTailor, a self-improving HLS design-space "
            f"exploration loop, for kernel '{kernel}'. Your seed proposals will be REALLY synthesized with "
            f"Vitis HLS (30-minute cap, xcu200). Reason only from the evidence below (this kernel's own "
            f"runs); never use outside knowledge of published results.\n")
    # [looptailor] structural-family menu: enumerated breadth for S2, persisted for seed_guard
    import family_menu as _fm
    menu = _fm.build_menu(kernel, _ds(kernel), set(res.keys()))
    _fm.save_menu(kernel, menu, HERE / "rules" / round_tag)
    # [looptailor] MULTI-ANCHOR neighbour menu (layer-3 evidence collection).
    #   Scanning only the current best's neighbourhood and got anchor-locked on gemm-p: its best
    #   sat in a basin (outer loop parallelized) where a cross-slot constraint makes the winning
    #   pipeline toggle ILLEGAL — while the same toggle is legal one step from the strongest probe.
    #   Neighbourhood scans are anchor-dependent, so enumerate around several diverse anchors:
    #   (1) the global best, (2) the best single-lever probe design, (3) the best design of each
    #   structurally distinct parallel-loop set (up to 2 more). Entries carry their anchor label.
    import neighbour_menu as _nm
    nb = []
    n_r = int(round_tag.lstrip("Rr"))
    cand = []                                              # (cycles, point) feasible designs so far
    probes = []
    for r in range(n_r):
        cat = FORGE_DIR / f"designs_round{r}_forge.json"
        if not cat.is_file():
            continue
        for d in json.loads(cat.read_text()):
            if d["kernel"] != kernel:
                continue
            c = res.get(d["canonical_key"])
            if c and c[0]:
                cand.append((c[0], d["pragma_dict"]))
                if str(d.get("origin_tag") or d.get("v2_tag") or "").startswith("probe:"):
                    probes.append((c[0], d["pragma_dict"]))
    if cand:
        cand.sort(key=lambda x: x[0])
        anchors = [("best", cand[0][1])]
        if probes:
            probes.sort(key=lambda x: x[0])
            anchors.append(("probe", probes[0][1]))
        def _sig(pt):
            return frozenset(s for s, v in pt.items()
                             if s.startswith("__PARA__") and str(v) not in ("1", "NA"))
        seen_sigs = {_sig(a[1]) for a in anchors}
        for cyc, pt in cand:                               # best of each new structure, up to 2 more
            if _sig(pt) not in seen_sigs:
                seen_sigs.add(_sig(pt))
                anchors.append(("alt-structure", pt))
            if len(anchors) >= 4:
                break
        seen_ck, merged = set(), []
        for label, apt in anchors:
            for e in _nm.build_menu(kernel, apt, set(res.keys()) | seen_ck):
                seen_ck.add(e["canonical_key"])
                e["anchor"] = label
                merged.append(e)
        for i, e in enumerate(merged):
            e["id"] = f"N{i + 1}"
        nb = merged
        _nm.save_menu(kernel, nb, HERE / "rules" / round_tag)
    rej = rejected_text(kernel, round_tag)
    les = lessons_text(kernel, round_tag, res)
    parts = [role,
             "\n", design_space_text(kernel),
             "\n\n", nest_text(kernel),
             "\n\n", probe_text(kernel, res),
             "\n\n", history_text(kernel, round_tag, res),
             ("\n\n" + les) if les else "",
             ("\n\n" + rej) if rej else "",
             ("\n\n" + _fm.menu_text(menu)) if menu else "",
             ("\n\n" + _nm.menu_text(nb)) if nb else "",
             f"\n\n## Last-round diagnostics for '{kernel}' (real Vitis reports)\n",
             json.dumps(_rule_prompt._compact(bundle), indent=1, ensure_ascii=False),
             "\n\n## Reading each design's `diag`\n", _rule_prompt.DIAG_DOC,
             "\n## Reading `pragma_signal`\n", _rule_prompt.SIGNAL_DOC,
             "\n", STRATEGY_MENU,
             "\n## Rule DSL (for the 'rules' field)\n", _rule_prompt.DSL_DOC,
             "\n## Rule schema\n", _rule_prompt.SCHEMA_DOC]
    if prior_rules:
        parts += ["\n## Prior rounds' rules (do not repeat what already works)\n",
                  json.dumps(prior_rules, indent=1, ensure_ascii=False)]
    parts += ["\n", OUTPUT_CONTRACT, "\n## Emit the JSON object now:\n"]
    return "".join(parts)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("kernel"); ap.add_argument("--round", default="R1")
    a = ap.parse_args()
    p = build_prompt_for(a.kernel, a.round)
    print(p); sys.stderr.write(f"\n[prompt for '{a.kernel}' {a.round}: {len(p)} chars]\n")
