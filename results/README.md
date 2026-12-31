# Reading the measurements

Each SQLite file contains one table, `synth_results`. Its primary key is
`(kernel, canonical_key)`. A key records every pragma setting in sorted order.
The archived databases contain just the 19 kernels used for the cycle comparison.
Run times are in seconds, and utilization is a fraction of device capacity.

| Database in `db/` | Search |
| --- | --- |
| looptailor.sqlite | Outrider |
| harp_cognn20.sqlite | HARP |
| cognns_llmmh.sqlite | ECoGNNs-LLMMHs |
| llmdse.sqlite | LLM-DSE, final run |
| ablation_wo_coverage.sqlite | (i) Without the joint-effect defense |
| llm_round_decisions.sqlite | (ii) Bare LLM loop |
| ablation_wo_predictor.sqlite | (iii) Without the GNN |
| no_llm.sqlite | (iv) Without the LLM |
| qwen3.5-27b.sqlite | (v) Qwen3.5-27B |

## Design selection

A feasible design has a positive fixed cycle count, a synthesis time of at
most 1,800 seconds, and LUT, FF, DSP and BRAM use within capacity. This check
uses HLS estimates. The 80% prediction screen in the GNN pool applies only
during search.

`proposal_order.json` records baseline requests in budget order. Entries
can repeat. For LLM-DSE, the final searches made 892 requests and produced
873 distinct recorded configurations. We matched the last run's result rows
to the synthesis database and excluded 25 configurations from older runs on
`gesummv` and `jacobi-2d`. The latter search stopped after request 49.
For requests 42–49 we matched logged start times and configuration prefixes.
Request 48 has no recoverable measurement and remains null. It consumes one
request and cannot improve the best result.

For HARP, `harp_rank` is the position in the original output log.
The score `harp_pred_perf` increases with predicted speedup. On the
16 kernels HARP solved, the log lists lower scores first. The equal-cap
column in `fig6.csv` uses logged order for all baselines. Figure 6 itself
compares each Outrider round with each baseline at its full budget.

For the sensitivity check in Section V, `harp_budget.csv` also replays
the measured HARP candidates in descending score order, as in Figure 2.
At each cap we take the best feasible result among the first 40 or 50
entries, or all entries if fewer are available. Outrider uses results
through round 3 or 4, respectively. The geometric mean speedup at 40
is 2.31× in logged order and 1.76× in the replay. Both give 1.93× at 50.
The replay uses the original candidate set and does not rerun the search.

`catalogs/looptailor_round*.json` records the initial batch and four later
rounds. The `origin_tag` prefixes llm, quota and pool identify the LLM,
hedge and GNN channels. Figure 7 assigns each improvement to the channel
that first attained it. Its shares use log cycle reductions.

## Decisions and interactions

The four directories under `rules/looptailor/` contain the prompts, model
replies, menus, proposed designs, gate decisions and rule snapshots.
The 76 replies contain 300 proposals. The gates rejected 33. Of the 267
accepted proposals, 257 appear in the LLM channel of the catalogs. Four
kernels stopped before synthesis in round 4, leaving ten proposals unevaluated.
The final snapshot contains 273 ranking rules. A rule can apply to many designs.

`slot_options.json` stores the allowed values of each slot for every assignment
to its parent slots. We evaluated the benchmark option expressions once to
obtain these lookup tables. The analysis counts legal configurations by
memoizing partial assignments, then checks the recorded designs against the
same tables.

For Section II-C we merge identical configurations within each kernel across
the four main runs. Each pair has two feasible endpoints differing in exactly
two slots, a speedup above 1.05×, and a recorded outcome for each single
change. We count a change as adverse if it was infeasible or raised the
starting cycle count by more than 5%. The filtered analysis removes points
that violate slot constraints before forming pairs. It does not simulate a
new search.

## Costs and physical implementation

The analysis caps each distinct synthesis at 30 minutes. Table IV estimates
wall time by dividing aggregate synthesis time by five and adding the rounded
overheads in `overhead_hours.csv`. Those overheads are inputs from the study.
For LLM-DSE they include the intervals between synthesis batches. For
ECoGNNs-LLMMHs the search interleaves generation and model calls.

`implementation.csv` lists 66 method–kernel selections. We broke ties in
cycle count by peak utilization, LUT count and configuration key in ascending
order. Selections sharing a kernel and configuration refer to a single
implementation. Of 57 distinct designs, 37 met timing, nine routed but missed
timing and 11 failed implementation. Use `reviewed_status` for the outcome.
`route_times.csv` records the placement and routing durations of the 46 routed
designs. These times are separate from Table IV. The archive omits temporary
tool projects, synthesis work directories and vendor software.

### Congestion in Vivado 2022.1

The two congestion columns in `implementation.csv` summarize separate
sections of the Vivado `report_design_analysis -congestion` report.
`congestion_placer_max_level` uses “Placer Final Level Congestion Reporting”.
`congestion_router_max_level` uses “Router Initial Congestion”, the measure
reported in Section V-E. Level 5 corresponds to a 32 × 32 tile window.

We record `<=5` when the section explicitly reports no windows above level 5.
For routing, this summary counts effective windows and takes precedence
over individual directions, which can list higher levels. Otherwise a number
is the largest level listed in that section's directional rows. A blank means
the report supplied no usable value for that stage.

All 12 Outrider designs that met timing at 100 MHz had `<=5` in the router
column. So did `gemm-ncubed`, which missed timing. Use `reviewed_status`
to determine whether a design met timing.
