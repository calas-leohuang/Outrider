{
  "diagnosis": "valley — current best is 102415 cycles (2.56x above baseline) but still 249x above its 411-cycle compute floor, with the bottleneck pipelined at achieved II=100 vs target=1 and <1% LUT utilization: a structural valley rather than a saturated optimum.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L2": 8,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "flatten",
        "__PIPE__L3": "off",
        "__TILE__L0": 8,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S1",
      "rationale": "All 102415-cycle designs keep PARA_L2=4 + PIPE_L2=flatten at <1% LUT utilization, so raising only PARA_L2 to 8 tests whether the safe, winning structure still has speedup headroom before the PARA_L2=64 timeout wall."
    },
    {
      "point": {
        "__PARA__L2": 1,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "flatten",
        "__PIPE__L3": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S2",
      "rationale": "PIPE_L2=flatten appears in every 102415-cycle design but has never been synthesized without PARA_L2=4, so this legal default-PARA family isolates how much of the win comes from the L2 flatten alone."
    },
    {
      "point": {
        "__PARA__L2": 1,
        "__PIPE__L0": "off",
        "__PIPE__L1": "flatten",
        "__PIPE__L2": "off",
        "__PIPE__L3": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S2",
      "rationale": "Flattening L1 instead of L2 is a structurally different enclosing pipeline than the current II=100 bottleneck loop and may change the carried-dependence schedule without stacking two flattens."
    },
    {
      "point": {
        "__PARA__L2": 4,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "off",
        "__TILE__L0": 8,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "Removing only PIPE_L2=flatten from the best while keeping PARA_L2=4 and TILE_L0=8 tests whether the flatten or the parallel factor is actually responsible for the 102415-cycle result."
    },
    {
      "point": {
        "__PARA__L2": 16,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "flatten",
        "__PIPE__L3": "off",
        "__TILE__L0": 8,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S1",
      "rationale": "PARA_L2=64 timed out but PARA_L2=32 is usable elsewhere, so an intermediate PARA_L2=16 on the exact winning L2-flatten structure probes whether the best path accelerates toward the large compute headroom before the cliff."
    }
  ],
  "rules": [
    {
      "id": "promote_l2flatten_para4",
      "kind": "promote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PARA__L2",
            "values": [4]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["flatten"]
          }
        ]
      },
      "rationale": "The exact combination PARA_L2=4 and PIPE_L2=flatten is the only synthesized structure that reaches 102415 cycles, while all structures without that combo are no better than 139273 cycles or time out.",
      "evidence_keys": [
        "__PARA__L2-4.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__PIPE__L3-off.__TILE__L0-8.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_para_l2_64",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 64
      },
      "rationale": "Every synthesized PARA_L2=64 design timed out, and pragma_signal reports the usable PARA_L2 range as 1-32 with high->FAIL, so ranking such designs higher would waste synthesis slots.",
      "evidence_keys": [
        "__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__PIPE__L3-off.__TILE__L0-8.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1",
        "__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_pipe_l0_flatten",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "The only PIPE_L0=flatten probe returned the baseline 262153 cycles, and legal cross-slot constraints prevent it from combining with the L2 flatten that produced the best, so it is unlikely to attack the II=100 bottleneck.",
      "evidence_keys": [
        "__PARA__L2-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    }
  ]
}