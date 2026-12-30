# ECoGNNs-LLMMHs

We ran LLMACO. The patch changes three search settings.

1. Rank by the predicted performance score. Taking its reciprocal reversed the ordering.
2. Apply the upstream design-space validator to model proposals.
3. Limit exploration to one hour per kernel.

The adapter also handles malformed model output and transient API failures
and saves the selected designs as JSON. The release uses literal parsing
for lists returned by the model.

Apply the patch from this directory to a clean copy of the
[upstream code](https://github.com/wslcccc/CoGNNs_LLMMH/tree/76910de4308b8ab491aebb8fc8d67a013f4b89ca)
in `repo/` before adapting upstream paths.

    patch -d repo -p1 < cognns_llmmh_upstream.patch

Set the upstream data paths, model checkpoint and API configuration in the
local copy. The driver expects the upstream output directory
`best_result/LLMACO/deepseek-reasoner/`. Set `PY_COGNN` to the predictor
interpreter. The stages in `run_llmmh_chain.sh` run the search, write the
catalog and call the shared synthesis runner.
