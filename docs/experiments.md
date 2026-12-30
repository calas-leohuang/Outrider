# Running a new search

The archived results can be analyzed independently of the search software.
A new search calls a model service and launches synthesis jobs. Model replies,
timeouts and schedules may differ from the archived run.

## Environment

We used AMD Vitis HLS 2022.1 and targeted the Alveo U200
(`xcu200-fsgd2104-2-e`) with a 10 ns clock and a 30-minute synthesis limit.
After search, we ran Vivado 2022.1 in out-of-context mode. A design had to
complete routing and meet all user-specified timing constraints.

Keep the following external projects beside the Outrider checkout.

| Project | Revision used for the source inputs | Role |
| --- | --- | --- |
| [HARP](https://github.com/UCLA-VAST/HARP) | c8bffd9411917b125846429b4d6be4f21c7a7165 | Kernel templates in dse_database/merlin_prj |
| [CoGNNs_LLMMH](https://github.com/wslcccc/CoGNNs_LLMMH) | 76910de4308b8ab491aebb8fc8d67a013f4b89ca | Design spaces, graph data and predictor code |

Follow the upstream setup instructions to prepare the datasets and Python
environments. Use a separate environment for the CoGNN worker. Set
`COGNN_PY` to its Python interpreter and `GNN_PY` to the interpreter for
candidate generation. The driver uses `SYS_PY` (default /usr/bin/python3).
The GNN environment needs the upstream PyTorch and PyTorch Geometric versions.

We trained the regression predictor using the ECoGNNs-LLMMHs implementation
and froze it during search. Outrider and ECoGNNs-LLMMHs used the same
checkpoint. HARP used its own predictor. The external training data,
weights and encoders are not bundled. For comparison, the SHA-256 digest
of the study's regression_model_state_dict.pth was
`2faec642282f05c7f419ddf5606ea2bf655876cbf4b4a34332f78b30a47fad58`.

Configure the upstream paths, train the predictor with the upstream
`src/main.py` training task, and point `COGNN_REPO` to that working copy.
Use local copies you trust. The upstream tools evaluate configuration
expressions and load serialized model files.

## Outrider

From the repository root, after loading the Vitis environment, set the
following paths. Adapt the first line if the sibling projects live elsewhere.

    export OUTRIDER_WORKSPACE="$(cd .. && pwd)"
    export COGNN_REPO="$OUTRIDER_WORKSPACE/CoGNNs_LLMMH"
    export FORGE_DS_ROOT="$COGNN_REPO/dse_database"
    export FORGE_KERNELS="$(python3 -c 'import json; print(",".join(json.load(open("results/slot_options.json"))))')"
    python3 scripts/count_design_space.py

Set `DEEPSEEK_API_KEY` in the shell environment before running the search.
The three LLM-based methods used DeepSeek V4 Flash in the main comparison.
The model receives kernel information, measurements and earlier decisions.
The commands below can incur API charges and substantial storage costs.
Use an empty working copy for each new run.

    cd framework
    mkdir -p logs
    bash run_r0.sh > logs/r0_chain.log 2>&1 && bash run_r1_r4.sh

The driver writes its own database to `framework/forge/`. Round 0 evaluates
the default, up to four probes and a pool of additional candidates. Each
later round validates proposals and assigns the remaining evaluations to
the hedge channel and the pool. The archived results retain the earlier
internal file names FORGE and LoopTailor.

## Comparisons

The [baseline notes](../baselines/README.md) describe the adapters. The
[variant notes](../ablations/README.md) list the changes for Table III.
The archived databases are sufficient for all comparisons in the analysis
script. The repository does not automate training, the full ablation sweep,
or the Vivado implementation flow.
