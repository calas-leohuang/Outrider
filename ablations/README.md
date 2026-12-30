# Table III

Each variant has one recorded run. Compare each separately with the same
three baselines. All variants except (iii) reuse the initial measurements.

1. Remove the hedge budget, neighbor menu after a stall, and prompt warning
   about joint effects together. This comparison does not isolate the hedge budget.
2. Start from (i) and simplify the model loop. The prompt builder and proposal
   checks are in `llm_round_decisions/`.
3. Disable the GNN resource screen and use [fixed pseudorandom scores](../baselines/nognn_forge/random_oracle.py).
4. Reassign the model's evaluations to the GNN pool and retain the hedge channel.
5. Replace the main model with Qwen3.5-27B with thinking enabled.

See the [database map](../results/README.md) for the five input files.
