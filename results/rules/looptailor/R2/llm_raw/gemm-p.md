{
  "diagnosis": "ladder — the confirmed winning stack is L0=8 with L3=70 (36661 -> 19269 cycles, still 15.6x above the compute floor at only 9% util), so keep climbing that ladder while toggling the PIPE axis that already rescued a similar point.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N6",
      "strategy": "S3",
      "rationale": "Toggling PIPE_L2 off->NA on the current best tests the same PIPE change that improved a very similar L0=4/L3=32 design from 112456 to 20671 cycles, attacking the unpipelined bottleneck without increasing copies."
    },
    {
      "point": {
        "__PARA__L0": 20,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 70,
        "__PIPE__L0": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L2": 1
      },
      "strategy": "S1",
      "rationale": "Raising only L0 from 8 to 20 cleanly turns the 60-trip outer loop into 3 chunks, with 20*70=1400 effective copies just inside the 1600 usable-eff fence, while max_util remains low enough to absorb the extra outer parallelism."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "A one-step L0 increase to 10 gives a cheap non-aggressive probe of whether the L0=8 rung is on the improving side of the outer ladder."
    },
    {
      "family": "F8",
      "strategy": "S2",
      "rationale": "Pure L2-flatten is the one untested flatten-family design that does not carry the TILE_L0=8/L1=16 combo responsible for all previous no-fixed-latency flatten failures, so it fairly covers the flatten structural region."
    }
  ],
  "rules": [
    {
      "id": "promote_l0_l3_combo",
      "kind": "promote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_ge", "slot": "__PARA__L0", "value": 4 },
          { "type": "slot_value_ge", "slot": "__PARA__L3", "value": 32 }
        ]
      },
      "rationale": "Every strong usable design parallelises both L0 and L3 together; pure L3=70 was 9.3x and stacking L0=8 on it produced the 19269-cycle best.",
      "evidence_keys": [
        "__PARA__L0-8.__PARA__L1-1.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_eff_over_1600",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 1600
      },
      "rationale": "The combo-cliff evidence shows usable effective parallelism tops at 1600, with a far-larger L0=60/L1=70 point timing out; keep ladder climbs below this soft fence.",
      "evidence_keys": [
        "__PARA__L0-60.__PARA__L1-70.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-NA.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l2flatten_with_tile_l0_gt1",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_in", "slot": "__PIPE__L2", "values": ["flatten"] },
          { "type": "slot_value_ge", "slot": "__TILE__L0", "value": 2 }
        ]
      },
      "rationale": "Combining TILE_L0=8 with PIPE_L2=flatten produced only OK_NO_FIXED_LATENCY memory-port/II failures, so demote that exact structural combination.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-16.__PARA__L2-2.__PARA__L3-1.__PIPE__L0-off.__PIPE__L2-flatten.__TILE__L0-8.__TILE__L2-1",
        "__PARA__L0-1.__PARA__L1-16.__PARA__L2-10.__PARA__L3-1.__PIPE__L0-off.__PIPE__L2-flatten.__TILE__L0-8.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_tile_l2_gt1",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L2",
        "value": 2
      },
      "rationale": "The only TILE_L2=2 point was OK_NO_FIXED_LATENCY because pipelining could not hit its target; all usable designs keep TILE_L2=1.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-2"
      ]
    },
    {
      "id": "demote_pipe_l0_flatten",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0=flatten timed out even at all-default parallel factors, so it should be ranked below other structural choices.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    }
  ]
}