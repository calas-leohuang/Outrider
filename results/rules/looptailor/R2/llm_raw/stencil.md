{
  "diagnosis": "valley — the best 8074-cycle structure is an isolated low-util flatten-L0/PARA_L0=2 point beside a broad 12106-cycle plateau, while L0/L1 deep-parallel, high-TILE flatten, and joint-extreme couplings all give 23k+/timeouts/overflow, so this round pushes the winning valley's remaining legal levers and brackets it with one structural-family probe.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "The best 8074-cycle point is a low-util (8%) flatten-L0/PARA_L0=2 valley with no reported bottleneck; N1 raises PARA_L0 by the first legal step and is the most direct push of that winning structure."
    },
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L1": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S1",
      "rationale": "PARA_L0=4 is the largest legal value on the same flatten-L0 lever (4*62*3<1024); since the best leaves 92% util and 8074 cycles, this brackets whether PARA_L0=2 was a port sweet-spot or just the first step."
    },
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "TILE_L0 is the only remaining unset knob inside the winning flattened family, and an earlier PIPE_L0=flatten+TILE_L0=2 design synthesized OK, so N4 tests whether tiling L0 cooperates with PARA_L0=2 to go under 8074."
    },
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "Deep-para L1=31 with all pipelines off is an untested structural family, and its flattened cousin (PARA_L1=31 + PIPE_L1=flatten + TILE_L1=2) sits on the 12106-cycle plateau, giving this coverage probe a direct comparison anchor."
    },
    {
      "neighbour": "N6",
      "strategy": "S3",
      "rationale": "N6 puts the winning PARA_L0=2 factor onto the other flat-12106 structure (L1 flatten with PARA_L1=31), testing whether the 8074 breakthrough is specific to flattening L0 or transfers to the inner-flatten plateau."
    }
  ],
  "rules": [
    {
      "id": "promote_flatten_L0_unroll_2_4",
      "kind": "promote",
      "kernel": "stencil",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PARA__L0", "values": [2, 3, 4]}
        ]
      },
      "rationale": "The only point below the 12106 plateau is flatten-L0 with PARA_L0=2 (8074 cycles, 8% util, no bottleneck), so the same legal flatten valley with PARA_L0=3/4 is the best place to seek lower cycles.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L1-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_flatten_giant_tile_l0",
      "kind": "demote",
      "kernel": "stencil",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__TILE__L0", "value": 126}
        ]
      },
      "rationale": "PIPE_L0=flatten with TILE_L0=126 timed out even though its PARALLEL copies were only 1, while the same flatten with TILE_L0=1 or 2 is usable, so the flatten-with-full-tile combination should be demoted.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-126.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_para_l0_max_cross_l1",
      "kind": "demote",
      "kernel": "stencil",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 126},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 4}
        ]
      },
      "rationale": "Joint PARA_L0=126 with PARA_L1=4 both overflowed (load II=13 from limited ports) and timed out, so that joint corner should be ranked lower.",
      "evidence_keys": [
        "__PARA__L0-126.__PARA__L1-4.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-126.__PARA__L1-4.__PIPE__L0-NA.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1"
      ]
    }
  ]
}