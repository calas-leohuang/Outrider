{
  "diagnosis": "near-optimal — the two mirrored L0=2 plus L1-or-L2=2, L3=L4=88 designs both reach 8681 cycles (4.1x floor, 36% util), while flatten, L0=NA, and higher L0 plateaus bracket the region, so refine that confirmed core and probe the one untried pipeline mode.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "The L1=2 and L2=2 mirrors are individually equal; enabling L2=2 on the L1=2 best is the untried symmetric completion and keeps the same deepest-path parallelism."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "L1=2 is a confirmed active factor and max_util is only 36%, so L1=4 probes whether the useful axis can take another doubling before the memory-port/II warning becomes fatal."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 4,
        "__PARA__L2": 1,
        "__PARA__L3": 88,
        "__PARA__L4": 88,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "L0=2,L1=2 is best while L0=4,L1=1 plateaus, so this balanced L0=1,L1=4 variant separates whether the L1 factor or the L0 factor is the real enabler at the same eff_parallel=352."
    },
    {
      "point": {
        "__PARA__L0": 2,
        "__PARA__L1": 2,
        "__PARA__L2": 1,
        "__PARA__L3": 88,
        "__PARA__L4": 88,
        "__PIPE__L0": "",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "The best diag still reports its bottleneck as pipelined:false; flatten on L0 was fatal but the empty-string pipeline mode on L0 is untested, so this attacks that bottleneck directly."
    }
  ],
  "rules": [
    {
      "id": "promote_leg1_2",
      "kind": "promote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L0", "values": [2]},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [2]},
          {"type": "slot_value_in", "slot": "__PARA__L3", "values": [88]},
          {"type": "slot_value_in", "slot": "__PARA__L4", "values": [88]}
        ]
      },
      "rationale": "The fastest usable design is this exact L0=2,L1=2,L3=88,L4=88 core; candidates matching it should be ranked high.",
      "evidence_keys": ["__PARA__L0-2.__PARA__L1-2.__PARA__L2-1.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"]
    },
    {
      "id": "promote_leg2_2",
      "kind": "promote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L0", "values": [2]},
          {"type": "slot_value_in", "slot": "__PARA__L2", "values": [2]},
          {"type": "slot_value_in", "slot": "__PARA__L3", "values": [88]},
          {"type": "slot_value_in", "slot": "__PARA__L4", "values": [88]}
        ]
      },
      "rationale": "The symmetric L2=2 mirror also reaches 8681, so both sibling-leg two-factor cores are the known-good family.",
      "evidence_keys": ["__PARA__L0-2.__PARA__L1-1.__PARA__L2-2.__PARA__L3-88.__PARA__L4-88.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"]
    },
    {
      "id": "demote_flatten_l0",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0=flatten produced NO_REPORT, while all usable designs leave PIPE_L0 off or use an untested pipeline mode.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"]
    },
    {
      "id": "demote_multi_flatten",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "multi_flatten_same_nest",
        "count": 2
      },
      "rationale": "Two flattens in the same loop tree caused a synthesis timeout when combined with L2=88, so avoid stacking flatten pragmas.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-88.__PARA__L3-1.__PARA__L4-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-88.__TILE__L2-1"]
    },
    {
      "id": "demote_flatten_l2",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L2",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L2=flatten on a lower-parallel point lost fixed latency with II=9 due to limited memory ports, so flattening this descendant is dangerous.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-16.__PARA__L4-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-8.__TILE__L2-1"]
    },
    {
      "id": "eff_fence_356",
      "kind": "demote",
      "kernel": "jacobi-2d",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 356
      },
      "rationale": "Usable designs top out at eff_parallel=356 and timeouts start beyond it, so keep the predictor pool from favoring overstacked copies on the same deepest path.",
      "evidence_keys": []
    }
  ]
}