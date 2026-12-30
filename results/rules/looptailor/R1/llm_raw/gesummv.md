{
  "diagnosis": "ladder: the __PARA__L1=90 single-lever probe is the clear winner at 373 cycles (87x gain) while using only 29% DSP utilization, so the best path is refining that structure and its near alternatives instead of jumping to an untested family.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 2,
        "__PARA__L1": 90,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "Current best has 29% max DSP utilization and higher util tracks better cycles; adding a single L0 parallel step is the nearest untried push of the L1=90 winner."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 90,
        "__PIPE__L0": "off",
        "__TILE__L0": 2
      },
      "strategy": "S3",
      "rationale": "Tile=8 destroyed fixed latency, but tile=2 is an exact divisor of the 90 trip and is an unexplored variant of the best design."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 90,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "The PIPE option '' has never been synthesized on the best point; it is a legal one-coordinate toggle that can reveal whether an explicit-pipeline gain remains."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 32,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "Lowering L1 from 90 to 32 tests whether 90-way parallelism is above or below the useful memory/scheduling sweet spot."
    },
    {
      "point": {
        "__PARA__L0": 18,
        "__PARA__L1": 1,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "The closest non-L1=90 structure, outer flatten with L0=15/16, is 586/577 cycles; L0=18 is its next legal unexplored step."
    }
  ],
  "rules": [
    {
      "id": "promote_l1_90_low_outer",
      "kind": "promote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L1",
            "value": 90
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 2
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off", ""]
          }
        ]
      },
      "rationale": "The L1=90 point is the fastest usable design by far, and keeping outer parallelism small avoids the collapse seen with large L0 values.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-90.__PIPE__L0-off.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_tile_ge8",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 8
      },
      "rationale": "Both synthesized TILE=8 designs lost fixed latency, so high TILE makes designs unusable regardless of their parallel structure.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-5.__PIPE__L0-NA.__TILE__L0-8",
        "__PARA__L0-1.__PARA__L1-1.__PIPE__L0-flatten.__TILE__L0-8"
      ]
    },
    {
      "id": "demote_large_l0_pipe_off",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 32
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off"]
          }
        ]
      },
      "rationale": "Large non-pipelined L0 parallelism is much slower than the best L1=90 structure (18k and 25k cycles), so it should not be ranked highly.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-1.__PIPE__L0-off.__TILE__L0-1",
        "__PARA__L0-32.__PARA__L1-15.__PIPE__L0-off.__TILE__L0-1",
        "__PARA__L0-90.__PARA__L1-1.__PIPE__L0-off.__TILE__L0-1"
      ]
    },
    {
      "id": "promote_flatten_l0_15_18",
      "kind": "promote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 15
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 18
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L1",
            "value": 1
          }
        ]
      },
      "rationale": "The flatten family with L0=15/16 is the only competing fast structure (586/577 cycles), so its legal L0=18 extension is worth promoting.",
      "evidence_keys": [
        "__PARA__L0-15.__PARA__L1-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-16.__PARA__L1-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    }
  ]
}