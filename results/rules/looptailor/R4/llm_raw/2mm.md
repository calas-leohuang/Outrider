{
  "diagnosis": "near-optimal — best is 2979 cycles, only 3.5x above the compute floor, its dominant loop already achieves II=1 with 31% DSP utilization, so remaining moves should be local refinements around the deep L4=70/L5=50 modest-L2/L3 anchor rather than new flatten or far structural families.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "L3 2->4 already improved the L2=1/deep-L4-L5 anchor from 3979 to 3179; apply the same one-step L3 increase to the best L2=2 anchor to attack its second-nest bottleneck."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "L2 showed a non-additive joint benefit with L3 (4579 with L2=2 alone, 3979 with L3=2 alone, 2979 with both); test the next L2 step while keeping L3=2."
    },
    {
      "neighbour": "N31",
      "strategy": "S3",
      "rationale": "Coverage of L3=5 on the 3179 alternative anchor without PIPE_L3 flatten; the only prior L3=5 timeout had PIPE_L3 flatten, while this legal neighbor omits that flatten mechanism."
    }
  ],
  "rules": [
    {
      "id": "promote_deep_inner_moderate_middle",
      "kind": "promote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_ge", "slot": "__PARA__L4", "value": 70 },
          { "type": "slot_value_ge", "slot": "__PARA__L5", "value": 50 },
          { "type": "slot_value_le", "slot": "__PARA__L2", "value": 4 },
          { "type": "slot_value_le", "slot": "__PARA__L3", "value": 5 }
        ]
      },
      "rationale": "The two fastest usable designs both have max inner L4=70/L5=50 with modest middle L2/L3 and no II violations; this is the winning structural region.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-2.__PARA__L3-2.__PARA__L4-70.__PARA__L5-50.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-NA.__PIPE__L3-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-4.__PARA__L4-70.__PARA__L5-50.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-NA.__PIPE__L3-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_l1_flatten",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L1",
        "values": ["flatten"]
      },
      "rationale": "Every attempt with PIPE_L1 flatten, both alone and with PIPE_L0 flatten, timed out with stage explosion.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_pipe_l3_flatten_with_deep_l4",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_in", "slot": "__PIPE__L3", "values": ["flatten"] },
          { "type": "slot_value_ge", "slot": "__PARA__L4", "value": 32 }
        ]
      },
      "rationale": "Deep L4 with PIPE_L3 flatten was killed during VITIS_LOOP_17_1 stage explosion; keep PIPE_L3 not-flatten when L4 is aggressively parallelized.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-4.__PARA__L4-70.__PARA__L5-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-5.__PARA__L4-70.__PARA__L5-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    }
  ]
}