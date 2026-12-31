# Outrider

Outrider searches for loop pragmas under a budget of 50 HLS evaluations per kernel.
It uses synthesis reports to choose the next batch of designs. A separate hedge
channel can test a combination even when the language model skips it.

This repository accompanies *Beyond the Evidence: What an LLM Harness Needs to
Explore HLS Design Spaces* by Yanlong Huang, Rongliang Fu, Tsung-Yi Ho, Hong Yan,
and Ray C. C. Cheung.

## Reproduce the results

Run the following command from the repository root with Python 3.10 or later.

    python3 scripts/reproduce_all.py

The script reads the archived measurements and writes CSV files to `analysis/`.
It uses only the Python standard library. It makes no network requests and
does not require a model account, GPU, or FPGA toolchain.

| Paper | Output |
| --- | --- |
| Table I | `table1.csv` lists the loops, slots and number of legal configurations. |
| Table II | `table2.csv` gives the best feasible cycle counts. A blank means no feasible result. |
| Table III | `table3.csv` compares five variants with the main run. |
| Table IV | `table4.csv` combines measured synthesis times with the recorded overheads. |
| Table V | `table5.csv` lists the paired speedups and the kernels that met timing. |
| Section V, synthesis budget | `harp_budget.csv` compares the logged HARP order with a replay in descending predicted speedup. |
| Figs. 6 and 7 | `fig6.csv` and `fig7.csv` contain the budget curves and the gains attributed to each channel. |
| Sections II-C and V-D | `pairs.csv`, `proposals.csv`, `slot_checks.csv` and `sensitivity.csv` cover the interaction analysis and proposal checks. |

## Main results

Outrider reached the lowest HLS cycle count on 12 of 19 kernels, including
seven ties. Each row compares Outrider with one baseline on the kernels where
both found a feasible design. The last two columns further require both
selected designs to meet the 10 ns clock after routing.

| Baseline | HLS kernels | HLS speedup | 100 MHz kernels | Speedup at 100 MHz |
| --- | ---: | ---: | ---: | ---: |
| HARP | 16 | 1.93× | 9 | 2.29× |
| ECoGNNs-LLMMHs | 12 | 2.25× | 7 | 1.96× |
| LLM-DSE | 19 | 1.74× | 9 | 1.60× |

Speedups are geometric means of baseline cycles divided by Outrider cycles.
At 100 MHz, each cycle takes 10 ns. These are estimates from the HLS cycle
counts. We did not measure execution time on a board.

## Trace one decision

For the example in Fig. 5, start with the [round 2 prompt](results/rules/looptailor/R2/prompts/fdtd-2d.txt)
and [reply](results/rules/looptailor/R2/llm_raw/fdtd-2d.md) for `fdtd-2d`.
The model proposed N4, N1, N3 and F6. The hedge channel tested F2, which
took 12,561 cycles. The [round 2 catalog](results/catalogs/looptailor_round2.json)
links each selection to its synthesis result through `kernel` and `canonical_key`.

See the [data guide](results/README.md) for the table definitions,
including the [Vivado congestion levels](results/README.md#congestion-in-vivado-20221), and
[experiment notes](docs/experiments.md) for the toolchain and search drivers.

## License

The [MIT license](LICENSE) covers the Outrider code. The LLM-DSE adaptation
retains its [upstream license](baselines/llmdse_repro/LICENSE). External
software, benchmarks and model weights remain subject to their own terms.
