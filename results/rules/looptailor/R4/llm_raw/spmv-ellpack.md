{
  "diagnosis": "near-optimal — the 2478-cycle P=494/flatten/TILE=1 point has been reproduced in the full-unroll family, every usable TILE=1 neighbour lies in 2484–2561 cycles, and legal TILE>1 points consistently lose fixed latency, so the search is on a stable plateau rather than a valley with an obvious untried large win.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 26,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "P=26 is an exact divisor whose flatten and empty variants both give 2493 cycles, so the untouched off variant is the only remaining one-coordinate check in that family."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "P=8 flatten is 2489 cycles, the best sub-13 factor, and the empty-PIPE variant has not been synthesised; this fills the last blank-PIPE gap near the plateau."
    }
  ],
  "rules": [
    {
      "id": "promote_full_unroll_flatten",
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
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L0",
            "value": 1
          }
        ]
      },
      "rationale": "Only P=494 with flatten/empty-PIPE reaches 2478 cycles; empty-PIPE reproduced it and flatten is the current best, while P=494 off is 19761.",
      "evidence_keys": ["__PARA__L0-494.__PIPE__L0-flatten.__TILE__L0-1"]
    },
    {
      "id": "demote_tile_ge2",
      "kind": "demote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__TILE__L0",
            "value": 2
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 32
          }
        ]
      },
      "rationale": "Every legal tiled point with PARA<=32 either lost fixed latency or was otherwise unusable, whereas all usable cycle counts in this kernel come from TILE=1.",
      "evidence_keys": [
        "__PARA__L0-26.__PIPE__L0-flatten.__TILE__L0-2",
        "__PARA__L0-13.__PIPE__L0-NA.__TILE__L0-8"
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
      "rationale": "The same full unroll with PIPE=off synthesizes at 19761 cycles, so high PARALLEL alone must not be promoted without the flatten/empty-PIPE mode.",
      "evidence_keys": ["__PARA__L0-494.__PIPE__L0-off.__TILE__L0-1"]
    }
  ]
}