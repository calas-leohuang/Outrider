"""Recompute the TCAD tables and the data points in Figs. 6 and 7."""

import argparse
import csv
from collections import Counter, defaultdict
from math import inf, log, isfinite
from statistics import geometric_mean as gm, median
from pathlib import Path

if __package__:
    from .measurements import BASELINES, MAIN, VARIANTS, FILES, Space, load_run, pairs, read, rows
else:
    from measurements import BASELINES, MAIN, VARIANTS, FILES, Space, load_run, pairs, read, rows


def check(ok, message):
    if not ok:
        raise ValueError(message)


def write(name, header, records):
    with (output / (name + ".csv")).open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        for row in records:
            writer.writerow(["" if v == inf else v for v in row])


def implementation(runs, best):
    status, distinct, met = {}, {}, defaultdict(set)
    for r in rows("implementation.csv"):
        k, m, key = r["kernel"], r["method"], r["canonical_key"]
        check(runs[m][k][key] == best[m][k] == int(r["paper_cycles"]) == float(r["csynth_cycles"]),
              f"Unexpected P&R selection for {k}, {m}")
        s = r["reviewed_status"]
        status[m, k] = s
        check(distinct.setdefault((k, key), s) == s, "Conflicting route outcomes")
        if s == "met":
            met[m].add(k)
    check(len(status) == 66 and len(distinct) == 57, "Implementation coverage")
    times = rows("route_times.csv")
    durations = [int(r["place_s"]) + int(r["route_s"]) for r in times]
    check(len(durations) == 46, "Missing route times")
    print("P&R:", dict(Counter(distinct.values())), "hours", round(sum(durations)/3600, 3),
          "median minutes", round(median(durations)/60, 2), "max hours", round(max(durations)/3600, 2))
    return met


def proposals(kernels, catalogs):
    summary, reasons, skipped = [], Counter(), Counter()
    for r in range(1, 5):
        folder = f"rules/looptailor/R{r}/"
        before, rejected, accepted, rules = [read(folder + x + ".json") for x in
                                            ["seeds_proposed", "seeds_rejected", "seeds_validated", "rules"]]
        evaluated = Counter((d["kernel"], d["canonical_key"]) for d in catalogs[r]
                            if d["origin_tag"].startswith("llm:"))
        valid = Counter((k, d["canonical_key"]) for k in kernels for d in accepted.get(k, []))
        check(not (evaluated - valid), "Unmatched LLM design")
        for k in kernels:
            n = len(before[k])
            check(len(read(folder + f"llm_raw/{k}.md")["seed_proposals"]) == n <= 5, "Reply mismatch")
            check(n == len(rejected.get(k, [])) + len(accepted.get(k, [])), "Gate mismatch")
            for d in rejected.get(k, []):
                reason = d["_rejected_because"][0]
                group = next((v for p, v in [("physical guard", "physical"), ("already synt", "duplicate"),
                              ("dominates a", "dominance"), ("__", "illegal")] if reason.startswith(p)), None)
                check(group, reason)
                reasons[group] += 1
        for k, _ in (valid - evaluated).elements():
            skipped[k] += 1
        n = sum(map(len, before.values()))
        summary.append([r, n, n-valid.total(), valid.total(), evaluated.total(), len(rules)])
    write("proposals", ["round", "proposed", "rejected", "accepted", "evaluated", "rules_in_snapshot"], summary)
    print("Proposals:", sum(r[1] for r in summary), dict(reasons), "skipped", dict(skipped),
          "evaluated", sum(r[4] for r in summary), "final rules", summary[-1][-1])
    check([sum(r[j] for r in summary) for j in range(1, 5)] == [300, 33, 267, 257], "Proposal totals")
    check(summary[-1][-1] == 273, "Rule count")


