{
  "diagnosis": "near-optimal — the 4295-cycle best is a plateau reproduced by both __PARA__L2=64 and PIPE__L0=flatten at 47% util with only ~4.5x compute-floor headroom, so refine local/TILE variants instead of re-exploring broadly.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "family": "F3",
      "strategy": "S2",
      "rationale": "F3 is the menu's untried multi-axis structural family: same 4096 copies as the best but distributed 16x16x16 across the three loops, testing a coupling that R0 never sampled."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Keeping L2=64 while halving L1 tests whether the best's L1=64 term is redundant, since L2=64 also gives 4295 with L1=1 in R0."
    },
    {
      "neighbour": "N7",
      "strategy": "S3",
      "rationale": "All 10 R0 designs use TILE_L0=1; this first TILE_L0 probe targets the outer-loop II=32 load bottleneck while retaining the best's parallel body."
    },
    {
      "neighbour": "N19",
      "strategy": "S3",
      "rationale": "The fast L1-flatten anchor had only L1=4 at 4295, so raising it one legal step explores whether the 2244-cycle bottleneck leaves unrolled-room."
    },
    {
      "neighbour": "N25",
      "strategy": "S3",
      "rationale": "The fast L1-flatten anchor also has no L1 tile; adding TILE_L1=2 tests memory-port reshaping under flatten, the only untried TILE axis for that structure."
    }
  ],
  "rules": [
    {
      "id": "promote_L2_64",
      "kind": "promote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 64
      },
      "rationale": "Every R0 configuration that reaches 4295 cycles either has L2=64 or flattens the outer loop, so L2 depth should be ranked highest among parallel axes.",
      "evidence_keys": ["R0_L2_64", "R0_L2_64_off"]
    },
    {
      "id": "promote_flatten_L0",
      "kind": "promote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "The flatten-only R0 design reached 4295 cycles with default PARA values, so PIPE_L0=flatten is a proven fast structure to promote in screening.",
      "evidence_keys": ["R0_L0_flatten"]
    },
    {
      "id": "demote_L0_64",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L0",
        "value": 64
      },
      "rationale": "All R0 designs with L0=64 are above 140k cycles, so large L0 unrolling is reliably wasteful and should not be ranked up.",
      "evidence_keys": ["R0_L0_64_alone", "R0_L0_64_L1_2"]
    },
    {
      "id": "demote_L0off_L1flatten",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          }
        ]
      },
      "rationale": "Two L1-flatten designs with PIPE_L0=off both synthesize above 131k cycles, whereas the matching fast L1-flatten anchor used PIPE_L0 not off, so this exact combo should be demoted.",
      "evidence_keys": ["R0_L1flatten_L0off", "R0_L0_64_L1_2_flatten"]
    }
  ]
}