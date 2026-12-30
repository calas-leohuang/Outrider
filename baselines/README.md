# Baseline adapters

All methods use the same HLS evaluation criteria and a cap of 50 requests
per kernel. Candidate generators differ. The original batch drivers also
include spmv-crs, for which the tool did not report a fixed latency.
The cycle comparison includes the other 19 kernels.

- HARP ranks designs with its own GNN. The driver in `harp_baseline/`
  temporarily edits a sibling HARP checkout. Use a disposable copy and
  generate the shared benchmark configurations first.
- ECoGNNs-LLMMHs runs LLMACO with [three changes](cognns_llmmh/README.md)
  to align the reproduction with the published method.
- LLM-DSE uses the [released search](https://arxiv.org/abs/2505.12188)
  with an HLS evaluation bridge in `llmdse_repro/forge_backend/`.
  In `llmdse_repro/`, run `python3 prepare_bench.py` to generate local
  templates and slot files from the two sibling projects. The adapter uses
  Python with pandas, pydot, python-dotenv, openai and tiktoken. Run
  `bash run_llmdse_all.sh` after configuring the model and HLS environment.
  The upstream [MIT license](llmdse_repro/LICENSE) is included.

The adapters preserve the study's directory conventions, including the
historical model alias in some output paths. See the [experiment notes](../docs/experiments.md)
before launching jobs.
