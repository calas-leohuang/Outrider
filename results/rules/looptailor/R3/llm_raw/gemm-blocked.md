{
  "diagnosis": "valley - every R0/R1/R2 variant of the L2-flatten structure with PARA 2/4/8 lands at 102415 cycles with <1% util and the bottleneck's achieved_II scaling inversely with unrolling, so the current structure is saturated by a carried dependence rather than by resource pressure.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L2": 4,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "",
        "__PIPE__L3": "off",
        "__TILE__L0": 8,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S4",
      "rationale": "All synthesised L2-pipeline variants use flatten and land on the 102415 plateau; PIPE_L2='' is a legal mode never synthesised here, so try the same winning para/tile point with direct non-flatten pipelining."
    },
    {
      "point": {
        "__PARA__L2": 16,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S4",
      "rationale": "PARAL2=16 without flatten is the strongest non-plateau alternative at 125441 cycles; combine it with the never-tested PIPE_L3='' mode to pipeline the inner group while avoiding the PARA32+L3-flatten disaster."
    },
    {
      "point": {
        "__PARA__L2": 4,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "flatten",
        "__PIPE__L3": "off",
        "__TILE__L0": 4,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "TILE_L0 endpoints 8 and 1 both give the same 102415 plateau, so the untested midpoint TILE_L0=4 is a one-coordinate sweep of the best point."
    },
    {
      "point": {
        "__PARA__L2": 16,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "off",
        "__TILE__L0": 2,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "The PARAL2=16 / no-flatten probe was only tested at TILE_L0=1 and gave 125441; TILE_L0=2 is the legal untested neighbour on that non-plateau ridge."
    },
    {
      "point": {
        "__PARA__L2": 4,
        "__PIPE__L0": "",
        "__PIPE__L1": "off",
        "__PIPE__L2": "flatten",
        "__PIPE__L3": "off",
        "__TILE__L0": 8,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S4",
      "rationale": "L0 has a trip-64 envelope around the 102415-cycle bottleneck and only PIPE_L0=off/NA/flatten have been tried; the legal PIPE_L0='' mode is an untested structural lever on the outer loop."
    }
  ],
  "rules": [
    {
      "id": "demote_para64",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 64
      },
      "rationale": "Both PARAL2=64 synthesis attempts timed out at copies=64, well beyond every OK design with PARAL2 2-32.",
      "evidence_keys": ["R0_PARA64_L2flatten_TIMEOUT", "R0_PARA64_off_TIMEOUT"]
    },
    {
      "id": "demote_l3flatten_para32",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L3",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 32
          }
        ]
      },
      "rationale": "PARA32 with PIPE_L3=flatten regressed to 1053057 cycles while the same PARA32 without L3 flatten gives 124161.",
      "evidence_keys": ["R2_PARA32_PIPEL3flatten_1053057"]
    },
    {
      "id": "demote_l2flatten_para16_tile8",
      "kind": "demote",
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
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 16
          },
          {
            "type": "slot_value_ge",
            "slot": "__TILE__L0",
            "value": 8
          }
        ]
      },
      "rationale": "PARA16 + PIPE_L2=flatten + TILE_L0=8 fell to 164609 cycles, so flatten plus high PARA no longer rides the 102415 plateau.",
      "evidence_keys": ["R1_PARA16_L2flatten_TILE0_8_164609"]
    },
    {
      "id": "promote_l2flatten_lowpara",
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
      "rationale": "Every 102415-cycle usable design uses PIPE_L2=flatten with PARA_L2 2-8; keep this known-good structural core ranked while exploring away from the plateau.",
      "evidence_keys": ["R0_best_102415", "R1_PARA8_L2flatten_102415", "R2_PARA2_L2flatten_102415"]
    }
  ]
}