{
  "diagnosis": "valley — the flatten+full-L2 point at 219677 is only a 1.35x improvement over the L2-only island at 296010 and still has 79x roofline headroom, so sweep the flatten family and untested current-best neighbours before treating it as settled.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "The best's max_util is only 5%; although no-flatten L0=2 slowed full-L2, with PIPE_L1=flatten the untested outer duplicate may reduce the serial outer overhead."
    },
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "L1=2 with no flatten was close to the L2-only island (300730 vs 296010), so adding the best's flatten plus one L1 duplicate is an untested lever against the II=46 bottleneck."
    },
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "The best has never been synthesised with TILE_L1=2 under flatten; tiling L1 changes the load pattern of the carried dependency that forces II=46."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 32,
        "__PIPE__L0": "off",
        "__PIPE__L1": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "PIPE_L1=NA with L2=32 already gives 305448; keeping flatten while lowering the unroll from 118 to 32 tests whether flatten's benefit survives at a lower, less scheduling-heavy unroll width."
    },
    {
      "point": {
        "__PARA__L0": 2,
        "__PARA__L1": 1,
        "__PARA__L2": 32,
        "__PIPE__L0": "off",
        "__PIPE__L1": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "The PIPE_L1=NA/L2=32 point is second-fastest at 305448 with only 3% util, so double L0 on this non-flatten pipeline to test whether outer duplication can be absorbed there."
    }
  ],
  "rules": [
    {
      "id": "promote_flatten_l2_full",
      "kind": "promote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PARA__L2", "values": [118]}
        ]
      },
      "rationale": "PIPE_L1=flatten with full L2 unroll is the best usable design at 219677 cycles, improving the 296010-cycle L2-only point.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-118.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1"]
    },
    {
      "id": "promote_pipe_na_l2_32",
      "kind": "promote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["NA"]},
          {"type": "slot_value_in", "slot": "__PARA__L2", "values": [32]}
        ]
      },
      "rationale": "PIPE_L1=NA with L2=32 is the strongest non-flatten coupling at 305448 cycles, while the same L2 with PIPE_L1=off is 26229041.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-32.__PIPE__L0-off.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"]
    },
    {
      "id": "demote_tile_l0_ge2",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "Both OK_NO_FIXED_LATENCY failures have TILE_L0=2, while every usable design keeps TILE_L0=1.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L1-1.__PARA__L2-4.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-118.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_pipe_l0_flatten",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0=flatten alone timed out at R0, and no usable design uses PIPE_L0=flatten.",
      "evidence_keys": ["R0_PIPE_L0-flatten_TIMEOUT"]
    }
  ]
}