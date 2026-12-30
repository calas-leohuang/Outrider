{
  "diagnosis": "valley — 4295 cycles is a broad plateau reached by deep-L2, L0-flatten, L1-flatten and tile variants all bottlenecked on the same m1_load_1 II=32 problem, while R3's only excursion off it (PARA_L0=2,L2=64,PIPE_L0=off) moved to 6343, so no single lever remains and untested shallow-L0 balanced-copy structures are the useful residual region.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 2,
        "__PARA__L1": 1,
        "__PARA__L2": 64,
        "__PIPE__L0": "",
        "__PIPE__L1": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "R3 showed L0=2,L1=1,L2=64 with PIPE_L0=off gives the 6343/81%-util outlier; toggling only PIPE_L0 from off to the no-pragma mode that upgrades the L0=1 analogue from 131239 to 4295 tests the exact cliff below 6343."
    },
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L1": 16,
        "__PARA__L2": 64,
        "__PIPE__L0": "",
        "__PIPE__L1": "",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S4",
      "rationale": "This unsynthesized balanced design keeps total copies at best-OK's 4096 (4*16*64) while shifting parallelism from the fully-deep L1=64/L2=64 plateau to a shallower L0, probing whether the memory-port bottleneck can be scheduled better with a different unroll owner."
    },
    {
      "point": {
        "__PARA__L0": 2,
        "__PARA__L1": 32,
        "__PARA__L2": 64,
        "__PIPE__L0": "",
        "__PIPE__L1": "",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S4",
      "rationale": "Another legal 4096-copy rebalance from the known 4295 L1=32/L2=64 point: moving one L1 factor into L0 retains deep-L2 utility while making the copied path less one-sided."
    }
  ],
  "rules": [
    {
      "id": "promote_l1_deep_l2_deep_l0_shallow",
      "kind": "promote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 16},
          {"type": "slot_value_ge", "slot": "__PARA__L2", "value": 64},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 4}
        ]
      },
      "rationale": "Every low-latency deep design uses L2=64 with substantial L1 parallelism and shallow L0, while L0>=32 with L2=64 is slow or times out.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-64.__PIPE__L0-NA.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-64.__PARA__L2-64.__PIPE__L0-NA.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_tile_l0_ge2",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "TILE_L0=2 caused OK_NO_FIXED_LATENCY in two anchors and pragma_signal marks TILE_L0=2 as the fail boundary.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_l0_ge32_l2_ge64",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 32},
          {"type": "slot_value_ge", "slot": "__PARA__L2", "value": 64}
        ]
      },
      "rationale": "PARA_L0>=32 combined with PARA_L2=64 is consistently slow or a TIMEOUT across L1=1 and L1=2 variants.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-1.__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-2.__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_all_three_mid",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 16},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 16},
          {"type": "slot_value_ge", "slot": "__PARA__L2", "value": 16}
        ]
      },
      "rationale": "The evenly stacked L0=16,L1=16,L2=16 design TIMED OUT even though its copy product equals the best-OK product.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L1-16.__PARA__L2-16.__PIPE__L0-NA.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_pipe_off_flatten_low_l1",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_le", "slot": "__PARA__L1", "value": 4}
        ]
      },
      "rationale": "With PIPE_L0=off and PIPE_L1=flatten but little L1 parallelism, the flattened design stays near 131k cycles instead of reaching the 4295 plateau.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-4.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1"
      ]
    }
  ]
}