{
  "diagnosis": "Ladder: current best came from a single PIPE_L0-flatten lever (640149->83506), still has ~99.5x roofline headroom and 96% of its latency in the second/line29-33 nest, so continue the flatten ladder on the sibling L1 while sampling alternate flatten/deep-para families.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N7",
      "strategy": "S1",
      "rationale": "Extend the proven PIPE_L0-flatten lever to the sibling second nest by toggling PIPE_L1 off->flatten; this directly attacks the best design's 96% VITIS_LOOP_29_4_VITIS_LOOP_33_5 bottleneck."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "With PIPE_L0 flatten retained, bump __PARA__L3 from 1 to 2 as a conservative second-nest parallelism probe; per-slot evidence rates L3 parallelism usable and max_util is only 40%."
    },
    {
      "family": "F10",
      "strategy": "S2",
      "rationale": "The PIPE_L2/PIPE_L3 flatten family synthesized near 102k with small PARA in R0; test its all-PARA-default form as a lower-copy inner-flatten alternative to outer L0 flatten."
    },
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "PARA_L2=50 and PARA_L3=80 are each separately usable single levers on different nests, so F1 provides the missing simultaneous separate-path deep-para family."
    }
  ],
  "rules": [
    {
      "id": "prom_l0flat",
      "kind": "promote",
      "kernel": "2mm",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0 flatten alone cut baseline cycles from 640149 to 83506 and remains the strongest known lever, so refinements should preserve this winning axis.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"]
    },
    {
      "id": "dem_l4_70",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L4",
        "value": 70
      },
      "rationale": "PARA_L4=70 alone timed out in kernel_2mm_Pipeline_VITIS_LOOP_15_1 while all usable designs keep L4=1.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-70.__PARA__L5-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"]
    },
    {
      "id": "dem_l0_40",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L0",
        "value": 40
      },
      "rationale": "PARA_L0=40 appears only on a 5600-copy TIMEOUT, while L0=32 variants synthesize, so max-L0 combinations should not be ranked first.",
      "evidence_keys": ["__PARA__L0-40.__PARA__L1-1.__PARA__L2-2.__PARA__L3-1.__PARA__L4-70.__PARA__L5-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"]
    },
    {
      "id": "dem_l2flat_high",
      "kind": "demote",
      "kernel": "2mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 32
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L3",
            "values": ["flatten"]
          }
        ]
      },
      "rationale": "The only probe with PIPE_L2 flatten, PIPE_L3 flatten, and high PARA_L2 was killed in VITIS_LOOP_23_22, so demote that stage-explosion combination.",
      "evidence_keys": ["__PARA__L0-5.__PARA__L1-1.__PARA__L2-32.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"]
    }
  ]
}