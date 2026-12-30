"""Read the archived search records. No toolchain or external services required."""

import csv
import json
import sqlite3
from functools import lru_cache
from itertools import combinations
from math import inf
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[1] / "results"
BASELINES = {"HARP": "harp_cognn20", "ECoGNNs-LLMMHs": "cognns_llmmh", "LLM-DSE": "llmdse"}
VARIANTS = {
    "w/o joint-effect defense": "ablation_wo_coverage",
    "bare LLM loop": "llm_round_decisions",
    "w/o GNN": "ablation_wo_predictor",
    "w/o LLM": "no_llm",
    "smaller LLM": "qwen3.5-27b",
}
MAIN = "Outrider"
FILES = {**BASELINES, MAIN: "looptailor", **VARIANTS}


def read(name):
    return json.loads((RESULTS / name).read_text(encoding="utf8"))


def rows(name):
    with (RESULTS / name).open(newline="") as f:
        return list(csv.DictReader(f))


class Space:
    """Conditional domains in dependency order. No expression evaluation."""

    def __init__(self, records):
        self.names = [r["slot"] for r in records]
        self.parents = [tuple(self.names.index(p) for p in r["parents"]) for r in records]
        self.domain = [{tuple(key): values for key, values in r["choices"]} for r in records]
        self.loops = len({s.split("__")[-1] for s in self.names})

    def size(self):
        # Retain only assignments that can still affect a later slot.
        live = [sorted({j for deps in self.parents[i:] for j in deps if j < i})
                for i in range(len(self.names) + 1)]

        @lru_cache(None)
        def total(i, state):
            if i == len(self.names):
                return 1
            assigned = dict(zip(live[i], state))
            key = tuple(assigned[p] for p in self.parents[i])
            count = 0
            for value in self.domain[i][key]:
                assigned[i] = value
                count += total(i + 1, tuple(assigned[j] for j in live[i + 1]))
            return count

        return total(0, ())

    def legal(self, key):
        raw = dict(part.rsplit("-", 1) for part in key.split("."))
        if set(raw) != set(self.names):
            return False
        point = [("" if raw[s] == "NA" else raw[s]) if s.startswith("__PIPE__")
                 else int(raw[s]) for s in self.names]
        return all(point[i] in self.domain[i].get(tuple(point[j] for j in parents), ())
                   for i, parents in enumerate(self.parents))


def load_run(name, kernels):
    path = RESULTS / "db" / (FILES[name] + ".sqlite")
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    cycles = {k: {} for k in kernels}
    elapsed = []
    try:
        for k, key, c, util, t in db.execute("""
            SELECT kernel, canonical_key, perf_cycles,
                   max(util_LUT,util_FF,util_BRAM,util_DSP), eval_time_s FROM synth_results
        """):
            feasible = c and c > 0 and util is not None and util <= 1 and t <= 1800
            cycles[k][key] = int(c) if feasible else inf
            elapsed.append(t)
    finally:
        db.close()
    return cycles, elapsed


def pairs(arms):
    """Join identical points, then test both paths between feasible endpoints."""
    values = {}
    for arm in arms:
        for key, latency in arm.items():
            slots = tuple(sorted(key.split(".")))
            if values.setdefault(slots, latency) != latency:
                raise ValueError("Conflicting observations for " + key)
    feasible = sorted((c, s) for s, c in values.items() if c < inf)
    total = adverse = both = 0
    for (fast, b), (slow, a) in combinations(feasible, 2):
        if 100 * slow <= 105 * fast:
            continue
        changed = [i for i in range(len(a)) if a[i] != b[i]]
        if len(changed) != 2:
            continue
        single = [values.get(a[:i] + (b[i],) + a[i+1:]) for i in changed]
        if None in single:
            continue
        bad = sum(100 * c > 105 * slow for c in single)
        total += 1
        adverse += bad >= 1
        both += bad == 2
    return total, adverse, both
