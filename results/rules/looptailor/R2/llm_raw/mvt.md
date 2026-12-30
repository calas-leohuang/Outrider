{
  "diagnosis": "valley — the 849-cycle point is the only known survivor of the high-parallelism valley at ~160 copies; adjacent 200-copy and 3840-copy shapes overflow/timeout, so the remaining useful search is local refinement around that winning combo and its memory/tile knobs.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "Raise L3 from 20 to 24 while keeping L1=8: this keeps copies=192 below the nearest known 200-copy overflow wall and consumes part of the 77%-DSP headroom."
    },
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "Counter-sweep L3 down to 16: the best bottleneck has achieved_II=2 from load scheduling, so lower load-port pressure may buy II=1 and beat the raw copy-count expectation."
    },
    {
      "neighbour": "N7",
      "strategy": "S3",
      "rationale": "Current best uses PIPE_L1=NA; switching it to off tests whether leaving the second-nest pipe unset is essential to the 849-cycle schedule or only incidental."
    },
    {
      "neighbour": "N10",
      "strategy": "S3",
      "rationale": "TILE_L1=2 is the only memory-shaping lever never tried near the fast design; the best report complains about load ops, so this directly probes whether a tile can remove the II=2 stall."
    }
  ],
  "rules": [
    {
      "id": "promote_best_shape",
      "kind": "promote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L0", "values": [32]},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [6, 8]},
          {"type": "slot_value_in", "slot": "__PARA__L3", "values": [16, 20, 24]},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]}
        ]
      },
      "rationale": "The only 849-cycle usable design lives at L0=32,L1=8,L3=20 with PIPE_L0=flatten and util=77%, so nearby combinations below the 200-copy overflow ceiling should be ranked upward.",
      "evidence_keys": ["__PARA__L0-32.__PARA__L1-8.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"]
    },
    {
      "id": "demote_l1_l3_over",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 10},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 20},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]}
        ]
      },
      "rationale": "With PIPE_L0=flatten, L1=10,L3=20 produced OVERFLOW at 200 copies while best-OK is 160 copies, so rank this over-copy side of the wall lower.",
      "evidence_keys": ["__PARA__L0-32.__PARA__L1-10.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"]
    },
    {
      "id": "demote_tile_l0",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "Every TILE_L0>1 attempt in the real reports is unusable/no-fixed-latency, while all usable designs keep TILE_L0=1; demote this tile axis.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-6.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-8.__TILE__L1-1"]
    },
    {
      "id": "demote_l2_l3_both_high",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L2", "value": 120},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 120}
        ]
      },
      "rationale": "Setting both inner loops to their maximum, L2=120 and L3=120, timed out before any submodule completed, even though its copy count was only 120.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-120.__PARA__L3-120.__PIPE__L0-NA.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"]
    }
  ]
}