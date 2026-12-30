{
  "diagnosis": "collapse — current best is only 2 cycles below baseline while the compute floor is ~250x lower, and every non-default tile/flatten combination synthesized so far has hit TIMEOUT/NO_FIXED_LATENCY/NO_REPORT, so the search should probe untested pipeline modes/families rather than keep stacking L0 PARA.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PIPE__L0": "",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "off",
        "__PIPE__L4": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1,
        "__TILE__L4": 1
      },
      "strategy": "S4",
      "rationale": "R0 only tested L0=flatten and it timed out, so the untested plain-pipeline L0 mode is the missing high-level candidate that can attack the 250x headroom without flatten's stage explosion."
    },
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "Flattening both branch outer loops L1/L2 at low PARA and no tiling targets the two II=4 pipelined branch nests named in the best design's diagnostics while avoiding the PARA*flatten stack that killed R0."
    },
    {
      "family": "F3",
      "strategy": "S2",
      "rationale": "Flattening the inner j-level loops L3/L4 only is a structurally distinct, never-synthesized flatten coupling that may bypass the non-perfect-parent flatten failures seen with outer-branch flattens."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "Single local toggle from the current best adds flatten to the first branch inner loop L3; it is cheap ground truth for whether the first II=4 stall reacts to flattening one level in."
    },
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "Single local toggle from the current best adds flatten to the second branch inner loop L4; it mirrors N3 and tests the second II=4 stall without stacking other flattens/PARAs."
    }
  ],
  "rules": [
    {
      "id": "demote_l0_flatten",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "R0 L0=flatten with all defaults TIMEOUT after 0 submodules; the time loop has two subloops and flattening it is the wrong structural move.",
      "evidence_keys": [
        "__PARA__L0-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"
      ]
    },
    {
      "id": "demote_para_flatten_l1_l4_stack",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 5
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L4",
            "values": ["flatten"]
          }
        ]
      },
      "rationale": "Every R0 probe combining L0 PARA>=5 with both L1 and L4 flatten timed out or lost fixed latency, so demote that joint stack while leaving lower-PARA flatten families eligible.",
      "evidence_keys": [
        "__PARA__L0-5.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-NA.__PIPE__L3-off.__PIPE__L4-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-8.__TILE__L3-1.__TILE__L4-1",
        "__PARA__L0-5.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-8.__TILE__L3-1.__TILE__L4-1"
      ]
    },
    {
      "id": "demote_highpara_tile_l2_l3",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 20
          },
          {
            "type": "slot_value_ge",
            "slot": "__TILE__L2",
            "value": 2
          },
          {
            "type": "slot_value_ge",
            "slot": "__TILE__L3",
            "value": 2
          }
        ]
      },
      "rationale": "R0 PARA20 with TILE_L2=8 and TILE_L3=18 produced NO_REPORT or lost fixed latency even with pipes off, so high outer PARA combined with deep branch tiling is a soft demotion.",
      "evidence_keys": [
        "__PARA__L0-20.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-8.__TILE__L3-18.__TILE__L4-1",
        "__PARA__L0-20.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-NA.__PIPE__L4-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-8.__TILE__L3-18.__TILE__L4-1"
      ]
    }
  ]
}