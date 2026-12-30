{
  "diagnosis": "near-optimal — 4295 cycles is a repeated plateau across L2-deep, PIPE_L0-flatten, PIPE_L1-flatten, and tile variants, all hitting the same outer-loop achieved-II=32 m1_load_1 load bottleneck, so only local refinement remains.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 2,
        "__PARA__L1": 1,
        "__PARA__L2": 64,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "The L2=64 probe already gives 4295 with L0=1, and all observed L0 failures are at L0>=16, so the smallest untested L0 step is the low-risk way to test the outer-loop trip boundary."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 2,
        "__PARA__L2": 64,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "L1 was a strong single lever but has never been tested as L1=2 together with the L2=64 4295 anchor, so this isolates the smallest L1 stacking effect."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 32,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "R2 shows 4295 persists at L2=32 when L1=64, so probing L2=32 at the cheap L1=1 anchor maps the plateau boundary on the winning dimension."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 64,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__TILE__L0": 2,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "No TILE_L0 variant has been tried on the exact L2=64 off/off anchor, so this directly probes the reported m1_load_1 load-port bottleneck through the only untouched tile slot."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "off",
        "__TILE__L0": 2,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "PIPE_L0=flatten alone reached 4295 with no deep parallelism, so adding the smallest TILE_L0 to that route tests whether the same load stall can be relieved with minimal resource."
    }
  ],
  "rules": [
    {
      "id": "promote_l2_deep_no_l0",
      "kind": "promote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 32
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 1
          }
        ]
      },
      "rationale": "All repeated 4295-cycle plateau designs parallelise L2 to at least 32 while leaving L0 at the default 1, whereas adding high L0 to an L2-deep design causes >141k cycles or timeout.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-64.__PARA__L2-64.__PIPE__L0-NA.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-64.__PIPE__L0-NA.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-2"
      ]
    },
    {
      "id": "demote_high_l0_with_l2",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 16
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 16
          }
        ]
      },
      "rationale": "Stacking high L0 with non-trivial L2 has produced only a timeout and multi-hundred-thousand-cycle usable designs, so the joint combination should be ranked lower.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L1-16.__PARA__L2-16.__PIPE__L0-NA.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-1.__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-2.__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_l0_off_with_l1_flatten",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          }
        ]
      },
      "rationale": "The PIPE_L0=off plus PIPE_L1=flatten combination is reproducibly very slow (131k+ cycles) while changing the same L1=flatten structure to PIPE_L0=NA gives 4295.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-4.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-2.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1"
      ]
    }
  ]
}