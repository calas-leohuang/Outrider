{
  "diagnosis": "ladder - the 864-cycle best is a no-flatten structure with L0=2 plus both inner unrolls at 124 and only 15% max util, so the obvious next step is to keep that exact fast coupling and raise the under-used outer __PARA__L0.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "From the best 864-cycle point, raising __PARA__L0 from 2 to 4 is the first legal outer-parallel step; copies stay far below the observed failure region."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PARA__L0_0": 124,
        "__PARA__L0_1": 124,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S1",
      "rationale": "More aggressive continuation of the best's coupling: inner-unroll product at L0=8 is about 4x the best's requested copies, still below the 1984 usable effective-parallelism top and compatible with the best's 15% resource headroom."
    },
    {
      "neighbour": "N7",
      "strategy": "S3",
      "rationale": "TILE is the only untouched coordinate of the best design and the kernel is memory-bound, so a 1-coordinate tile change is a cheap test for removing the line18 II=6 carried-load stall."
    }
  ],
  "rules": [
    {
      "id": "promote_full_inner_outer_no_flatten",
      "kind": "promote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_ge", "slot": "__PARA__L0", "value": 2 },
          { "type": "slot_value_ge", "slot": "__PARA__L0_0", "value": 124 },
          { "type": "slot_value_ge", "slot": "__PARA__L0_1", "value": 124 },
          { "type": "slot_value_in", "slot": "__PIPE__L0", "values": ["", "NA"] }
        ]
      },
      "rationale": "The 864-cycle best uses exactly this no-flatten joint structure, not any single inner unroll alone.",
      "evidence_keys": ["__PARA__L0-2.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1"]
    },
    {
      "id": "promote_moderate_flatten",
      "kind": "promote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"] },
          { "type": "slot_value_le", "slot": "__PARA__L0", "value": 16 }
        ]
      },
      "rationale": "Flatten with moderate outer parallelism produced the second-fastest 962-cycle design, while flatten timed out only when pushed to 29+.",
      "evidence_keys": ["__PARA__L0-16.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-flatten.__TILE__L0-1"]
    },
    {
      "id": "demote_pipe_off",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["off"]
      },
      "rationale": "Every real PIPE=off point in this kernel's evidence is slow (44k-60k cycles); the fast designs are flatten or the no-explicit-pipeline best.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-off.__TILE__L0-1",
        "__PARA__L0-1.__PARA__L0_0-1.__PARA__L0_1-124.__PIPE__L0-off.__TILE__L0-1",
        "__PARA__L0-116.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-off.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_eff_gt_1984",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 1984
      },
      "rationale": "The only timeout sits at effective parallelism 3596 while all usable designs top at 1984, so soft-demote beyond that fence.",
      "evidence_keys": ["__PARA__L0-29.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-flatten.__TILE__L0-1"]
    }
  ]
}