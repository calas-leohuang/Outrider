# framework

The code of Outrider.

| File or folder | Role |
|---|---|
| `build_designs_round0.py` | round 0: default design, single-slot probes and the GNN pool |
| `loop/round.py` | driver of rounds 1 to 4: `prep`, `rules`, `build`, `synth` |
| `loop/llm_round.py` | the LLM round prompt (diagnosis, seed proposals, pool mode, rules) |
| `loop/family_menu.py`, `loop/neighbour_menu.py` | the two menus of designs the LLM picks from |
| `loop/seed_guard.py` | checks the LLM's proposed designs (legality, physical caps, experience dominance and duplicates) |
| `loop/build_round.py` | the design list of each round: LLM proposals, hedge selections and the GNN pool |
| `loop/` (other files) | evidence, rule language and checks, round state |
| `llm_rulegen.py`, `deepseek_client.py` | LLM calls |
| `egraph_pragma_merlin/` | design-space loading, candidate enumeration, physical caps, roofline bound |
| `cognn_oracle.py`, `cognn_worker.py` | the frozen GNN predictor |
| `pragma_inject.py`, `accel_to_hls.py` | write the pragmas into the kernel and translate them to Vitis HLS |
| `synth_runner.py`, `report_parser.py`, `diagnostic_fingerprint.py` | run Vitis HLS and read its reports |
| `run_r0.sh`, `run_r1_r4.sh` | run round 0, then rounds 1 to 4 |
