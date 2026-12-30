{
  "diagnosis": "valley — full L2=118 is a 67.9x island, but R1's refinement attempts around it did not improve (L1=2+L2=118 -> 300730, tile-L1 no-latency, L0-only -> baseline), so this round probes untested structural couplings instead of another near-best chisel.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "F1 tests the untested middle L2 dose 32: L2=118 is the fast island and L2=2 is near-baseline, so this reveals whether the full-unroll cliff is required or whether a smaller body can still feed the same pipelining benefit with less scheduling pressure."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PIPE__L0": "off",
        "__PIPE__L1": "",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S4",
      "rationale": "All fast evidence so far manually unrolls L2 with PIPE off; turning on an explicit PIPE on L1 while leaving L2 unrolled is an untested coupling that lets HLS auto-unroll L2 and pipeline the row loop, potentially attacking the observed II=62 carried-dependency ridge from a different schedule."
    }
  ],
  "rules": [
    {
      "id": "promote_l2_118",
      "kind": "promote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 118
      },
      "rationale": "Every low-latency usable point has full L2 unroll; no other slot alone moved cycles below 16M without it.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-118.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_tile_l1_gt_1",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L1",
        "value": 2
      },
      "rationale": "TILE_L1=2 and TILE_L1=4 on the L2=118 anchor both synthesized without fixed latency, so tile-L1 variants are not usable.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-118.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-4",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-118.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-2"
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
      "rationale": "The only PIPE_L0=flatten probe timed out even at default unroll, so outer flatten is a bad structural family for this kernel.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_flatten_l1_with_para",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L1",
            "value": 2
          }
        ]
      },
      "rationale": "PIPE_L1=flatten combined with L1 unroll >=2 timed out in every attempted variant, so such flatten couplings should be ranked lower.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-8.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-2.__TILE__L1-1",
        "__PARA__L0-4.__PARA__L1-8.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-2.__TILE__L1-1",
        "__PARA__L0-2.__PARA__L1-8.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_eff_par_gt_236",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 236
      },
      "rationale": "Usable designs top out at effective parallelism 236; larger joint unrolls timed out, so down-rank over-parallelised points while keeping reversible sampling.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L1-16.__PARA__L2-16.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1",
        "__PARA__L0-16.__PARA__L1-2.__PARA__L2-16.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1"
      ]
    }
  ]
}