def progress(kernels, catalogs, runs, best):
    prev = dict.fromkeys(kernels, inf)
    trace, gains = [], Counter()
    first = {}
    history = []
    for r, batch in enumerate(catalogs):
        for k in kernels:
            choices = [(runs[MAIN][k][d["canonical_key"]], d) for d in batch if d["kernel"] == k]
            if not choices:
                continue
            c, d = min(choices, key=lambda pair: pair[0])
            if c >= prev[k]:
                continue
            source = "initial" if not r else d["origin_tag"].split(":")[0]
            channel = {"quota": "hedge", "llm": "LLM", "pool": "GNN", "initial": "round 0"}[source]
            gain = log(prev[k] / c) if r else 0
            gains[channel] += gain
            first[k] = channel
            prev[k] = c
            trace.append([k, r, c, channel, gain, d["canonical_key"]])
        history.append(prev.copy())
    check(history[-1] == best[MAIN], "Round catalog coverage")
    write("fig7", ["kernel", "round", "best_cycles", "channel", "log_gain", "key"], trace)
    print("First to final minimum:", dict(Counter(first.values())))
    print("Shares of log gain:", {k: round(100*v/gains.total(), 2) for k,v in gains.items() if v})
    print("Improvement over round 0:", round(gm(history[0][k]/prev[k] for k in kernels), 4))
    return history


def harp_replay(solved, logged, cycles, history):
    """Replay only measured candidates, keeping the full-budget cohort fixed."""
    candidates = defaultdict(list)
    for d in read("catalogs/designs_harp_cognn20_top50.json"):
        candidates[d["kernel"]].append(d)
    ranked = {}
    for k in solved:
        batch = sorted(candidates[k], key=lambda d: d["harp_rank"])
        check([d["canonical_key"] for d in batch] == logged[k], f"HARP log order: {k}")
        check(all(d["harp_pred_perf"] is not None and isfinite(d["harp_pred_perf"])
                  for d in batch), f"HARP prediction missing: {k}")
        # The model predicts log speedup. Ties retain their logged order.
        ranked[k] = [d["canonical_key"] for d in
                     sorted(batch, key=lambda d: -d["harp_pred_perf"])]
    records = []
    for i in (3, 4):
        cap = 10 * (i + 1)
        ratios = []
        for k in solved:
            out = history[i][k]
            prefix = min(cycles[k][key] for key in logged[k][:cap])
            replay = min(cycles[k][key] for key in ranked[k][:cap])
            check(all(isfinite(x) and x > 0 for x in (out, prefix, replay)),
                  f"Unsolved HARP comparison: {k} at {cap}")
            if cap == 50:
                check(prefix == replay == min(cycles[k].values()), f"HARP final: {k}")
            records.append([cap, k, out, prefix, replay, prefix/out, replay/out])
            ratios.append((prefix/out, replay/out))
        print(f"HARP at {cap} (logged, predicted fastest first):",
              *(round(gm(column), 4) for column in zip(*ratios)))
    write("harp_budget", ["cap", "kernel", "Outrider_cycles", "HARP_logged_cycles",
                          "HARP_ranked_cycles", "speedup_logged", "speedup_ranked"], records)


