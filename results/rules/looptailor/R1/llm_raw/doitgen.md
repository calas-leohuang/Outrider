{
  "diagnosis": "valley — the only usable point is the all-default baseline while every R0 variant near it either lost fixed latency from __TILE__L1=2 or timed out from outer __PIPE__L0 flatten/NA, leaving >300x roofline headroom and an untested L1-flatten structural family.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "flatten",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S2",
      "rationale": "Try the only enumerated structural family, flattening the shared middepth L1 while keeping L0 off and all tiles at 1: it directly attacks the unpipelined L0/L1 bottleneck without the outer-flatten timeout or tile-induced nolat seen in R0."
    },
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "R0's L2-flatten run synthesized but was unusable only because __TILE__L1=2 removed fixed latency; resetting tiles to 1 tests the legal flattened-inner design with a cycle count while staying far from the resource cliff."
    },
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "NA",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "PIPE__L1=NA was synthesizable in R0 without L0 flatten; keeping all tiles at 1 isolates whether L1 pipelining alone can reduce the 292501-cycle unpipelined bottleneck."
    },
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "PIPE__L2=NA already appeared only in OK_NO_FIXED R0 combos polluted by __TILE__L1=2; with default tiles this probes inner-loop pipelining while preserving fixed latency."
    },
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "NA",
        "__PIPE__L2": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "The analogous R0 combo with PIPE__L1=NA and PIPE__L2=flatten did not time out even with __TILE__L1=2; clearing the tile and keeping L0 off tests a middle+inner stacked pipeline for the large unclaimed roofline headroom."
    }
  ],
  "rules": [
    {
      "id": "demote_L0_nonoff",
      "kind": "demote",
      "kernel": "doitgen",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["NA", "flatten"]
      },
      "rationale": "Every R0 design with __PIPE__L0=NA or flatten timed out/killed while scheduling the top VITIS_LOOP_11_1 pipeline, while all nontimeout designs kept L0 off.",
      "evidence_keys": [
        "__PIPE__L0-NA.__PIPE__L1-off.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-2.__TILE__L2-1",
        "__PIPE__L0-NA.__PIPE__L1-NA.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-2.__TILE__L2-1",
        "__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_TILE_L1_gt1",
      "kind": "demote",
      "kernel": "doitgen",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L1",
        "value": 2
      },
      "rationale": "The only usable R0 point has __TILE__L1=1; all __TILE__L1=2 R0 points either lost fixed latency (OK_NO_FIXED) or timed out when combined with outer non-off PIPE.",
      "evidence_keys": [
        "__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-2.__TILE__L2-1",
        "__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-2.__TILE__L2-1",
        "__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-2.__TILE__L2-1"
      ]
    },
    {
      "id": "promote_F1_L1_flatten_tile1",
      "kind": "promote",
      "kernel": "doitgen",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["off"]
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L0",
            "value": 1
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L1",
            "value": 1
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L2",
            "value": 1
          }
        ]
      },
      "rationale": "F1 is the only enumerated structural family, avoids the verified L0 timeout and tile-nolat mechanisms, and targets the current best's 100% unpipelined VITIS_LOOP_11_1_VITIS_LOOP_14_2 bottleneck.",
      "evidence_keys": [
        "__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "promote_N5_L2_flatten_tile1",
      "kind": "promote",
      "kernel": "doitgen",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["off"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L0",
            "value": 1
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L1",
            "value": 1
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L2",
            "value": 1
          }
        ]
      },
      "rationale": "This legal neighbour differs from a synthesizable R0 L2-flatten point only by removing the __TILE__L1=2 that caused no fixed latency, so it is a promising compute-bound inner-pipeline design.",
      "evidence_keys": [
        "__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-2.__TILE__L2-1"
      ]
    }
  ]
}