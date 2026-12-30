{
  "diagnosis": "valley — the 849-cycle basin is confirmed across L3=12/15/16/20/24 with L0=32, L1=8, PIPE_L0=flatten, while PIPE_L1=off collapses to ~45k and L1=10 variants overflow/time out, so refine the remaining untried one-coordinate sides of that winning shape.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "Current 849 variants all use PIPE_L1=NA, while PIPE_L1=off collapses to 44763; flatten is the remaining untested pipeline state at this anchor and may change how the L1 body is scheduled."
    },
    {
      "neighbour": "N6",
      "strategy": "S3",
      "rationale": "The best still reports achieved II=2 with load-port warnings; TILE_L1=2 timed out, so probe the untried TILE_L0=2 memory-side coordinate instead."
    }
  ],
  "rules": [
    {
      "id": "promote_best_trio",
      "kind": "promote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L0", "values": [32]},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [8]},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]}
        ]
      },
      "rationale": "All 849-cycle survivors share L0=32, L1=8 and flattened L0, with L3 free to vary over 12-24, so preserve this winning trio in candidate ranking.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-16.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-24.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_pipeL1_off_with_flatL0",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["off"]}
        ]
      },
      "rationale": "The same winning shape with PIPE_L1=off is 44763 rather than 849, so demote that off combination and let the NA/pipelined state rank first.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_L1_ge10_with_flatL0_and_L3",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 10},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 10}
        ]
      },
      "rationale": "L1=10 with flattened L0 overflows at both L3=20 and L3=12, while L1=8 remains the safe low-cycle choice.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-10.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-10.__PARA__L2-1.__PARA__L3-12.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_tileL1_high",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L1",
        "value": 2
      },
      "rationale": "The only TILE_L1=2 attempt on the otherwise-849 point timed out, and every usable low-cycle design has TILE_L1=1.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-2"
      ]
    }
  ]
}