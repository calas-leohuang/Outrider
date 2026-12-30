{
  "diagnosis": "valley — flatten/TILE=1 gives a robust 603-cycle plateau across L0 1/2/4/5/8, the no-flatten deep-para family is stuck at 803/806, and flatten L0=20 times out while R1 tile variants lost fixed latency, so the current best is a narrow confirmed valley rather than a scalable ladder.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 10,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 1
      },
      "strategy": "S1",
      "rationale": "Flatten/TILE=1 is a 603-cycle plateau for L0<=8 while L0=20 times out; L0=10 is the immediate untested point that probes where the plateau/cliff boundary lies without jumping to the already-failed L0=20."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 32,
        "__PARA__L2": 32,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S2",
      "rationale": "No-flatten deep-para designs reach 803-806 when L1/L2 are high, but L1=32/L2=32 is untested and is the cheapest way to see whether the deep-para plateau already starts at 32 or requires 118."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 32,
        "__PARA__L2": 32,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "The legal non-off, non-flatten PIPE mode is untested here, and it permits explicit sibling parallelism that flatten forbids, so PIPE='' with moderate L1/L2 parallelism is a structurally distinct region that may pipeline the recurrence while keeping both spatial loops open."
    }
  ],
  "rules": [
    {
      "id": "promote_flatten_tile1_low_l0",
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
            "value": 8
          },
          {
            "type": "slot_value_in",
            "slot": "__TILE__L0",
            "values": [1]
          }
        ]
      },
      "rationale": "Every flatten/TILE=1 design with L0 1/2/4/5/8 synthesized at 603 cycles, the confirmed fastest family; candidate ordering should stay anchored on this plateau.",
      "evidence_keys": [
        "__PARA__L0-5.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-8.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-4.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_flatten_tile_gt_1",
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
      "rationale": "Raising TILE under flatten produced OK_NO_FIXED_LATENCY in two attempts and a slower 860-cycle design in another, so TILE>1 is not a useful refinement axis for the 603-cycle flatten structure.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-8",
        "__PARA__L0-5.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-2"
      ]
    },
    {
      "id": "demote_flatten_l0_ge_20",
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
            "value": 20
          }
        ]
      },
      "rationale": "Flatten with L0=20 timed out even though flatten with L0<=8 was OK, so high outer unrolling on the flatten pipeline is a cliff rather than a speed-up path.",
      "evidence_keys": [
        "__PARA__L0-20.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    }
  ]
}