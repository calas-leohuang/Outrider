{
  "diagnosis": "Valley: the map is dominated by a narrow usable island — __PIPE__L0_3=flatten plus a moderate __PARA__L0_1_0 (8/10) gives 313041/308681 cycles, while every other tested flatten/leaf/outer combination is 1.3M+, times out, or loses fixed latency; therefore refine that island and probe only one low-copy structural-family boundary.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "The best's only parallel slot is 10; the adjacent measured point at 8 is only slightly slower (313041 vs 308681), so moving to the next legal step 16 tests whether the winning PIPE_L0_3+PARA_L0_1_0 island improves monotonically."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Best diag spends 100% latency in a 40-trip not-pipelined loop; doubling L0 is cheap (the prior double without the winning flatten was 570261 vs 570281) and is the least-resource way to attack that bottleneck while keeping PIPE_L0_3=flatten."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "Doubling the immediate ancestor L0_1 of the best's successful inner parallel slot keeps effective parallelism at only 20, well below every observed timeout, and tests whether the same winning nest is improved by also opening the parent."
    },
    {
      "family": "F6",
      "strategy": "S2",
      "rationale": "Untested family with only the L0_1 outer factor high: it is the low-copy version of the L0_1=59/L0_1_0=80 attempt that timed out, so it probes the exact non-additive boundary on the same branch as the best."
    }
  ],
  "rules": [
    {
      "id": "promote_pipeL03flat_paraL010mod",
      "kind": "promote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L0_1", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L0_2", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L0_3", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PARA__L0_1_0", "values": [8, 10, 16]}
        ]
      },
      "rationale": "The two fastest usable designs are exactly PIPE_L0_3=flatten with PARA_L0_1_0=10 (308681) and PARA_L0_1_0=8 (313041); allowing the next moderate factor keeps this confirmed island ranked above the many 1.3M+ plateau designs.",
      "evidence_keys": []
    },
    {
      "id": "demote_pipe_l0_active",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten", "NA"]
      },
      "rationale": "Activating the top-level L0 PIPE slot never produced a usable fixed-latency design: flatten L0 gave NO_REPORT and L0=NA timed out.",
      "evidence_keys": []
    },
    {
      "id": "demote_tile_l0_gte2",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "TILE_L0=2 was the only tiling attempt and lost fixed latency with an II=80 memory-port violation on hz, so any larger L0 tiling is expected to be worse.",
      "evidence_keys": []
    },
    {
      "id": "demote_eff_parallel_gt80",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 80
      },
      "rationale": "Combo-cliff evidence places every USABLE fast design at or below effective parallelism 80, while timeouts/nolat occur at 320+; demote beyond 80 as a soft fence.",
      "evidence_keys": []
    },
    {
      "id": "demote_pipeL02_flat_without_pipeL03",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0_2", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L0_3", "values": ["off"]}
        ]
      },
      "rationale": "Every completed PIPE_L0_2=flatten design that did not also flatten L0_3 ran at 1.33-1.56M cycles or timed out, so that exact combination should be ranked below the confirmed island.",
      "evidence_keys": []
    }
  ]
}