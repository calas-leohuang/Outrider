{
  "diagnosis": "ladder — all-flatten alone is 29802 cycles, but inside the all-flatten family raising __PARA__L1 is a confirmed improving ladder (6:6294, 20:2928, 24:2751, 30:2446) with only 26% util, so continue local refinement instead of jumping to a different structure.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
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
      "rationale": "L3=2 improved the all-flatten L1=20 design from 2928 to 2598 cycles, so apply the same small L3 step to the stronger L1=30 design."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 32,
        "__PARA__L2": 1,
        "__PARA__L3": 1,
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
      "rationale": "The winning family improves along L1 6→20→24→30; 32 is the next legal step and the current max util of 26% leaves headroom for one small L1 increase."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 30,
        "__PARA__L2": 2,
        "__PARA__L3": 1,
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
      "rationale": "L2 is the only untouched outer-loop axis in the current best; a factor-2 unroll is a cheap non-stacked check and deliberately avoids the TILE_L1=2 failure."
    }
  ],
  "rules": [
    {
      "id": "promote_all_flatten_L1_20_32",
      "kind": "promote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L3", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 20},
          {"type": "slot_value_le", "slot": "__PARA__L1", "value": 32}
        ]
      },
      "rationale": "The three-pipeline-flatten configuration with L1 between 20 and 32 contains all of the fastest usable designs (2928→2446), while all-flatten without L1 is 29802 cycles.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-30.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"]
    },
    {
      "id": "demote_TILE_L1_gte2_with_L1_flatten",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__TILE__L1", "value": 2},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]}
        ]
      },
      "rationale": "The same all-flatten L1=20 design is 2928 cycles with TILE_L1=1 but times out with TILE_L1=2, so L1 tiling is a partition cliff, not a latency win.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-20.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-2.__TILE__L3-1"]
    },
    {
      "id": "demote_L1_L5_same_nest_stack",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 20},
          {"type": "slot_value_ge", "slot": "__PARA__L5", "value": 2}
        ]
      },
      "rationale": "Stacking L1=30 with L5=30 in the same L1 nest timed out at 900 copies; the fast path keeps L5=1 and instead relies on PIPE_L1 flatten.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-30.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-30.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"]
    }
  ]
}