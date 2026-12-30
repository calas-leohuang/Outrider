{
  "diagnosis": "near-optimal - the 6921-cycle best is only 3.2x above compute floor, and the only adjacent R3 push (L2=2) regressed, so remaining work is refining the exact L1=4/L3=L4=88 off-pipeline core and testing the still-unmeasured roof/flatten boundaries rather than broad exploration.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "Tests the single untried upward L1 step from the 6921 design; if L1=8 preserves the all-off L3=L4=88 core it may use the remaining LUT headroom, and if not it maps the copies=704 roof."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "Fills the L1=2 lower neighbour so the 6921 best's L1=4 optimum is confirmed as a real local minimum rather than an artifact of the sparse sampled grid."
    },
    {
      "family": "F9",
      "strategy": "S2",
      "rationale": "All previous flatten timeouts occurred with high PARALLEL/tile factors; F9 is the clean low-parallelism flatten coupling and is the one structural-family item not actually synthesized in this form."
    }
  ],
  "rules": [
    {
      "id": "promote_best_off_core",
      "kind": "promote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 1},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [4]},
          {"type": "slot_value_le", "slot": "__PARA__L2", "value": 2},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 88},
          {"type": "slot_value_ge", "slot": "__PARA__L4", "value": 88},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L2", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__TILE__L0", "values": [1]},
          {"type": "slot_value_in", "slot": "__TILE__L1", "values": [1]},
          {"type": "slot_value_in", "slot": "__TILE__L2", "values": [1]}
        ]
      },
      "rationale": "The 6921 and 6961 fastest usable designs both carry L1=4, L2<=2, L3=L4=88, and all pipe slots off, so the exact all-off core is the confirmed winning combo to promote.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-4.__PARA__L2-1.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1",
        "__PARA__L0-1.__PARA__L1-4.__PARA__L2-2.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_pipe_l0_flatten",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "The only L0-flatten probe produced NO_REPORT, so promoting L0 flatten is unsafe while all successful fast designs keep L0 off.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l0_l1_full_inner_stack",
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
      "rationale": "The analogous L0=2/L1=4/L3=L4=88 stack timed out, so stacking outer-loop and inner-full parallelism is a known bad combination.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L1-4.__PARA__L2-1.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l1_l2_equal_high_full_inner",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 4},
          {"type": "slot_value_ge", "slot": "__PARA__L2", "value": 4},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 88},
          {"type": "slot_value_ge", "slot": "__PARA__L4", "value": 88}
        ]
      },
      "rationale": "The exact L1=4/L2=4/L3=L4=88 design produced NO_REPORT, while L2=2 already regressed, so pushing both L1 and L2 high on the full inner core is past the cliff.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-4.__PARA__L2-4.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    }
  ]
}