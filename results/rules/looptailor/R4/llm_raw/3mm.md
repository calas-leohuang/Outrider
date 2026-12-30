{
  "diagnosis": "near-optimal — best is 3745 cycles, only 3.4x above the 1105-cycle compute floor, and every larger L4/L5 variant tried in R3 regressed (18545/17145/9268), so the remaining moves are 1-coordinate sweeps and pipeline toggles of the winning point.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "L0=2 has never been synthesized with the exact winning L4=2,L5=2 pair, so this is the highest-value untouched first-nest outer-loop sweep of the best."
    },
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "L3=2 was neutral on the full L6/L7/L8 family without L4/L5, but it is untested with the exact winning pair and targets the first-nest pipeline that is still 58% of 3745 cycles."
    },
    {
      "neighbour": "N15",
      "strategy": "S3",
      "rationale": "PIPE L3 flatten has never been combined with full innermost PARA; it is a legal pipeline toggle that attacks the src_line-22 bottleneck in the best design."
    },
    {
      "neighbour": "N17",
      "strategy": "S3",
      "rationale": "PIPE L4 flatten on the exact winning combo is untested and targets the L4/L7 second-nest residual that L4=2 partially opened."
    }
  ],
  "rules": [
    {
      "id": "promote_winning_full_inner_combo",
      "kind": "promote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PARA__L4",
            "values": [2]
          },
          {
            "type": "slot_value_in",
            "slot": "__PARA__L5",
            "values": [2]
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L6",
            "value": 60
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L7",
            "value": 80
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L8",
            "value": 50
          }
        ]
      },
      "rationale": "The only 3745-cycle design is exactly this combo; L4/L5 values below or above it give >=5145/6705 cycles.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-2.__PARA__L5-2.__PARA__L6-60.__PARA__L7-80.__PARA__L8-50.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-NA.__PIPE__L4-NA.__PIPE__L5-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1"
      ]
    },
    {
      "id": "demote_eff_parallel_gt_320",
      "kind": "demote",
      "kernel": "3mm",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 320
      },
      "rationale": "Usable points top out at eff_parallel=320 while timeouts/overflows sit beyond it, so overly joint designs should be demoted as a soft tractability fence.",
      "evidence_keys": [
        "__PARA__L0-10.__PARA__L1-1.__PARA__L2-1.__PARA__L3-10.__PARA__L4-1.__PARA__L5-1.__PARA__L6-60.__PARA__L7-80.__PARA__L8-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__PIPE__L5-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1"
      ]
    },
    {
      "id": "demote_l4_ge4_on_full_inner",
      "kind": "demote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L4",
            "value": 4
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L6",
            "value": 60
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L7",
            "value": 80
          }
        ]
      },
      "rationale": "L4=4 on the full-inner family regressed to 18545/17145 cycles, so avoid raising the winning L4=2 factor to 4.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-4.__PARA__L5-1.__PARA__L6-60.__PARA__L7-80.__PARA__L8-50.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-NA.__PIPE__L4-NA.__PIPE__L5-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1"
      ]
    },
    {
      "id": "demote_l5_ge4_on_full_inner",
      "kind": "demote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L5",
            "value": 4
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L6",
            "value": 60
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L8",
            "value": 50
          }
        ]
      },
      "rationale": "L5=4 on the full-inner family regressed to 9268 cycles whether L4=1 or L4=2, so do not push L5 beyond its winning value of 2.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-2.__PARA__L5-4.__PARA__L6-60.__PARA__L7-80.__PARA__L8-50.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-NA.__PIPE__L4-NA.__PIPE__L5-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1"
      ]
    },
    {
      "id": "demote_l1_ge2_with_l7_ge80",
      "kind": "demote",
      "kernel": "3mm",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L1",
            "value": 2
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L7",
            "value": 80
          }
        ]
      },
      "rationale": "L1=2 with full L7=80 regressed the full-inner family from 6705 to 21070 cycles, so demote that outer-loop stack on the second nest.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-2.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-60.__PARA__L7-80.__PARA__L8-50.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-NA.__PIPE__L4-NA.__PIPE__L5-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1.__TILE__L5-1"
      ]
    }
  ]
}