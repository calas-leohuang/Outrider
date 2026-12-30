{
  "diagnosis": "ladder — the all-flatten + __PARA__L1=30/32 family remains the only near-2k region, best=1996 with only 36% util, immediate positive neighbours (L2=2, L0 next, L3=3 at L0=2) are untested, and removing PIPE_L0 flatten collapses to 88151, so continue refining this confirmed ladder.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 2,
        "__PARA__L1": 30,
        "__PARA__L2": 2,
        "__PARA__L3": 2,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "flatten",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "L2=2 improved the L0=1 member of this family (2236→2124) and is untested combined with the best's L0=2."
    },
    {
      "point": {
        "__PARA__L0": 3,
        "__PARA__L1": 30,
        "__PARA__L2": 1,
        "__PARA__L3": 2,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "flatten",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "L0 1→2 gained 240 cycles in this exact L1=30/L3=2 family, so take the next legal L0 step to see whether the ladder continues."
    },
    {
      "point": {
        "__PARA__L0": 2,
        "__PARA__L1": 30,
        "__PARA__L2": 1,
        "__PARA__L3": 3,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "flatten",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "L3 2→3 lowered the L0=1 family from 2236 to 2163 and is untested at the best L0=2 point, so it may attack the remaining L3-side bottleneck."
    },
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L1": 30,
        "__PARA__L2": 1,
        "__PARA__L3": 2,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "flatten",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "Since L0 doubling already improved this compound by 240 cycles and 4 divides the 120-trip loop exactly, test a stronger L0 push while holding the rest of the best point."
    }
  ],
  "rules": [
    {
      "id": "promote_flatten_l1_high",
      "kind": "promote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L3", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [20, 24, 30, 32]}
        ]
      },
      "rationale": "Every 1996–2928-cycle success has all three flattens and PARA_L1≥20, while removing any flatten or deepening innermost parallel copies loses the fast valley.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L1-30.__PARA__L2-1.__PARA__L3-2.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_l0_off_with_l1_l3_flatten",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L3", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [30]}
        ]
      },
      "rationale": "Turning off flatten only on PIPE_L0 while keeping L1/L3 flattened explodes cycles to 88151 vs 1996/2236 with L0 flattened.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-30.__PARA__L2-1.__PARA__L3-2.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_l1_l5_sibling_timeout",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 30},
          {"type": "slot_value_ge", "slot": "__PARA__L5", "value": 30}
        ]
      },
      "rationale": "L1=30 combined with L5=30 timed out at 900 copies, so high sibling inner unrolling should not be stacked onto the L1 valley.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-30.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-30.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_l3_l6_stage_explosion",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 30},
          {"type": "slot_value_ge", "slot": "__PARA__L6", "value": 30}
        ]
      },
      "rationale": "L3=32 with L6=32 was killed during pipeline stage VITIS_LOOP_38_6; large L3/L6 deep-para families repeat that stage-explosion mechanism.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-32.__PARA__L4-1.__PARA__L5-1.__PARA__L6-32.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L3-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_l0_l4_deep_para_timeout",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 30},
          {"type": "slot_value_ge", "slot": "__PARA__L4", "value": 30}
        ]
      },
      "rationale": "L0=32 with L4=32 timed out at 1024 copies, so high L0 plus high inner L4 unrolling is not a viable alternative to the winning flattened structure.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-32.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-NA.__PIPE__L1-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    }
  ]
}