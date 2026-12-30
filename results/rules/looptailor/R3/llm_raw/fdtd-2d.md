{
  "diagnosis": "near-optimal — the R2 full-leaf-unrolled design reaches 12,561 cycles (7.9x floor) with 23% DSP utilization, while lower-flatten / partial-leaf alternatives are 301k-1.5M, so only low-factor neighbour refinement of the single winning structure is promising.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "The immediate middle ancestor of the already full-unrolled 80-leaf is still serial at trip 60; moving it from 1 to 2 keeps effective parallelism at 160 and uses available DSP headroom."
    },
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "The sibling 79-leaf at L0_2 has the same serial middle-loop structure; a factor-2 middle unroll is the nearest untried low-cost way to shorten that top-loop body phase."
    },
    {
      "neighbour": "N7",
      "strategy": "S3",
      "rationale": "L0_3's middle loop has never been parallelized in a usable design; factor 2 from its current value 1 is the minimal test of whether the third phase also benefits from ancestor unrolling."
    },
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "The best design leaves L0_0 at factor 1; this 1-coordinate factor-2 probe tests the untouched boundary path without changing the proven all-leaf core."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "The current bottleneck is an un-pipelined trip-40 outer loop; raising the outer factor to 2 is the smallest legal experiment on that remaining serial dimension and stays within the observed effective-parallelism ceiling."
    }
  ],
  "rules": [
    {
      "id": "promote_full_leaf_combo",
      "kind": "promote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L0_1_0", "values": [80]},
          {"type": "slot_value_in", "slot": "__PARA__L0_2_0", "values": [79]},
          {"type": "slot_value_in", "slot": "__PARA__L0_3_0", "values": [79]}
        ]
      },
      "rationale": "The only usable design carrying all three innermost loops at their full unroll values is the 12,561-cycle best; partial-leaf and flatten variants are 24-100x slower.",
      "evidence_keys": ["best_usable_12561", "R0_single_leaf_80_1315881", "R0_single_leaf_79_1315121"]
    },
    {
      "id": "demote_eff_parallel_over_160",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 160
      },
      "rationale": "No usable design has been seen above 160 effective parallelism, while a 4720-copy deep-unroll design timed out; keep refinement just at or below the observed usable ceiling.",
      "evidence_keys": ["R0_timeout_copies_4720", "combo_cliff_usable_max_eff_parallel_160"]
    },
    {
      "id": "demote_top_flatten",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "Top-level flatten produced NO_REPORT and the diagnostics repeatedly warn that the outer loop has more than one subloop, so flattening the outermost trip-40 nest is not a viable route.",
      "evidence_keys": ["R0_PIPE_L0_flatten_NO_REPORT", "key_warning_cannot_flatten_more_than_one_subloop"]
    },
    {
      "id": "demote_multi_flatten_same_nest",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "multi_flatten_same_nest",
        "count": 2
      },
      "rationale": "Designs with two or more lower-level flatten pragmas sit at 487k-581k or worse, whereas the winning no-lower-flatten full-leaf design reaches 12,561 cycles.",
      "evidence_keys": ["R1_all_lower_flatten_581881", "R2_multi_flatten_para_2_487881"]
    },
    {
      "id": "demote_pipeL0_3_flatten",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0_3",
        "values": ["flatten"]
      },
      "rationale": "The previous best-in-island design used L0_3 flatten and plateaued at 301k-329k; the new best disabled lower flatten and improved by over 20x, so this old island should be de-prioritized.",
      "evidence_keys": ["R2_PIPE_L0_3_flatten_301241", "R2_PIPE_L0_3_flatten_328881"]
    }
  ]
}