{
  "diagnosis": "valley — flatten/TILE=1 with L0<=10 and no inner PARAs is a confirmed 603-cycle plateau, while the no-flatten deep-PARA sibling family sits at 801-806 and flatten+P0>=16 or flatten+TILE>1 times out/loses fixed latency, so the current best is a narrow confirmed valley rather than a scalable ladder.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "family": "F4",
      "strategy": "S2",
      "rationale": "F4 is an untested legal sibling-couple family with L0=20 and L2=32; the all-deep no-flatten family is flat at 801-806 and flatten is a narrow plateau/timeout cliff, so this probes a missing off-flatten structural region."
    },
    {
      "point": {
        "__PARA__L0": 20,
        "__PARA__L1": 118,
        "__PARA__L2": 118,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "P0=20 with both inner loops at 118 is the untested midpoint of the 16/32/40 deep-para 803 plateau; it tests whether moderate outer parallelism has any slope on the no-flatten path."
    },
    {
      "neighbour": "N7",
      "strategy": "S3",
      "rationale": "The fastest no-flatten usable structure reached 801 at TILE=2 with only 19% max util; stepping TILE 2->4 tests whether tiling can move the no-flatten family below 801 or hits the no-fixed-latency tile cliff."
    }
  ],
  "rules": [
    {
      "id": "promote_flatten_plateau_l0_le10",
      "kind": "promote",
      "kernel": "jacobi-1d",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 10
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L1",
            "value": 1
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L2",
            "value": 1
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L0",
            "value": 1
          }
        ]
      },
      "rationale": "flatten/TILE=1 with L0<=10 and no inner unroll repeatedly synthesized to 603 cycles with low util, making it the only confirmed best-latency structure.",
      "evidence_keys": [
        "__PARA__L0-5.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_flatten_l0_ge16",
      "kind": "demote",
      "kernel": "jacobi-1d",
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
            "value": 16
          }
        ]
      },
      "rationale": "PIPE=flatten at L0=16 and L0=20 timed out while the same mode at L0<=10 is the 603-cycle best, so flatten beyond L0=10 crosses a scheduling cliff.",
      "evidence_keys": [
        "__PARA__L0-20.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-16.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_flatten_tile_gt1",
      "kind": "demote",
      "kernel": "jacobi-1d",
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
            "slot": "__TILE__L0",
            "value": 2
          }
        ]
      },
      "rationale": "flatten/TILE=1 gives the fixed 603-cycle best, whereas flatten with TILE>1 produced no-fixed-latency outcomes or worse cycles such as 860.",
      "evidence_keys": [
        "__PARA__L0-5.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-8",
        "__PARA__L0-8.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-4"
      ]
    }
  ]
}