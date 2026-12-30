{
  "diagnosis": "near-optimal — current best is 3.2x above the compute floor at 57% util, and the high-L0/L1 forms around its confirmed core time out at 704 copies, so refine the L0=1, L1=4, L3=88, L4=88 structure rather than explore a different structure.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 4,
        "__PARA__L2": 2,
        "__PARA__L3": 88,
        "__PARA__L4": 88,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "One-coordinate refinement of the 6921-cycle best on L2, whose 2 value already appears in multiple usable designs; it targets the under-parallelized second nest without increasing the deepest 352-copy path."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 4,
        "__PARA__L2": 4,
        "__PARA__L3": 88,
        "__PARA__L4": 88,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S1",
      "rationale": "Push the second sibling path to L2=4 while keeping the best core; deepest copies stay at 352 and the best design has only 57% LUT utilization, so this is the remaining on-budget lever before the L0/L1 704-copy cliff."
    }
  ],
  "rules": [
    {
      "id": "promote_l0eq1_l1_4_l3l4_88",
      "kind": "promote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 1},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [4]},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 88},
          {"type": "slot_value_ge", "slot": "__PARA__L4", "value": 88}
        ]
      },
      "rationale": "The fastest usable design and its near-best refinements keep L0=1 while using L1=4 with both inner paths at 88; this exact core reached 6921 cycles at 57% utilization.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-4.__PARA__L2-1.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"]
    },
    {
      "id": "demote_l0_above_1_with_l1_4_core",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 2},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 4},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 88},
          {"type": "slot_value_ge", "slot": "__PARA__L4", "value": 88}
        ]
      },
      "rationale": "Raising only L0 to 2 while keeping L1=4 and the 88/88 core doubled copies to 704 and timed out, whereas the L0=1 version is the current best.",
      "evidence_keys": ["__PARA__L0-2.__PARA__L1-4.__PARA__L2-1.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"]
    },
    {
      "id": "demote_l0_flatten",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "The only L0-flatten probe produced NO_REPORT and best-design diagnostics repeatedly state L0 cannot be flattened because it contains more than one subloop.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"]
    }
  ]
}