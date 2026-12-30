{
  "diagnosis": "Collapse: R1's own outer-raise ladder moved the current best from 864 to 863 but P=2/4/8 are all on a flat 863-865 plateau while the next outer-copy step already crosses the observed timeout fence, so the old rationale is refuted and remaining improvement must come from untested pipeline modes or structural families, not more outer parallelism.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 2,
        "__PARA__L0_0": 124,
        "__PARA__L0_1": 124,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "After R1, L0=2/4/8 are all within 863-865 cycles, so continuing to raise the outer factor is exhausted; PIPE='' is the legal L0-pipeline mode never measured on the proven inner-deep design and targets the carried-II bottleneck directly without additional copies."
    },
    {
      "point": {
        "__PARA__L0": 29,
        "__PARA__L0_0": 1,
        "__PARA__L0_1": 1,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 1
      },
      "strategy": "S2",
      "rationale": "Flatten at L0=16 achieved 962 cycles while L0=32 timed out at Pipeline_VITIS_LOOP_15_2, so L0=29 is the untested near-cliff flatten candidate that could break below 863 without adding inner-loop unroll."
    },
    {
      "family": "F4",
      "strategy": "S2",
      "rationale": "F4 is a legal unsynthesized structural family whose effective depth is 899, just below the observed 992 usable ceiling, probing a large-outer/single-inner coupling instead of the saturated inner-pair plateau."
    },
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "F1 completes the structural control far below the timeout fence: both inner loops at 124 but no outer copy, directly checking whether the outer unroll in the 863/864/865 plateau is actually necessary."
    }
  ],
  "rules": [
    {
      "id": "promote_inner_deep_low",
      "kind": "promote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0_0", "value": 124},
          {"type": "slot_value_ge", "slot": "__PARA__L0_1", "value": 124},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 8}
        ]
      },
      "rationale": "All low-latency usable no-flatten designs are the 124/124 inner pair with outer copy no more than 8 (863/864/865 cycles), so similar structural neighbours should be promoted over higher-copy stacks.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-4.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-8.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_tile_with_outer_para",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__TILE__L0", "value": 2},
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 2}
        ]
      },
      "rationale": "Every TILE>=2 design combined with outer PARA>=2 either lost fixed latency or timed out, while tile=1 is the only value appearing in the fast usable designs.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-2",
        "__PARA__L0-2.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-4",
        "__PARA__L0-4.__PARA__L0_0-4.__PARA__L0_1-1.__PIPE__L0-NA.__TILE__L0-8",
        "__PARA__L0-16.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-flatten.__TILE__L0-4"
      ]
    },
    {
      "id": "demote_flatten_l0_32",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 32}
        ]
      },
      "rationale": "Flatten L0=32 with tile=1 timed out during Pipeline_VITIS_LOOP_15_2, while L0=16 flatten was usable at 962 cycles, so the L0=32 flatten state should be demoted without forbidding the nearby L0=29 probe.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_eff_gt_992",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 992
      },
      "rationale": "The fastest usable point sits at effective parallelism 992 and the next joints into the timeout fence (1024+), so designs substantially over that usable ceiling should be ranked lower.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L0_0-32.__PARA__L0_1-1.__PIPE__L0-NA.__TILE__L0-1"
      ]
    }
  ]
}