{
  "diagnosis": "near-optimal — best is 3979 cycles, only 4.7x above the compute floor, its dominant pipeline already reaches II=1, and max_util is only 21%; remaining gains should come from local refinements of the L4=70/L5=50/L3=2 anchor rather than new flatten/far structures.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "The best keeps L2=1 while its first-nest line-19 loop is the remaining bottleneck; adding L2=2 on top of L3=2 is the closest unsynthesized refinement, and the similar L2=2-without-L3 run was already usable at 4579 cycles."
    },
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "L3 is the only non-default PARA slot in the 3979-cycle winner; increasing it from 2 to 4 is the cheapest next step along the confirmed successful axis and stays within low resource pressure."
    },
    {
      "family": "F9",
      "strategy": "S2",
      "rationale": "PIPE_L0-flatten alone was the strongest single probe (83506 cycles), while only the joint L0+L1 flatten timed out; F9 isolates the analogous L1-only flatten to decide whether the sibling nest has a similar flatten benefit."
    }
  ],
  "rules": [
    {
      "id": "promote_deep_l4_l5_l3_refined",
      "kind": "promote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L4", "values": [70]},
          {"type": "slot_value_in", "slot": "__PARA__L5", "values": [50]},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 2},
          {"type": "slot_value_le", "slot": "__PARA__L3", "value": 4},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 1},
          {"type": "slot_value_le", "slot": "__PARA__L1", "value": 1},
          {"type": "slot_value_le", "slot": "__PARA__L2", "value": 2}
        ]
      },
      "rationale": "The only family under 6k cycles keeps L4/L5 at 70/50 with modest L3 and does not over-parallelize the outer loops; the 3979-cycle best runs its dominant loop at II=1 with 21% util.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-2.__PARA__L4-70.__PARA__L5-50.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-NA.__PIPE__L3-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_l4_high_without_l5",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L4", "values": [70]},
          {"type": "slot_value_le", "slot": "__PARA__L5", "value": 1}
        ]
      },
      "rationale": "Every observed L4=70 design with L5=1 timed out, while L4=70 only became usable once paired with L5=50 and then improved to 3979.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-70.__PARA__L5-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__TILE__L0-4.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_outer_flatten_both",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]}
        ]
      },
      "rationale": "Flattening both outer loop nests together timed out even at low copies, so the successful single-flatten levers should not be blindly stacked.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    }
  ]
}