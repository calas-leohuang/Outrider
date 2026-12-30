{
  "diagnosis": "near-optimal: the 6705-cycle best is only ~6x above the compute floor and its own diag shows an achieved-II=1 pipelined bottleneck, so this round should locally refine the proven all-innermost point with conservative one-step outer/middle unrolls instead of jumping to unfamiliar structural families.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "Best diag's 56% bottleneck is a 3500-trip II=1 pipeline, equal to the untouched L1*L4 pair above the maxed L7 loop, so raising L4 by one step directly attacks that trip."
    },
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "Tests the other outer coordinate of the same 50x70 bottleneck; if L4 unrolling hits a memory-port wall, L1 unrolling is the structurally alternative path."
    },
    {
      "neighbour": "N6",
      "strategy": "S3",
      "rationale": "L5 already showed a 1.25x single-lever probe and its nest now has L8=50, so a one-step L5 unroll is the next local lever on the third nest."
    },
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "The best has L6=60 but still leaves L3=1; promoting L3 one step checks whether the first nest can also climb once its innermost max factor is present."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Completes a conservative one-step sweep of the un-parallelised outer dimensions around the 6705-cycle anchor before considering larger factors."
    }
  ],
  "rules": [
    {
      "id": "promote_inner_triple_with_low_outer",
      "kind": "promote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L6", "value": 60},
          {"type": "slot_value_ge", "slot": "__PARA__L7", "value": 80},
          {"type": "slot_value_ge", "slot": "__PARA__L8", "value": 50},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 2},
          {"type": "slot_value_le", "slot": "__PARA__L1", "value": 2},
          {"type": "slot_value_le", "slot": "__PARA__L2", "value": 2},
          {"type": "slot_value_le", "slot": "__PARA__L3", "value": 2},
          {"type": "slot_value_le", "slot": "__PARA__L4", "value": 2},
          {"type": "slot_value_le", "slot": "__PARA__L5", "value": 2}
        ]
      },
      "rationale": "The only 6705-cycle design is exactly this all-innermost maxed combo with outer/middle factors still tiny, and all R1 usable evidence says this conservative stack synthesizes and is much faster than any partial inner-parallel design.",
      "evidence_keys": ["best_usable_R1"]
    }
  ]
}