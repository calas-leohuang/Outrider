{
  "diagnosis": "near-optimal — the 2478-cycle PARA=494/flatten point has been reproduced across flatten/empty PIPE and TILE=1/2, while every other measured usable point is 2484 or slower; only small unmeasured legal neighbours in the same TILE=1 flatten/empty family remain.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 4,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "p2/flatten=2498 and p13/flatten=2484, so p4 fills the missing low-factor step and tests whether the valley continues downward."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "p8 is the untouched factor between p4 and p13, giving another data point on the exact-divisor valley shape."
    },
    {
      "point": {
        "__PARA__L0": 13,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "p13/flatten is the best non-full divisor at 2484; legal empty-PIPE mode on this exact divisor is still unmeasured and empty-PIPE matched flatten at full unroll."
    },
    {
      "point": {
        "__PARA__L0": 19,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "p19/flatten measured 2490; sweeping the unsynthesized empty-PIPE mode on the same exact divisor completes the R2 follow-up."
    },
    {
      "point": {
        "__PARA__L0": 26,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "p26/flatten measured 2493; empty-PIPE mode on factor 26 is the remaining exact-divisor check before closing the plateau."
    }
  ],
  "rules": [
    {
      "id": "promote_full_unroll_flatten_empty",
      "kind": "promote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 494
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["flatten", ""]
          }
        ]
      },
      "rationale": "Full L0 unroll with flatten or empty-PIPE gives the reproducible 2478-cycle winner, whereas PIPE=off on the same full unroll costs 19761 cycles.",
      "evidence_keys": [
        "__PARA__L0-494.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-494.__PIPE__L0-flatten.__TILE__L0-2",
        "__PARA__L0-494.__PIPE__L0-NA.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_full_unroll_off",
      "kind": "demote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 494
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off"]
          }
        ]
      },
      "rationale": "PARA=494 with PIPE=off synthesizes at 19761 cycles, so leaving full unroll in the un-flattened/off mode is destructive.",
      "evidence_keys": [
        "__PARA__L0-494.__PIPE__L0-off.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_low_para_tile2plus",
      "kind": "demote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 32
          },
          {
            "type": "slot_value_ge",
            "slot": "__TILE__L0",
            "value": 2
          }
        ]
      },
      "rationale": "Except at full 494 unroll, low/moderate PARA with TILE>=2 loses fixed latency or is non-usable, so such combined points are a failure cliff rather than a speedup.",
      "evidence_keys": [
        "__PARA__L0-16.__PIPE__L0-NA.__TILE__L0-8",
        "__PARA__L0-1.__PIPE__L0-flatten.__TILE__L0-2",
        "__PARA__L0-13.__PIPE__L0-flatten.__TILE__L0-8"
      ]
    },
    {
      "id": "demote_tile_ge4",
      "kind": "demote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 4
      },
      "rationale": "Measured TILE=4/8 variants are no-fixed-latency/non-usable, so large TILE is not an unexplored speedup region.",
      "evidence_keys": [
        "__PARA__L0-16.__PIPE__L0-NA.__TILE__L0-8",
        "__PARA__L0-13.__PIPE__L0-flatten.__TILE__L0-8"
      ]
    }
  ]
}