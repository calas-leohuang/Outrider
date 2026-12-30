{
  "diagnosis": "ladder — the all-flatten + PARA_L1 series is still improving (2446->2236 with L3=2, and L2=2 gave another +112 at L3=1) with best max_util only 34%, so continue refining this exact combination rather than jumping to a different structure.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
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
      "rationale": "R2's L2=2 variant improved the L1=30/L3=1 design by 112 cycles, so applying that same lever to the best L3=2 design is the highest-value untested combination."
    },
    {
      "point": {
        "__PARA__L0": 1,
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
      "rationale": "Raising L3 from 1 to 2 improved the L1=30 ladder by 210 cycles, so the next legal L3 step tests whether the small-L3 optimum is at 3."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 32,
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
      "rationale": "L1=32 already matched L1=30 at L3=1, so test whether that saturation persists after the L3=2 gain."
    },
    {
      "point": {
        "__PARA__L0": 2,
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
      "rationale": "L0 has not been raised in any fast design and utilization is only 34%, so a single 2x outer step is a cheap probe for an additional independent axis."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 30,
        "__PARA__L2": 1,
        "__PARA__L3": 2,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "off",
        "__PIPE__L1": "flatten",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "P0 flatten alone gave no cycle gain over baseline and the current bottleneck is in a later P1/P3 loop, so toggling P0 off tests shedding a nonproductive flatten while keeping the L1/L3 ladder."
    }
  ],
  "rules": [
    {
      "id": "promote_flat_l1_sweet",
      "kind": "promote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L3", "values": ["flatten"]},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 1},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 20},
          {"type": "slot_value_le", "slot": "__PARA__L1", "value": 32},
          {"type": "slot_value_le", "slot": "__PARA__L2", "value": 2},
          {"type": "slot_value_le", "slot": "__PARA__L3", "value": 2},
          {"type": "slot_value_le", "slot": "__TILE__L0", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L1", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L3", "value": 1}
        ]
      },
      "rationale": "Every usable design under 3000 cycles has this all-flatten, L1 20-32, small L2/L3, tile=1 shape, so promoting it focuses remaining budget on the confirmed good valley.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-30.__PARA__L2-1.__PARA__L3-2.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1",
        "__PARA__L0-1.__PARA__L1-30.__PARA__L2-2.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_nested_l1_l5",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 20},
          {"type": "slot_value_ge", "slot": "__PARA__L5", "value": 2},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["off"]}
        ]
      },
      "rationale": "Parallelising L1 and its child L5 together timed out, and no fast design ever raises L5, so this nested path should sit below the PIPE_L1-flatten winners.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-30.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-30.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_tile_l1_high_flat",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 20},
          {"type": "slot_value_ge", "slot": "__TILE__L1", "value": 2},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]}
        ]
      },
      "rationale": "The only flatten-family design with TILE_L1=2 timed out even with moderate copy count, so TILE_L1>1 is a scheduling cliff for the L1 ladder.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-20.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-2.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_l0_32",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L0",
        "value": 32
      },
      "rationale": "Last-round signal marks L0 as high->FAIL with both R2 timeouts carrying L0=32, so park the L0 axis above 16 while this L1/L3 valley is refined.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-32.__PARA__L2-32.__PARA__L3-32.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-NA.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1",
        "__PARA__L0-32.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-32.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-NA.__PIPE__L1-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    }
  ]
}