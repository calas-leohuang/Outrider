{
  "diagnosis": "near-optimal — the confirmed L1=90 full-unroll axis has been refined from 373 to 328 cycles; with only 9.9x above the loose memory floor, further effort should stay near this best structure plus one structural coverage probe.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Tests the single remaining local step on the winning 328-cycle anchor (L0 2->3) while keeping L1=90 and PIPE=off; best max_util 58% leaves room for one more L0 step."
    },
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "F2 is the only untested structural family in the menu; two moderate PARAs can behave jointly differently than the L1=90-only ladder, so force it as the coverage probe rather than assuming from the L1=32 point."
    }
  ],
  "rules": [
    {
      "id": "promote_l1_90_l0_le4",
      "kind": "promote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PARA__L1",
            "values": [90]
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 4
          }
        ]
      },
      "rationale": "L1=90 is the proven 86.9x single-lever axis and the best 328-cycle point adds only a small L0=2, so rank this local family above partial-L1 or high-L0 alternatives.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L1-90.__PIPE__L0-off.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_tile_with_l1_90",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PARA__L1",
            "values": [90]
          },
          {
            "type": "slot_value_ge",
            "slot": "__TILE__L0",
            "value": 2
          }
        ]
      },
      "rationale": "TILE_L0=2 with L1=90 produced OK_NO_FIXED_LATENCY instead of a usable cycle count, so tiling on this fully-unrolled inner path should be demoted.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-90.__PIPE__L0-off.__TILE__L0-2"
      ]
    },
    {
      "id": "fence_eff_1620",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 1620
      },
      "rationale": "HLS timeouts begin just beyond the observed usable eff_parallel ceiling of 1620, so demote over-aggressive joint-parallel designs as a reversible soft fence.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-2.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-30.__PARA__L1-2.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-32.__PARA__L1-32.__PIPE__L0-NA.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_high_l0_pipe_not_off",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["NA", ""]
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 30
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L1",
            "value": 2
          }
        ]
      },
      "rationale": "All three timeouts share this exact PIPE-not-off with large L0 and L1>=2; Vitis dies in Pipeline_VITIS_LOOP_19_1, while the same L0/L1 region with PIPE=off synthesizes.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-2.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-30.__PARA__L1-2.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-32.__PARA__L1-32.__PIPE__L0-NA.__TILE__L0-1"
      ]
    }
  ]
}