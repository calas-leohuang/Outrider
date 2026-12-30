{
  "diagnosis": "valley — the L2=118 deep unroll is a 67.9x island at 296010 cycles while L1-only/L0-only and every flatten/tile0>1 alternative is flat or times out, so refine safely around that island before settling.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "Best uses only 5% FF and leaves a 4720-trip L0/L1 fused bottleneck; one legal row-unroll step is the least risky way to test whether the II=62 carried-dependence bottleneck can be shortened."
    },
    {
      "neighbour": "N7",
      "strategy": "S3",
      "rationale": "TILE_L1 has never been varied on the best L2=118 structure; changing only tiling does not raise copies/eff_parallel, so it can probe the memory/scheduling side of the II violation without flatten risk."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 118,
        "__PIPE__L0": "off",
        "__PIPE__L1": "",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "PIPE_L1=flatten timed out, but the empty non-flatten legal pipe value keeps the proven L2=118 copies and directly exercises the L1 side of the fused bottleneck."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 118,
        "__PIPE__L0": "",
        "__PIPE__L1": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "PIPE_L0=flatten timed out by itself, so the empty non-flatten legal pipe is a distinct scheduling probe on the same L0/L1 fused loop with no added copies."
    },
    {
      "family": "F3",
      "strategy": "S2",
      "rationale": "F3 is the only untested structural family; R0's L0=40 single lever was flat, but the meta-rule calls for one direct non-additive-family coverage probe to override that expectation if wrong."
    }
  ],
  "rules": [
    {
      "id": "r1_promote_l2deep_noflatten_tile1",
      "kind": "promote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L2", "values": [118]},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 1},
          {"type": "slot_value_le", "slot": "__PARA__L1", "value": 1},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off", ""]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["off", ""]},
          {"type": "slot_value_le", "slot": "__TILE__L0", "value": 1}
        ]
      },
      "rationale": "All low-latency usable runs keep the L2=118 unroll, no flatten, and TILE_L0=1, so variants of that exact safe loop group are the strongest known region.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-118.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "r1_demote_pipe1_flatten",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L1",
        "values": ["flatten"]
      },
      "rationale": "Every PIPE_L1=flatten run timed out even at effective-parallelism below or near the best-OK point, so the flatten schedule itself is a cliff.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-8.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-2.__TILE__L1-1",
        "__PARA__L0-2.__PARA__L1-8.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "r1_demote_pipe0_flatten",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0=flatten alone timed out at only one copy, so outer flatten is a hard scheduling cliff.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "r1_demote_tileL0_gt1",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "No usable design has TILE_L0>1 while every TILE_L0=2 run timed out, so this slot should stay at 1.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L1-2.__PARA__L2-16.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1"
      ]
    },
    {
      "id": "r1_demote_eff_gt118",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 118
      },
      "rationale": "No currently usable run exceeds effective parallelism 118 and measured failures start at 512, so only deliberately chosen low-overstack seed probes should cross that soft fence.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L1-2.__PARA__L2-16.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1",
        "__PARA__L0-16.__PARA__L1-16.__PARA__L2-16.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1"
      ]
    }
  ]
}