{
  "diagnosis": "near-optimal — the R2 exact-combo refinement (L4=2 on full inner maxima) already produced 5145 cycles, only 4.7x above the compute floor, so the remaining low-risk direction is to continue one-step refinements of the same winning family rather than switch structural families.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 1,
        "__PARA__L4": 4,
        "__PARA__L5": 1,
        "__PARA__L6": 60,
        "__PARA__L7": 80,
        "__PARA__L8": 50,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "NA",
        "__PIPE__L4": "NA",
        "__PIPE__L5": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1,
        "__TILE__L4": 1,
        "__TILE__L5": 1
      },
      "strategy": "S3",
      "rationale": "L4=2 was the exact change that moved the full-inner design from 6705 to 5145 cycles, so doubling it to L4=4 is the nearest untested step and max_util 35% leaves resource headroom."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 1,
        "__PARA__L4": 2,
        "__PARA__L5": 2,
        "__PARA__L6": 60,
        "__PARA__L7": 80,
        "__PARA__L8": 50,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "NA",
        "__PIPE__L4": "NA",
        "__PIPE__L5": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1,
        "__TILE__L4": 1,
        "__TILE__L5": 1
      },
      "strategy": "S3",
      "rationale": "L5=2 alone on the same full-inner base gave 5305 cycles, nearly tying the L4=2 result, so combining it with the current best attacks a separate sibling bottleneck."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 1,
        "__PARA__L4": 2,
        "__PARA__L5": 4,
        "__PARA__L6": 60,
        "__PARA__L7": 80,
        "__PARA__L8": 50,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "NA",
        "__PIPE__L4": "NA",
        "__PIPE__L5": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1,
        "__TILE__L4": 1,
        "__TILE__L5": 1
      },
      "strategy": "S3",
      "rationale": "Since L5=2 was profitable independently, probing L5=4 while keeping the proven L4=2 best checks whether this second middle-loop axis continues to pay before combining it with a larger L4."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 1,
        "__PARA__L4": 4,
        "__PARA__L5": 2,
        "__PARA__L6": 60,
        "__PARA__L7": 80,
        "__PARA__L8": 50,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "NA",
        "__PIPE__L4": "NA",
        "__PIPE__L5": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1,
        "__TILE__L4": 1,
        "__TILE__L5": 1
      },
      "strategy": "S3",
      "rationale": "This stacks the two individually profitable middle-loop moves on the current best, testing the non-additive joint effect without changing the proven pipeline/tile structure."
    }
  ],
  "rules": [
    {
      "id": "promote_full_inner_l4",
      "kind": "promote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L4", "value": 2},
          {"type": "slot_value_ge", "slot": "__PARA__L6", "value": 60},
          {"type": "slot_value_ge", "slot": "__PARA__L7", "value": 80},
          {"type": "slot_value_ge", "slot": "__PARA__L8", "value": 50}
        ]
      },
      "rationale": "The 5145-cycle best is exactly the full inner maxima plus L4=2; designs with full inner maxima but L4=1 are all 6705 cycles or slower.",
      "evidence_keys": ["5145-cycle best design"]
    },
    {
      "id": "demote_l4_flatten_with_l6l8_parallel",
      "kind": "demote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L4", "values": ["flatten"]},
          {"type": "slot_value_le", "slot": "__PARA__L7", "value": 1},
          {"type": "slot_value_ge", "slot": "__PARA__L6", "value": 60},
          {"type": "slot_value_ge", "slot": "__PARA__L8", "value": 50}
        ]
      },
      "rationale": "The exact R2 OK_OVER_RESOURCE with L4 flatten while L6 and L8 were already parallel hit max_util 4.8 and II=40 on array D.",
      "evidence_keys": ["R2 OK_OVER_RESOURCE L4-flatten L6-60 L8-50"]
    },
    {
      "id": "demote_l5_flatten_with_l7_parallel",
      "kind": "demote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L5", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__PARA__L6", "value": 60},
          {"type": "slot_value_ge", "slot": "__PARA__L7", "value": 80},
          {"type": "slot_value_le", "slot": "__PARA__L8", "value": 1}
        ]
      },
      "rationale": "R2's timeout with L6=60, L7=80, L8=1 and PIPE L5 flatten shows that flattening this inner sibling on top of full inner parallelism causes schedule explosion.",
      "evidence_keys": ["R2 TIMEOUT L6-60 L7-80 L8-1 PIPE-L5-flatten"]
    },
    {
      "id": "demote_l2_flatten_with_l7_parallel",
      "kind": "demote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L2", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__PARA__L6", "value": 60},
          {"type": "slot_value_ge", "slot": "__PARA__L7", "value": 80},
          {"type": "slot_value_le", "slot": "__PARA__L8", "value": 1}
        ]
      },
      "rationale": "R2's other timeout with L6=60, L7=80, L8=1 and PIPE L2 flatten confirms that combining full inner parallelism with an outer flatten in this family is not synthesizable.",
      "evidence_keys": ["R2 TIMEOUT L6-60 L7-80 L8-1 PIPE-L2-flatten"]
    }
  ]
}