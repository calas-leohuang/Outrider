#!/usr/bin/env python3
"""llm_rulegen.py — the LLM step of each Outrider round.

For every kernel, sends the prompt that `loop/round.py prep` wrote to rules/R{n}/prompts/<kernel>.txt
(with FORGE_LLM_ROUND=1 this is the round-decision prompt from `loop/llm_round.py`) to the runtime LLM
(DeepSeek V4 Flash in the paper), unmodified. The reply is one JSON object with a diagnosis, a pool mode,
seed proposals, and rules.

Outputs in rules/R{n}/:
* proposed.json        rules of all kernels; still checked by `loop/round.py rules` (rule guardrail)
* seeds_proposed.json  proposed designs; still checked by `loop/seed_guard.py`
* diagnosis.json, pool_mode.json
* llm_raw/<kernel>.md  each raw reply, for audit

Nothing that fails to parse is guessed: the kernel is retried, then reported as failed.

Usage:
    export DEEPSEEK_API_KEY=...
    python llm_rulegen.py --round R1                 # all kernels
    python llm_rulegen.py --round R1 --kernels adi,mvt
    python llm_rulegen.py --round R1 --dry-run       # show what would be sent, no API call
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))              # make deepseek_client importable

from deepseek_client import chat, usage_summary, DeepSeekError   # noqa: E402

RULES = _HERE / "loop" / "rules"

# The model occasionally ignores the output format. Append this hard reminder on retry.
_NUDGE = ("\n\nIMPORTANT: Your previous reply could not be parsed. Reply with ONLY the JSON "
          "object described in the output contract (starting with '{' and ending with '}'). "
          "No prose, no markdown fences, no explanation.")


def extract_json_obj(text: str):
    """[looptailor] Round-decision reply = ONE JSON object {diagnosis, seed_proposals, rules}.
    Tries: whole text / ```json block / first '{' .. last '}'. Returns dict or None."""
    t = text.strip()
    cands = [t] + [m.group(1) for m in re.finditer(r"```(?:json)?\s*(.*?)```", t, re.S)]
    if "{" in t and "}" in t:
        cands.append(t[t.find("{"): t.rfind("}") + 1])
    for cand in cands:
        cand = (cand or "").strip()
        if not cand.startswith("{"):
            continue
        try:
            v = json.loads(cand)
            if isinstance(v, dict) and ("rules" in v or "seed_proposals" in v):
                v.setdefault("rules", []); v.setdefault("seed_proposals", []); v.setdefault("diagnosis", "")
                return v
        except Exception:                                        # noqa: BLE001
            continue
    return None


def extract_json_list(text: str):
    """Extract a JSON list from the reply.

    Tries in order: (1) the whole text is JSON, (2) a ```json code block,
    (3) first '[' to last ']'. Returns None if nothing parses (caller retries);
    **never guess or fabricate rules** — a fake rule in proposed.json would
    contaminate the whole round, which is worse than failing.
    """
    t = text.strip()
    for cand in (t,
                 *(m.group(1) for m in re.finditer(r"```(?:json)?\s*(.*?)```", t, re.S)),
                 t[t.find("["): t.rfind("]") + 1] if "[" in t and "]" in t else ""):
        cand = (cand or "").strip()
        if not cand.startswith("["):
            continue
        try:
            v = json.loads(cand)
            if isinstance(v, list):
                return v
        except Exception:                                        # noqa: BLE001
            continue
    return None


def run_kernel(kernel: str, prompt: str, model: str | None,
               max_tokens: int, retries: int = 3, fail_dir: Path | None = None):
    """→ (reply_object, raw_text). Raises if unparseable; caller records a failure (no silent skip).
    On failure each raw reply is saved to fail_dir/<kernel>.failed<i>.md — otherwise nothing to diagnose."""
    msg = [{"role": "user", "content": prompt}]
    raw = ""
    for i in range(retries):
        raw = chat(msg, model=model, temperature=1.0, max_tokens=max_tokens)
        obj = extract_json_obj(raw)                              # [looptailor] object first
        if obj is not None:
            return obj, raw
        rules = extract_json_list(raw)
        if rules is not None:
            return {"rules": rules, "seed_proposals": [], "diagnosis": ""}, raw
        if fail_dir is not None:
            fail_dir.mkdir(parents=True, exist_ok=True)
            (fail_dir / ("%s.failed%d.md" % (kernel, i + 1))).write_text(raw)
        msg = [{"role": "user", "content": prompt + _NUDGE}]
        why = "empty reply (reasoning consumed max_tokens)" if not raw.strip() else "could not parse the JSON reply"
        sys.stderr.write("  [%s] attempt %d: %s, retrying\n" % (kernel, i + 1, why))
    raise ValueError("still no parseable JSON reply after %d retries" % retries)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", required=True, help="R1 / R2 / ...")
    ap.add_argument("--kernels", default=None, help="comma-separated; default = all under prompts/")
    ap.add_argument("--model", default=None, help="default = deepseek_client default (deepseek-v4-flash)")
    ap.add_argument("--max-tokens", type=int, default=65536)  # [fix] reasoning and answer share this cap; 16k gets used up by reasoning -> empty reply (still billed)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    rdir = RULES / a.round
    pdir = rdir / "prompts"
    if not pdir.is_dir():
        print("%s not found — run `python loop/round.py prep --round %s` first" % (pdir, a.round))
        return 1

    files = sorted(pdir.glob("*.txt"))
    if a.kernels:
        want = {k.strip() for k in a.kernels.split(",")}
        files = [f for f in files if f.stem in want]
    if not files:
        print("no matching prompt")
        return 1

    print("round  : %s" % a.round)
    print("kernel : %d" % len(files))
    print("model  : %s" % (a.model or "deepseek-v4-flash (aligned with CoGNN config, via alias mapping)"))
    total_chars = sum(f.stat().st_size for f in files)
    print("prompt : total %.1f KB (~%d k tokens)" % (total_chars / 1024, total_chars // 4000))
    if a.dry_run:
        for f in files:
            print("  %-18s %6.1f KB" % (f.stem, f.stat().st_size / 1024))
        print("\n(dry-run, API not called)")
        return 0

    outdir = rdir / "llm_raw"
    outdir.mkdir(parents=True, exist_ok=True)
    all_rules, failed = [], []
    seeds_all, diag_all, pool_all = {}, {}, {}                                 # [looptailor]
    t0 = time.time()
    for i, f in enumerate(files, 1):
        k = f.stem
        sys.stdout.write("[%2d/%d] %-18s " % (i, len(files), k))
        sys.stdout.flush()
        # Resume support: after an interruption, load a saved parseable raw reply instead of calling the API again
        prev = outdir / ("%s.md" % k)
        if prev.is_file():
            _obj = extract_json_obj(prev.read_text())            # [looptailor]
            rules = _obj["rules"] if _obj is not None else extract_json_list(prev.read_text())
            if _obj is not None:
                seeds_all[k] = _obj.get("seed_proposals", []); diag_all[k] = _obj.get("diagnosis", ""); pool_all[k] = _obj.get("pool_mode", "")
            if rules is not None:
                for r in rules:
                    if isinstance(r, dict):
                        r.setdefault("kernel", k)
                all_rules.extend(r for r in rules if isinstance(r, dict))
                print("↻ resumed from saved reply (%d rules)" % len(rules))
                continue
        try:
            obj, raw = run_kernel(k, f.read_text(), a.model, a.max_tokens,
                                  fail_dir=outdir)
            rules = obj["rules"]                                 # [looptailor]
            seeds_all[k] = obj.get("seed_proposals", []); diag_all[k] = obj.get("diagnosis", ""); pool_all[k] = obj.get("pool_mode", "")
        except (DeepSeekError, ValueError) as e:
            print("%s" % str(e)[:110])
            failed.append(k)
            continue
        (outdir / ("%s.md" % k)).write_text(raw)
        # Fill in the kernel field (prompt is per-kernel; the model sometimes omits it)
        for r in rules:
            if isinstance(r, dict):
                r.setdefault("kernel", k)
        all_rules.extend(r for r in rules if isinstance(r, dict))
        kinds = {}
        for r in rules:
            kinds[r.get("kind", "?")] = kinds.get(r.get("kind", "?"), 0) + 1
        print("%d rules %s  seeds %d  [%s]" % (len(rules), kinds, len(seeds_all.get(k, [])),
                                                 str(diag_all.get(k, ""))[:40]))

    out = rdir / "proposed.json"
    if out.exists():                       # do not overwrite an existing one (may be hand-written); keep a backup
        bak = rdir / ("proposed.json.bak_%d" % int(t0))
        bak.write_text(out.read_text())
        print("\nbacked up previous proposed.json → %s" % bak.name)
    out.write_text(json.dumps(all_rules, ensure_ascii=False, indent=1))
    (rdir / "seeds_proposed.json").write_text(json.dumps(seeds_all, ensure_ascii=False, indent=1))   # [looptailor]
    (rdir / "diagnosis.json").write_text(json.dumps(diag_all, ensure_ascii=False, indent=1))
    (rdir / "pool_mode.json").write_text(json.dumps(pool_all, ensure_ascii=False, indent=1))   # [looptailor] LLM fill-slot mode
    print("proposals : %d kernels, %d designs → seeds_proposed.json (checked next by loop/seed_guard.py)" %
          (len(seeds_all), sum(len(v) for v in seeds_all.values())))

    print("\n" + "=" * 60)
    print("wrote : %s  (%d rules)" % (out, len(all_rules)))
    print("usage : %s" % usage_summary())
    print("time  : %.1f min" % ((time.time() - t0) / 60))
    if failed:
        print("%d kernels failed: %s" % (len(failed), ", ".join(failed)))
        print("  These kernels get NO new rules this round — monotone accumulation guarantees no regression, but report it honestly.")
    print("\nNext: python loop/round.py rules --round %s   (guardrail validation)" % a.round)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
