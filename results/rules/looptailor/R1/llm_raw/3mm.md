{
  "diagnosis": "ladder — a single innermost lever, __PARA__L7=80, already gives 9.13x with only 13% max_util, while the three independent loop nests still have untouched sibling innermost loops, so extending the same innermost-parallel structure is the highest-value direction; flatten-only remains a proven secondary structure.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "The only measured high-gain lever is innermost __PARA__L7=80 (130294 cycles, max_util 13%); F2 applies that same full-innermost parallelization to all three sibling nests (L6, L7, L8) with all other slots at low-risk defaults."
    },
    {
      "neighbour": "N17",
      "strategy": "S3",
      "rationale": "Preserve the proven __PARA__L7=80 structure and sweep flattening of the L0>L3>L6 path, since the flatten-only structure reached 133094 cycles."
    },
    {
      "neighbour": "N21",
      "strategy": "S3",
      "rationale": "Preserve the proven __PARA__L7=80 structure and sweep flattening of the L2>L5>L8 path, since the flatten-only structure reached 133094 cycles."
    },
    {
      "family": "F10",
      "strategy": "S2",
      "rationale": "Round-0's all-three-middle-loop flatten with TILE_L4=70 reached 133094 cycles; F10 is the structurally distinct flatten-group family without the extra tile, and has not yet been synthesized."
    },
    {
      "family": "F4",
      "strategy": "S2",
      "rationale": "L8 is the innermost loop of the third nest and has not been probed; analogous to the L7 innermost lever that produced the 9.13x gain, so full innermost __PARA__L8=50 is a low-copy structural probe."
    }
  ],
  "rules": [
    {
      "id": "promote_l7_high",
      "kind": "promote",
      "kernel": "3mm",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L7",
        "value": 80
      },
      "rationale": "The fastest usable design is exactly the design with __PARA__L7=80 and no flatten stack, so designs retaining this high-L7 structure should be ranked up.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PARA__L7-80.__PARA__L8-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__PIPE__L5-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1"
      ]
    },
    {
      "id": "promote_full_innermost",
      "kind": "promote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L6",
            "value": 60
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L7",
            "value": 80
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L8",
            "value": 50
          }
        ]
      },
      "rationale": "This exact innermost-parallel family extends the proven L7 structure to all three nest paths while keeping the effective-parallel size low, so it is a promising structural candidate.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PARA__L7-80.__PARA__L8-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__PIPE__L5-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1"
      ]
    },
    {
      "id": "demote_eff_parallel_gt_3000",
      "kind": "demote",
      "kernel": "3mm",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 3000
      },
      "rationale": "The observed usable ceiling is at effective parallelism 3000, while the three timeout/failure designs sit in the 5600–12800 range, so high effective-parallel designs should be demoted to avoid the synthesis cliff.",
      "evidence_keys": [
        "__PARA__L0-10.__PARA__L1-1.__PARA__L2-1.__PARA__L3-10.__PARA__L4-1.__PARA__L5-1.__PARA__L6-60.__PARA__L7-80.__PARA__L8-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__PIPE__L5-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-50.__PARA__L4-70.__PARA__L5-70.__PARA__L6-1.__PARA__L7-1.__PARA__L8-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__PIPE__L4-flatten.__PIPE__L5-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1",
        "__PARA__L0-1.__PARA__L1-10.__PARA__L2-1.__PARA__L3-1.__PARA__L4-16.__PARA__L5-1.__PARA__L6-1.__PARA__L7-1.__PARA__L8-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__PIPE__L4-flatten.__PIPE__L5-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1"
      ]
    },
    {
      "id": "demote_flatten_all_l4_high",
      "kind": "demote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "multi_flatten_same_nest",
            "count": 3
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L4",
            "value": 16
          }
        ]
      },
      "rationale": "Both timeout designs with all-three flatten and explicit __PARA__L4>=16 timed out, while the usable flatten-only design keeps __PARA__L4=1, so this combination should be demoted.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-50.__PARA__L4-70.__PARA__L5-70.__PARA__L6-1.__PARA__L7-1.__PARA__L8-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__PIPE__L4-flatten.__PIPE__L5-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1",
        "__PARA__L0-1.__PARA__L1-10.__PARA__L2-1.__PARA__L3-1.__PARA__L4-16.__PARA__L5-1.__PARA__L6-1.__PARA__L7-1.__PARA__L8-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__PIPE__L4-flatten.__PIPE__L5-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1"
      ]
    }
  ]
}