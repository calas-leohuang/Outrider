{
  "diagnosis": "valley — the 6730-cycle best is a sharp flatten-L0 optimum (PARA_L0 2=8074, 3=6730, 4=12197) while the separate PIPE_L1-flatten/PARA_L0=2 structure sits at 8074 with only ~8% util, so targeted refinement should sweep that adjacent valley instead of restacking the same lever.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "R2's 8074 alternative has bottleneck trip 63 with achieved II 128; raising PARA_L0 2→3 is the legal adjacent step that gives the same 42-trip count as the 6730 best while keeping the lower-II PIPE_L1-flatten structure."
    },
    {
      "neighbour": "N6",
      "strategy": "S3",
      "rationale": "Within the PIPE_L1-flatten valley, PARA_L1 31→16 is an untested copy-pressure reduction that can reveal whether the 8074 point's achieved II 128 is a load-port sweet spot or merely an over-unrolled artifact."
    },
    {
      "neighbour": "N13",
      "strategy": "S3",
      "rationale": "The 8074 alternative uses TILE_L1=2 exactly at its legal limit, so the untested 2→1 step separates whether that tile factor is necessary for the fast schedule or is an extra structural constraint on the PIPE_L1-flatten family."
    }
  ],
  "rules": [
    {
      "id": "promote_l1flatten_outer3",
      "kind": "promote",
      "kernel": "stencil",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"] },
          { "type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"] },
          { "type": "slot_value_in", "slot": "__TILE__L0", "values": [1] },
          { "type": "slot_value_ge", "slot": "__PARA__L0", "value": 3 },
          { "type": "slot_value_le", "slot": "__PARA__L0", "value": 4 },
          { "type": "slot_value_ge", "slot": "__PARA__L1", "value": 16 },
          { "type": "slot_value_le", "slot": "__PARA__L1", "value": 31 },
          { "type": "slot_value_le", "slot": "__TILE__L1", "value": 2 }
        ]
      },
      "rationale": "The measured PIPE_L1-flatten family improves from 12106 to 8074 when PARA_L0 is raised 1→2, so the untested adjacent PARA_L0=3 form is the most promising continuation of that valley.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-31.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-2",
        "__PARA__L0-2.__PARA__L1-31.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-2"
      ]
    },
    {
      "id": "demote_flatten_l0_tile_l0_gt1",
      "kind": "demote",
      "kernel": "stencil",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"] },
          { "type": "slot_value_ge", "slot": "__TILE__L0", "value": 2 }
        ]
      },
      "rationale": "PIPE_L0=flatten combined with TILE_L0>1 has produced only a timeout at TILE_L0=126 and a no-fixed-latency result at TILE_L0=2, so this tile coupling should be deprioritized.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-126.__TILE__L1-1",
        "__PARA__L0-2.__PARA__L1-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-2.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_na_l1flatten_tile126",
      "kind": "demote",
      "kernel": "stencil",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_in", "slot": "__PIPE__L0", "values": ["NA"] },
          { "type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"] },
          { "type": "slot_value_in", "slot": "__TILE__L0", "values": [126] }
        ]
      },
      "rationale": "Two R2 stage-explosion timeouts share exactly PIPE_L0=NA, PIPE_L1=flatten and TILE_L0=126 even at relatively low effective parallelism, so this structural coupling should not be sampled again.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-4.__PIPE__L0-NA.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-126.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-16.__PIPE__L0-NA.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-126.__TILE__L1-1"
      ]
    }
  ]
}