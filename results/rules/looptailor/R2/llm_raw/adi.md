{
  "diagnosis": "ladder — L3/L4/L5/L6 are individually usable inner rungs (447881), and only the L3+L6 stack reaches 442801, but the outer L0 loop is still an unpipelined 100% bottleneck with every flatten/max-stacked attempt timing out, so the remaining upside is in an untested non-flatten L0 pipeline or a balanced lower-unroll all-inner family.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 1,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "The best report pins 100% latency on VITIS_LOOP_41_1 as pipelined:false, and __PIPE__L0='' is the untested legal non-flatten pipeline value, while __PIPE__L0=flatten already timed out at copies=1."
    },
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "All four inner loops at 58 timed out at VITIS_LOOP_75_5, but per-slot evidence says inner L3-L6 parallelism is the usable axis, so unrolling each as 29 instead of 58 is the unsynthesized lower-complexity way to exploit all four rungs without flatten or L1/L2 high factors."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 58,
        "__PARA__L4": 58,
        "__PARA__L5": 1,
        "__PARA__L6": 58,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S1",
      "rationale": "The proven best rung is L3+L6, L4 at 58 was usable alongside L3, and the all-four timeout also contained L5, so stacking L4 onto the current best without L5 is the remaining legal max inner-para push."
    }
  ],
  "rules": [
    {
      "id": "promote_L3_L6_exact_combo",
      "kind": "promote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L3",
            "value": 58
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L6",
            "value": 58
          }
        ]
      },
      "rationale": "The exact L3=58 + L6=58 all-off point is the only synthesized 442801-cycle design; other inner-only stacks stayed at 447881 or timed out.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-58.__PARA__L4-1.__PARA__L5-1.__PARA__L6-58.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_any_flatten",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "multi_flatten_same_nest",
        "count": 1
      },
      "rationale": "Every synthesized design using PIPE=flatten timed out, including L0 flatten alone at copies=1 and L2-flatten-on-L3 variants, so flatten is a synthesis-explosion mechanism here.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-16.__PARA__L3-58.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_L1_58",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L1",
        "value": 58
      },
      "rationale": "R0 showed __PARA__L1-58 with all PIPE off times out, so unrolling the L1 parent instead of the inner L3/L4 rungs is a cliff.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-58.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_L2_58",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 58
      },
      "rationale": "R0 showed __PARA__L2-58 with all PIPE off times out, so the L2 parent is not a safe parallel axis.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-58.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_L3_with_L5",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L3",
            "value": 58
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L5",
            "value": 58
          }
        ]
      },
      "rationale": "L3=58 combined with L5=58 timed out both with and without L6=58, so this two-rung combo is a noisy stage-explosion cliff even though each slot alone is usable.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-58.__PARA__L4-1.__PARA__L5-58.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-58.__PARA__L4-1.__PARA__L5-58.__PARA__L6-58.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    }
  ]
}