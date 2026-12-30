{
  "diagnosis": "near-optimal — the best design is 7.4x from the compute floor, is 118x faster than baseline, and already uses the exact L0=2 + L3=88 + L4=88 inner-unroll core, so remaining gain is micro-refinement around that core while avoiding flatten/timeout cliffs.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Best max_util is only 18% and its bottleneck loop is unpipelined with trip 20; L0 2->4 is the direct legal doubling of the proven 15,681-cycle structure, and its copies are only 2x the best rather than the 8x that timed out."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "L1 is the un-parallelised parent of the L3 branch in the winning tree; raising it from 1 to 2 targets the remaining serial parent overhead while keeping the full L3=88 inner unroll."
    },
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "L2 is the symmetric parent of the L4 branch; testing the same one-step unroll on the second sibling path distinguishes which branch still contributes unpipelined latency."
    },
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "The L0=1 variant with both deep inner loops unrolled is legal but untested, giving a clean comparison that separates the L0=2 gain from the L3=88/L4=88 gain and provides a safe non-flatten structural coverage probe."
    }
  ],
  "rules": [
    {
      "id": "promote_best_low_factor_inner_core",
      "kind": "promote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L3",
            "value": 88
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L4",
            "value": 88
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 2
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L1",
            "value": 1
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L2",
            "value": 1
          }
        ]
      },
      "rationale": "The only measured design combining L3=88 and L4=88 with low L0/L1/L2 factors reached 15,681 cycles at 18% util, while adding L2=16/TILE_L2=4 to the inner core timed out.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L1-1.__PARA__L2-1.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_double_flatten",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["flatten"]
          }
        ]
      },
      "rationale": "Flattening both L1 and L2 together timed out even at only 88 copies, so double-flatten is a synthesis-stability risk despite low apparent parallelism.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-88.__PARA__L3-1.__PARA__L4-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-88.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_pipe_l0_flatten",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "An otherwise-default design with __PIPE__L0=flatten produced NO_REPORT, so top-level flatten does not yield a synthesizable result in this kernel.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_eff_parallel_over_178",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 178
      },
      "rationale": "Usable designs top out at effective parallelism 178 while a high-parallelism timeout occurs at 1408 copies, so the candidate pool should avoid unguarded stacking far above the observed usable envelope.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-16.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-4"
      ]
    }
  ]
}