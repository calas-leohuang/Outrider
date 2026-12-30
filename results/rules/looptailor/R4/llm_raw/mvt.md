{
  "diagnosis": "valley — the 849-cycle basin is confirmed for L0∈{30,32}, L1=8, L3=10..24, PIPE_L0∈{flatten,NA}, PIPE_L1=NA, while PIPE=off collapses to 35-45k and tile or L1=10-with-high-L3 siblings overflow/timeout, so the remaining useful seeds are just-below-fence refinements plus one structural coverage probe.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 32,
        "__PARA__L1": 10,
        "__PARA__L2": 1,
        "__PARA__L3": 10,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "Keep known-good L3=10 but step L1 from 8 to 10 so the product is 100, just below the L1=10/L3=12 overflow boundary, testing whether a shorter outer trip can break the 849 plateau."
    },
    {
      "point": {
        "__PARA__L0": 32,
        "__PARA__L1": 8,
        "__PARA__L2": 2,
        "__PARA__L3": 20,
        "__PIPE__L0": "NA",
        "__PIPE__L1": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "R3 proved PIPE_L0=NA/PIPE_L1=NA with L2=1 is also 849; adding a small L2=2 on the first nest exercises an untested low-L2 refinement while keeping phase2 at its proven 849 shape."
    },
    {
      "point": {
        "__PARA__L0": 32,
        "__PARA__L1": 12,
        "__PARA__L2": 1,
        "__PARA__L3": 16,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "L1=8 leaves a phase2 outer trip of 15; L1=12 with L3=16 keeps the same 192 effective copies as a known-OK 849 shape while shortening that trip, and is deliberately outside the L1=10 high-L3 overflow demote."
    },
    {
      "family": "F9",
      "strategy": "S2",
      "rationale": "F9 is the only structural-menu entry that flattens the second nest without also flattening the first or adding a large inner factor, so this one coverage probe tests whether a pure PIPE_L1=flatten path is a structurally different fast route."
    }
  ],
  "rules": [
    {
      "id": "promote_849_basin",
      "kind": "promote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 30},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [6, 8]},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 10},
          {"type": "slot_value_le", "slot": "__PARA__L3", "value": 24},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten", "NA", ""]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["NA", ""]},
          {"type": "slot_value_le", "slot": "__TILE__L0", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L1", "value": 1}
        ]
      },
      "rationale": "Every USABLE design in the 849-cycle valley has this joint L0/L1/L3/PIPE/TILE shape, while moving off it in any direction either stays at 849 or collapses to 865+.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-10.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_pipe1_off_high_para",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["off"]},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 6}
        ]
      },
      "rationale": "Explicitly setting PIPE_L1=off alongside any meaningful L1 parallelism converts the fast valley into ~45k-cycle designs, so it should be demoted when the predictor ranks high-para phase2 candidates.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-10.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_l1_10_high_l3",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 30},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [10]},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 12}
        ]
      },
      "rationale": "The only two L1=10 points with L0=32 and L3>=12 both OVERFLOW, so demote that boundary while leaving the untested L1=10,L3=10 seed alive.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-10.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-10.__PARA__L2-1.__PARA__L3-12.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_tile0_high_basin",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__TILE__L0", "value": 2},
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 30},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [8]}
        ]
      },
      "rationale": "Raising TILE_L0 to 2 on the best basin design causes synthesis TIMEOUT, so do not let tile changes stack onto the winning high-parallelism shape.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-2.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_tile1_high_basin",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__TILE__L1", "value": 2},
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 30},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [8]},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 20}
        ]
      },
      "rationale": "Raising TILE_L1 to 2 on the exact best shape times out, so the winning valley should be kept at TILE_L1=1.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-2"
      ]
    },
    {
      "id": "demote_pipe0_off_high_phase2",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"]},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 8},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 10}
        ]
      },
      "rationale": "Even with the excellent phase2 shape, setting PIPE_L0=off makes phase1 non-pipelined and costs ~35.9k cycles instead of 849, so off should not be ranked for this valley.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-off.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"
      ]
    }
  ]
}