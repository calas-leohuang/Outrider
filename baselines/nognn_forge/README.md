# Outrider without the GNN

Ablation (iii) of the paper. `random_oracle.py` replaces the GNN predictor: it gives each design a fixed
pseudo-random score from a hash of the design. Everything else is the same as `framework/`.

To run it, import `random_oracle` instead of the GNN oracle in `framework/build_designs_round0.py` and
`framework/loop/build_round.py`. `NOGNN_SEED` sets the hash seed (default `20260824`).

Results: `results/db/ablation_wo_predictor.sqlite`.
