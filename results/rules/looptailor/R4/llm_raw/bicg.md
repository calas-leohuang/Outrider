{
  "diagnosis": "valley/near-optimal — the 636-cycle design sits in the full-L2/PIPE-flatten/TILE1 basin with L0=4, its PIPE-off/NA siblings are 757-848, high L1 full-L2 or high-L1 flatten combinations time out, so only small refinements around this basin remain useful.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L1": 2,
        "__PARA__L2": 116,
        "__PIPE__L1": "flatten",
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "In the PIPE-off full-L2 basin, raising L1 from 1 to 2 never regressed (761→757 at L0=4), so apply the same one-step L1 refinement to the PIPE-flatten best."
    },
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L1": 4,
        "__PARA__L2": 116,
        "__PIPE__L1": "flatten",
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "Keep probing the same confirmed full-L2/flatten valley one more legal L1 rung up; copies stay well below the 1856 cliff and the resource headroom at 636 is only 19%."
    },
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "The only strong non-full-L2 point is the 818-cycle L1=16/L2=32 structural outlier, so cover the untested mild L1=8/L2=29 bridge of that partial-L2 family without approaching the timeout cliff."
    }
  ],
  "rules": [
    {
      "id": "promote_fullL2_flatten_lowL1",
      "kind": "promote",
      "kernel": "bicg",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_ge", "slot": "__PARA__L2", "value": 116 },
          { "type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"] },
          { "type": "slot_value_le", "slot": "__PARA__L1", "value": 4 },
          { "type": "slot_value_le", "slot": "__PARA__L0", "value": 8 },
          { "type": "slot_value_le", "slot": "__TILE__L1", "value": 1 }
        ]
      },
      "rationale": "The confirmed 636-cycle optimum is exactly full L2 + PIPE flatten + TILE1 at low L1 and moderate L0, so remaining designs in this valley rank above partial-L2 or TILE>1 structures.",
      "evidence_keys": [
        "__PARA__L0-4.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-flatten.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_fullL2_tile_gt1",
      "kind": "demote",
      "kernel": "bicg",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_ge", "slot": "__TILE__L1", "value": 2 },
          { "type": "slot_value_ge", "slot": "__PARA__L2", "value": 116 }
        ]
      },
      "rationale": "Full-L2 designs with TILE2 lost fixed latency in two independent trials, while the usable fast version is TILE1.",
      "evidence_keys": [
        "__PARA__L0-4.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-2",
        "__PARA__L0-4.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-NA.__TILE__L1-2"
      ]
    },
    {
      "id": "demote_l1_ge16_fullL2",
      "kind": "demote",
      "kernel": "bicg",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_ge", "slot": "__PARA__L1", "value": 16 },
          { "type": "slot_value_ge", "slot": "__PARA__L2", "value": 116 }
        ]
      },
      "rationale": "Both L1=16/L2=116 and L1=32/L2=116 timed out, so stacking large L1 on full L2 is the explicit scheduling cliff.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-16.__PARA__L2-116.__PIPE__L1-NA.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-116.__PIPE__L1-NA.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_flatten_l1_ge31",
      "kind": "demote",
      "kernel": "bicg",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_ge", "slot": "__PARA__L1", "value": 31 },
          { "type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"] }
        ]
      },
      "rationale": "Flatten with L1=32 timed out from stage explosion even at L2=1, so high L1 flatten is not a safe way to extend the alternative 717-cycle structure.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-1.__PIPE__L1-flatten.__TILE__L1-1"
      ]
    }
  ]
}