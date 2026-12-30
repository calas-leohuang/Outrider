{
  "diagnosis": "valley: every attempt around the best L2-flatten/PARA_L2-4/8 point lands at 102415 cycles despite max_util ~1%, target II=1 and 249x headroom, so the winning structure is saturated by a carried dependence and next gains need a different structural family.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "R1 showed PARA_L2=32 with no L2 flatten is usable at 124161 cycles while PARA_L2=16 with L2 flatten is worse, so fill the untested PARA_L2=16/no-flatten structural family between the p4/no-flatten and p32/no-flatten evidence."
    },
    {
      "point": {
        "__PARA__L2": 32,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S4",
      "rationale": "The p32/L2-off design is the strongest non-flatten evidence, so put the flatten on the deepest legal loop L3 instead of L2 to test whether the carried-dependence bottleneck changes when the flattened body is the innermost structure."
    },
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "Sweep the current best anchor down from PARA_L2=4 to 2, the only missing lower step on the L2-flatten plateau, to separate the p1->p4 gain from flatten saturation."
    }
  ],
  "rules": [
    {
      "id": "tile2_nolat",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L2",
        "value": 2
      },
      "rationale": "Every usable design keeps TILE_L2=1; raising it to 2 produced OK_NO_FIXED_LATENCY in both tested variants.",
      "evidence_keys": [
        "__PARA__L2-16.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-2.__TILE__L3-1",
        "__PARA__L2-16.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-flatten.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-2.__TILE__L3-1"
      ]
    },
    {
      "id": "para64_timeout",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 64
      },
      "rationale": "PARA_L2=64 timed out both with flatten and with no flatten, while PARA_L2=32 was usable.",
      "evidence_keys": [
        "__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__PIPE__L3-off.__TILE__L0-8.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1",
        "__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "l2flatten_moderate_para",
      "kind": "promote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L2",
            "value": 8
          }
        ]
      },
      "rationale": "All 102415-cycle designs share PIPE_L2=flatten with modest PARA_L2<=8, so this combo is the confirmed fast structure.",
      "evidence_keys": [
        "__PARA__L2-4.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "flatten_l0_demote",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0=flatten measured the baseline 262153 cycles and also makes the productive PARA_L2>1 / L2-flatten structure illegal.",
      "evidence_keys": [
        "__PARA__L2-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    },
    {
      "id": "flatten_l1_demote",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L1",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L1=flatten alone stayed at baseline 262153 cycles and blocks the L2-flatten/PARA_L2 structure that produces the current best.",
      "evidence_keys": [
        "__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__PIPE__L3-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1"
      ]
    }
  ]
}