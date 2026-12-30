{
  "diagnosis": "Near-optimal: the deep-para inner L4=70/L5=50 design is only 6.6x over the compute floor, reaches II=1 in its dominant pipeline with no warnings and 19% DSP util, so remaining gains are local refinements of the surrounding loops, not new flatten ladders.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "Best's dominant II=1 pipeline still trips 3200 times and accounts for ~60% of 5579 cycles, so unrolling middle L3 one step attacks that trip count while keeping the proven L4=70/L5=50 pair intact."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "The remaining ~40% latency belongs to the sibling first MM nest, so L2=2 gives that nest the same one-step spatial push without disturbing the winning inner combination."
    },
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "The src-36 bottleneck is still serial in the second nest's outer L1 dimension; L1=2 is the smallest top-level unroll of that nest and can expose unused compute headroom at only 19% util."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Best leaves outer L0 of the first nest at 1 while DSP util is only 19%; a one-step L0 unroll tests whether the first nest has the same un-yielded latency as the second nest."
    }
  ],
  "rules": [
    {
      "id": "promote_winning_l4_l5_pair",
      "kind": "promote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L4",
            "value": 70
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L5",
            "value": 50
          }
        ]
      },
      "rationale": "The only 5579-cycle design is exactly the L4=70 plus L5=50 combination; L4=70 without L5=50 timed out, so the pair is the confirmed winning deep-para group.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-70.__PARA__L5-50.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-NA.__PIPE__L3-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_l4_alone_without_l5",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L4",
            "value": 70
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L5",
            "value": 1
          }
        ]
      },
      "rationale": "R0 showed that L4=70 by itself times out, while the same L4 with L5=50 is the best design, so demote only the isolated high-L4 form.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-70.__PARA__L5-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_double_outer_flatten",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          }
        ]
      },
      "rationale": "Flattening both outer nests together timed out with a scheduling explosion, so do not rank that flatten-on-flatten combination above the proven deep-para structure.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_high_l2_and_l3_together",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 50
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L3",
            "value": 80
          }
        ]
      },
      "rationale": "Raising both middle loops to their maxima caused an OVER_RESOURCE result with limited array-A memory ports, so avoid that joint middle-loop jump.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-50.__PARA__L3-80.__PARA__L4-1.__PARA__L5-1.__PIPE__L0-NA.__PIPE__L1-NA.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    }
  ]
}