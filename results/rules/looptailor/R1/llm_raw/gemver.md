{
  "diagnosis": "valley — a 35.8x cycle improvement over baseline comes only from the all-flatten plus PARA_L1=20 combination, single-lever probes are flat/worse, and the lone timeout sits adjacent at PARA_L1=30 with PARA_L5=30, so refine the narrow flatten/L1 valley while letting structural-far candidates be covered.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 24,
        "__PARA__L2": 1,
        "__PARA__L3": 1,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "flatten",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "One legal step up from the winning PARA_L1=20 in the same all-flatten, L5=1 shape; checks whether the observed 6->20 improvement continues."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 30,
        "__PARA__L2": 1,
        "__PARA__L3": 1,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "flatten",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "Tests the safe half of the timeout point: keep PARA_L1=30 but keep PARA_L5=1 under PIPE_L1=flatten, avoiding the L1=30/L5=30 stack that failed."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 20,
        "__PARA__L2": 1,
        "__PARA__L3": 1,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "flatten",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 2,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "The best report's bottleneck is an 'Unable to schedule load' II violation; __TILE__L1 is the untested local knob on that same loop and may widen the memory/load path."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 20,
        "__PARA__L2": 1,
        "__PARA__L3": 2,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "flatten",
        "__PIPE__L1": "flatten",
        "__PIPE__L3": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L3": 1
      },
      "strategy": "S3",
      "rationale": "Best's named bottleneck is only 25% of cycles while __PIPE__L3 is already flattened and __PARA__L3 is still 1, so a small unroll on another active flattened path may cut the remaining latency."
    },
    {
      "family": "F9",
      "strategy": "S2",
      "rationale": "Untested flatten-family probe at default L1 separates the all-PIPE-flatten plumbing from the PARA_L1=20 multiplier that produced the best."
    }
  ],
  "rules": [
    {
      "id": "promote_gemver_allflat_l1_ge20",
      "kind": "promote",
      "kernel": "gemver",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"] },
          { "type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"] },
          { "type": "slot_value_in", "slot": "__PIPE__L3", "values": ["flatten"] },
          { "type": "slot_value_ge", "slot": "__PARA__L1", "value": 20 }
        ]
      },
      "rationale": "The 2928-cycle best uses all three flatten pipes plus PARA_L1=20, and within that all-flatten structure L1=6->20 cut cycles from 6294 to 2928; promote that combined ridge.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-20.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1",
        "__PARA__L0-1.__PARA__L1-6.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    },
    {
      "id": "demote_gemver_l5_high",
      "kind": "demote",
      "kernel": "gemver",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L5",
        "value": 30
      },
      "rationale": "The only timeout stacks PARA_L5=30 with PARA_L1=30, and pragma_signal labels __PARA__L5 high as FAIL; demote high L5 so the fast all-flatten L1 ridge is not combined with that scheduling-explosion axis.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-30.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-30.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L3-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L3-1"
      ]
    }
  ]
}