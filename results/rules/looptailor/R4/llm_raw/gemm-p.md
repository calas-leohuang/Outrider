{
  "diagnosis": "Valley: the L0=20/L3=70 best is immediately surrounded by timeouts on any extra lever (L0=30, L1=2, L2=2), while the only second fast pocket is L0=4/L1=16/L3=32/PIPE_L2=NA at 17056 with 5% util — so I stop stacking the collapsed best combo and refine/explore that distinct pocket plus the closest non-collapsed best neighbour.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 16,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 70,
        "__PIPE__L0": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "Only legal downward step from best's L0=20 to 16, testing whether L0=20 is at the top of a shallow plateau while avoiding the failing +L1/L2 variants."
    },
    {
      "point": {
        "__PARA__L0": 20,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 70,
        "__PIPE__L0": "",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "The best's bottleneck is an unpipelined L0 trip-3 loop; flatten on L0 timed out, so test the untested non-flatten PIPE_L0 value on the exact winning para combo."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PARA__L1": 16,
        "__PARA__L2": 1,
        "__PARA__L3": 32,
        "__PIPE__L0": "off",
        "__PIPE__L2": "",
        "__TILE__L0": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "R3 proved the L0=4/L1=16/L2=1/L3=32/PIPE_L2=NA pocket reaches 17056 with only 5% util; double L0 to 8 in that pocket while keeping L2=1 to exploit the unused resource room without stacking the collapsed best combo."
    },
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L1": 16,
        "__PARA__L2": 1,
        "__PARA__L3": 70,
        "__PIPE__L0": "off",
        "__PIPE__L2": "",
        "__TILE__L0": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "From that same 17056 pocket, raise only L3 from 32 to 70 — the axis with the largest measured single-lever gain — while keeping L0=4 and L1=16 low-complexity anchors."
    },
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L1": 32,
        "__PARA__L2": 1,
        "__PARA__L3": 32,
        "__PIPE__L0": "off",
        "__PIPE__L2": "",
        "__TILE__L0": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "From the same 17056 pocket, raise L1 from 16 to 32 because max_util is only about 5%, so this structurally distinct sibling axis has resource headroom."
    }
  ],
  "rules": [
    {
      "id": "promote_best_l3_ladder",
      "kind": "promote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 8},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 20},
          {"type": "slot_value_in", "slot": "__PARA__L3", "values": [70]},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [1]},
          {"type": "slot_value_in", "slot": "__PARA__L2", "values": [1]}
        ]
      },
      "rationale": "All successful fast L3=70 designs keep L1=L2=1 and L0 in the 8-20 window; adding L1/L2 or pushing L0 above 20 times out.",
      "evidence_keys": [
        "__PARA__L0-20.__PARA__L1-1.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1",
        "__PARA__L0-8.__PARA__L1-1.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1",
        "__PARA__L0-10.__PARA__L1-1.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "promote_alt_empty_l2_pocket",
      "kind": "promote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L0", "values": [4, 8]},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [16, 32]},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 32},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L2", "values": [""]}
        ]
      },
      "rationale": "The only near-best non-collapsed pocket is L0=4/L1=16/L3=32 with PIPE_L2=NA/empty at 17056 and 5% util, so promote that exact family and its mild upward variants.",
      "evidence_keys": [
        "__PARA__L0-4.__PARA__L1-16.__PARA__L2-1.__PARA__L3-32.__PIPE__L0-off.__PIPE__L2-NA.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l0_high_l3_high_l1",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 20},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 70},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 2}
        ]
      },
      "rationale": "Adding even L1=2 onto the winning L0=20/L3=70 stack timed out, so demote that combination.",
      "evidence_keys": [
        "__PARA__L0-20.__PARA__L1-2.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l0_high_l3_high_l2",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 20},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 70},
          {"type": "slot_value_ge", "slot": "__PARA__L2", "value": 2}
        ]
      },
      "rationale": "Adding even L2=2 onto the winning L0=20/L3=70 stack timed out, so demote that combination.",
      "evidence_keys": [
        "__PARA__L0-20.__PARA__L1-1.__PARA__L2-2.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l0_30_l3_70",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 30},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 70}
        ]
      },
      "rationale": "The direct L0=30 climb of the winning L3=70 stack timed out, so demote that further outer push.",
      "evidence_keys": [
        "__PARA__L0-30.__PARA__L1-1.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_pipe_l0_flatten",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0=flatten timed out even at the all-default para point, so demote flatten on this outer multi-subloop structure.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    }
  ]
}