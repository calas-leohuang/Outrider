{
  "diagnosis": "valley — flatten/TILE=1 is a confirmed 603-cycle plateau across L0<=10, but flatten with L0>=16 times out, flatten with TILE>1 loses fixed latency, and the no-flatten/deep-para pipeline family is stuck at 803/806, so the current best cannot be scaled by simply pushing its winning levers.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "family": "F4",
      "strategy": "S2",
      "rationale": "F4 is the remaining untested sibling-deep family (L0+L2 path) and gives structural coverage when the flatten plateau is blocked by stage-explosion and no-fixed-latency failures."
    },
    {
      "point": {
        "__PARA__L0": 16,
        "__PARA__L1": 118,
        "__PARA__L2": 118,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "The no-flatten PIPE='' family is usable at 803/806 for L0=1/32/40, so checking the untested L0=16 cross-point on the same full-sibling-para structure is safe and fills the gap between the no-flatten plateau and the flatten timeout."
    },
    {
      "point": {
        "__PARA__L0": 5,
        "__PARA__L1": 118,
        "__PARA__L2": 118,
        "__PIPE__L0": "",
        "__TILE__L0": 2
      },
      "strategy": "S4",
      "rationale": "TILE>1 has only been tested with flatten where it loses fixed latency; combining a small no-flatten tile with the fastest full-sibling no-flatten structure probes the only major untested axis."
    }
  ],
  "rules": [
    {
      "id": "demote_flatten_high_para",
      "kind": "demote",
      "kernel": "jacobi-1d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 16},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]}
        ]
      },
      "rationale": "flatten is robust to 603 cycles at L0<=10, but L0=16 and L0=20 flatten both time out in stage explosion.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-20.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_flatten_tile_gt1",
      "kind": "demote",
      "kernel": "jacobi-1d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__TILE__L0", "value": 2},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]}
        ]
      },
      "rationale": "flatten with TILE>1 loses fixed latency, as seen for flatten/TILE=2 with L0=1.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-2"
      ]
    },
    {
      "id": "promote_flatten_exact_plateau",
      "kind": "promote",
      "kernel": "jacobi-1d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__TILE__L0", "values": [1]},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 10}
        ]
      },
      "rationale": "every observed flatten/TILE=1 design with L0 from 1 to 10 reaches 603 cycles, while no other family has beaten 803.",
      "evidence_keys": [
        "__PARA__L0-5.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-10.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    }
  ]
}