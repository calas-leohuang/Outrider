{
  "diagnosis": "valley: the 2478 best remains a narrow untiled full-unroll pocket (just 25 cycles below the 2503 baseline); all other measured usable points regress to >=2496, TILE>=2 causes OK_NO_FIXED_LATENCY, and the exact-divisor factors 13/19/26 plus the legal empty-PIPE mode are still unsynthesized.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 13,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "PARA=13 exactly divides L0's 494-trip count and is untested with TILE=1, probing whether the 2478 full-unroll result can be reached at far lower copies."
    },
    {
      "point": {
        "__PARA__L0": 19,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "PARA=19 exactly divides 494 and is untested with TILE=1, filling the unexamined exact-factor region between the 2496@16 and best 2478@494 flatten points."
    },
    {
      "point": {
        "__PARA__L0": 26,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "PARA=26 exactly divides 494 and is untested with TILE=1, giving a second exact-factor copy level that may stay on the 2478-cycle plateau without full 494-copy unrolling."
    },
    {
      "point": {
        "__PARA__L0": 494,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "The best point has only been synthesized with PIPE=flatten/NA/off; legal PIPE='' is the last untested neighbour of the 2478-cycle full-unroll design."
    }
  ],
  "rules": [
    {
      "id": "promote_exact_factor_untiled_flatten",
      "kind": "promote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PARA__L0",
            "values": [13, 19, 26]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["flatten", ""]
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L0",
            "value": 1
          }
        ]
      },
      "rationale": "PARA=494 plus flatten/untiled gives the only 2478-cycle point, and 13/19/26 are exact divisors of L0's 494 trips that remain untested at TILE=1.",
      "evidence_keys": ["__PARA__L0-494.__PIPE__L0-flatten.__TILE__L0-1"]
    },
    {
      "id": "demote_tile_ge2",
      "kind": "demote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "TILE>=2 with 16/32-way parallelism returns OK_NO_FIXED_LATENCY, and pragma_signal lists TILE high as FAIL, so tiling should be demoted for this kernel.",
      "evidence_keys": [
        "__PARA__L0-16.__PIPE__L0-off.__TILE__L0-4",
        "__PARA__L0-16.__PIPE__L0-flatten.__TILE__L0-4",
        "__PARA__L0-32.__PIPE__L0-flatten.__TILE__L0-2"
      ]
    },
    {
      "id": "demote_para494_pipe_off",
      "kind": "demote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 494
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off"]
          }
        ]
      },
      "rationale": "Explicitly turning PIPE off while fully unrolling L0 collapses to 19761 cycles, 8x worse than the same unroll with flatten/untouched.",
      "evidence_keys": ["__PARA__L0-494.__PIPE__L0-off.__TILE__L0-1"]
    }
  ]
}