def main():
    spaces = {k: Space(s) for k, s in read("slot_options.json").items()}
    kernels = sorted(spaces)
    write("table1", ["kernel", "loops", "slots", "space"],
          [[k, s.loops, len(s.names), s.size()] for k, s in spaces.items()])
    runs, cost = {}, []
    overhead = {r["method"]: r for r in rows("overhead_hours.csv")}
    for m in FILES:
        data, times = load_run(m, kernels)
        runs[m] = data
        hours = sum(min(t, 1800) for t in times) / 3600
        if m in overhead:
            extra = [overhead[m][field] for field in ("LLM", "generation", "combined")]
            estimate = hours / 5 + sum(float(t) for t in extra if t)
            cost.append([m, len(times), sum(t > 1800 for t in times), hours, hours*60/len(times),
                         *extra, estimate])
    write("table4", ["method", "distinct", "timeouts", "hours", "min_per_design", "LLM_h",
                     "generation_h", "combined_h", "estimated_wall_h"], cost)
    methods = [*BASELINES, MAIN]
    best = {m: {k: min(d.values()) for k,d in run.items()} for m,run in runs.items()}
    fastest = {k: min(best[m][k] for m in methods) for k in kernels}
    write("table2", ["kernel", *methods], [[k, *(best[m][k] for m in methods)] for k in kernels])
    wins = sum(best[MAIN][k] == fastest[k] for k in kernels)
    sole = sum(best[MAIN][k] < min(best[m][k] for m in BASELINES) for k in kernels)
    check((wins, sole) == (12, 5), "Main results")
    print("Outrider best or tied:", wins, "outright:", sole)
    ablations = []
    for v in VARIANTS:
        ratios = [best[v][k] / best[MAIN][k] for k in kernels]
        ablations.append([v, gm(ratios), sum(c > 1.05 for c in ratios), sum(c < 1/1.05 for c in ratios),
                          sum(best[v][k] <= min(best[m][k] for m in BASELINES) for k in kernels),
                          gm(best["LLM-DSE"][k]/best[v][k] for k in kernels), max(ratios), 1/min(ratios)])
    write("table3", ["variant", "ratio", "slower", "faster", "best_or_tied", "vs_LLM-DSE",
                     "largest_slowdown", "largest_speedup"], ablations)
    catalogs = [read(f"catalogs/looptailor_round{r}.json") for r in range(5)]
    proposals(kernels, catalogs)
    history = progress(kernels, catalogs, runs, best)
    met = implementation(runs, best)
    order = read("proposal_order.json")
    comparisons, curves = [], []
    for m, code in zip(BASELINES, ["HARP", "LLMMH", "LLMDSE"]):
        for k in kernels:
            check(set(order[code][k]) - {None} == set(runs[m][k]), f"Request order: {m} {k}")
        solved = [k for k in kernels if isfinite(best[m][k])]
        if m == "HARP":
            harp_replay(solved, order[code], runs[m], history)
        routed = sorted(met[m] & met[MAIN])
        def ratio(keys):
            return gm(best[m][k] / best[MAIN][k] for k in keys)
        comparisons.append([m, len(solved), ratio(solved), len(routed), ratio(routed), " ".join(routed)])
        print(m, "HLS and 100 MHz:", len(solved), round(ratio(solved), 4), len(routed), round(ratio(routed), 4))
        for i, h in enumerate(history):
            cap = 10*(i+1)
            so_far = {k: min((runs[m][k][key] for key in order[code][k][:cap] if key), default=inf)
                      for k in solved}
            same = [k for k in solved if isfinite(so_far[k])]
            curves.append([m, cap, len(solved), gm(h[k]/fastest[k] for k in solved),
                           gm(best[m][k]/fastest[k] for k in solved), gm(best[m][k]/h[k] for k in solved),
                           len(same), gm(so_far[k]/h[k] for k in same) if same == solved else ""])
    write("table5", ["baseline", "HLS_n", "HLS_speedup", "paired_n", "paired_speedup", "paired_kernels"], comparisons)
    write("fig6", ["baseline", "cap", "n", "Outrider_normalized", "baseline_final_normalized",
                   "vs_final", "baseline_solved_at_cap", "equal_cap_speedup"], curves)
    strict = {m: {k: {key: c for key, c in data.items() if spaces[k].legal(key)}
                  for k, data in run.items()} for m,run in runs.items()}
    write("slot_checks", ["kernel", "method", "violations", "original", "filtered"],
          [[k,m,len(runs[m][k])-len(strict[m][k]),best[m][k],min(strict[m][k].values(),default=inf)]
           for k in kernels for m in FILES])
    filtered = {m: {k: min(d.values(), default=inf) for k, d in arm.items()} for m, arm in strict.items()}
    comparison = []
    for label, scores in [("original", best), ("Outrider only", {**best, MAIN: filtered[MAIN]}),
                          ("all methods", filtered)]:
        n = sum(scores[MAIN][k] <= min(scores[m][k] for m in BASELINES) for k in kernels)
        for m in BASELINES:
            cohort = [k for k in kernels if isfinite(scores[m][k]) and isfinite(scores[MAIN][k])]
            comparison.append([label, n, m, len(cohort), gm(scores[m][k]/scores[MAIN][k] for k in cohort)])
    write("sensitivity", ["filter", "best_or_tied", "baseline", "n", "speedup"], comparison)
    observations = []
    for label, sample in [("original", runs), ("filtered", strict)]:
        counts = [pairs([sample[m][k] for m in methods]) for k in kernels]
        observations.extend([[label,k,*d] for k,d in zip(kernels, counts)])
        totals = list(map(sum, zip(*counts)))
        print(label, "pairs, adverse, both:", totals)
        check(totals[:2] == ([2467, 479] if label == "original" else [1732, 325]), "Pair counts")
    write("pairs", ["sample", "kernel", "pairs", "adverse", "both"], observations)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("analysis"))
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    main()
