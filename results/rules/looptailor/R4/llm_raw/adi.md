{
  "diagnosis": "valley — the fastest usable region is the symmetric all-inner-16/29 valley (best 254321 vs all29 254881), all-inner-32 and most flatten/outer attempts time out, and the remaining bottleneck is an unpipelined trip-40 outer loop, so refine this valley and probe the one untried outer-pipeline direction.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 16,
        "__PARA__L4": 16,
        "__PARA__L5": 16,
        "__PARA__L6": 16,
        "__PIPE__L0": "",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "Fastest usable design's bottleneck is 100% on a non-pipelined trip-40 loop, and only L0 flatten has been tried (TIMEOUT), never a plain L0 pipeline; probe the untried way to attack that outer bottleneck."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 8,
        "__PARA__L4": 8,
        "__PARA__L5": 8,
        "__PARA__L6": 8,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "All-inner-16 and all-inner-29 are nearly tied while all-inner-32 times out, so sweep the low side of the valley to see whether the unpipelined-outer bound can be reached with less scheduling pressure."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 16,
        "__PARA__L4": 16,
        "__PARA__L5": 32,
        "__PARA__L6": 16,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "Pragma signal marks L4/L5 parallelism as USABLE, and the only OK higher-L5 trials include L5=32; raise L5 alone from the proven 16 to 32 without jointly overstacking all inner loops."
    },
    {
      "family": "F6",
      "strategy": "S2",
      "rationale": "L6 is an untested second-path rung: L3+L6=58 reached 442801 vs L3-only 447881, but no isolated L6=58 design has been synthesized, so use this systematic family coverage probe."
    }
  ],
  "rules": [
    {
      "id": "promote_inner_valley",
      "kind": "promote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_ge", "slot": "__PARA__L3", "value": 16 },
          { "type": "slot_value_ge", "slot": "__PARA__L4", "value": 16 },
          { "type": "slot_value_ge", "slot": "__PARA__L5", "value": 16 },
          { "type": "slot_value_ge", "slot": "__PARA__L6", "value": 16 },
          { "type": "slot_value_le", "slot": "__PARA__L3", "value": 29 },
          { "type": "slot_value_le", "slot": "__PARA__L4", "value": 29 },
          { "type": "slot_value_le", "slot": "__PARA__L5", "value": 32 },
          { "type": "slot_value_le", "slot": "__PARA__L6", "value": 29 },
          { "type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"] }
        ]
      },
      "rationale": "The three fastest usable designs all sit in the all-inner 16/29 valley with L5 reaching at most 32, while no all32 variant survives.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-16.__PARA__L4-16.__PARA__L5-16.__PARA__L6-16.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-29.__PARA__L4-29.__PARA__L5-29.__PARA__L6-29.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-29.__PARA__L4-29.__PARA__L5-32.__PARA__L6-29.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_all_inner_overstack",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_ge", "slot": "__PARA__L3", "value": 32 },
          { "type": "slot_value_ge", "slot": "__PARA__L4", "value": 32 },
          { "type": "slot_value_ge", "slot": "__PARA__L5", "value": 32 },
          { "type": "slot_value_ge", "slot": "__PARA__L6", "value": 32 }
        ]
      },
      "rationale": "The all-inner-32 design died during Pipeline VITIS_LOOP_47_2 with stage explosion, and all58 joint attempts also time out, so demote stacking all four inner slots to 32+.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-32.__PARA__L4-32.__PARA__L5-32.__PARA__L6-32.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_para_l1",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L1",
        "value": 2
      },
      "rationale": "Every attempt with __PARA__L1>1 timed out, from L1=58 alone to L1=2 stacked on L3/L6, and no usable design has L1 raised above 1.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-58.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_para_l2",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 2
      },
      "rationale": "Every high __PARA__L2 design timed out, including L2=58 alone and L2=2 stacked on L3/L6, while no usable design has L2 above 1.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-58.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_double_flatten",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "multi_flatten_same_nest",
        "count": 2
      },
      "rationale": "All double-flatten designs with L1 flatten plus L2 flatten timed out, including the strongest near-valley attempts with nonzero outer PARAs.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-29.__PARA__L2-4.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    }
  ]
}