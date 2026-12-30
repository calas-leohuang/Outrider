{
  "diagnosis": "near-optimal but stalled: best stays 313 after R3, immediate best-neighbour moves fail (L0=4/L1=90 overflows, TILE_L0=2 loses fixed latency), so preserve the confirmed L1=90/L0=3/TILE=1 combo and spend seeds on one untested deep-partial structural probe and one neighbour sweep.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 18,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S2",
      "rationale": "Deep-partial L1=18 is a legal divisor of the 90-trip inner loop and lower-copy than the saturated L1=90 plateau; the related 466-cycle moderate-unroll probe shows this structural family is the main untested path to cut the 311-cycle bottleneck without hitting the L0=4 resource overflow."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "N1 removes PIPE flatten from the flat-family anchor, isolating whether flattening is essential for the 547-cycle L0=18 result or whether the same unroll with PIPE off avoids the stage-explosion seen when flatten is pushed to L0=30."
    }
  ],
  "rules": [
    {
      "id": "promote_best_combo_313",
      "kind": "promote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PARA__L0", "values": [3]},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [90]},
          {"type": "slot_value_in", "slot": "__TILE__L0", "values": [1]}
        ]
      },
      "rationale": "The 313-cycle best is exactly L0=3/L1=90/TILE=1, and all full-L1 variants with L0<=3 and TILE=1 are fast/usable, so keep this exact combo promoted.",
      "evidence_keys": [
        "__PARA__L0-3.__PARA__L1-90.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-3.__PARA__L1-90.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_tile_gt1",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "Every TILE_L0>1 trial in R1-R3 is no-fixed-latency or otherwise unusable while every usable design has TILE_L0=1, so demote tile expansion.",
      "evidence_keys": [
        "__PARA__L0-3.__PARA__L1-90.__PIPE__L0-off.__TILE__L0-2",
        "__PARA__L0-8.__PARA__L1-2.__PIPE__L0-off.__TILE__L0-8",
        "__PARA__L0-8.__PARA__L1-2.__PIPE__L0-NA.__TILE__L0-4"
      ]
    },
    {
      "id": "demote_l0_ge4_with_full_l1",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 4},
          {"type": "slot_value_in", "slot": "__PARA__L1", "values": [90]}
        ]
      },
      "rationale": "L0=4/L1=90 over-resourced at copies=360; stacking full inner unroll with more than three outer groups crosses the DSP cliff.",
      "evidence_keys": [
        "__PARA__L0-4.__PARA__L1-90.__PIPE__L0-off.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_eff_parallel_gt900",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 900
      },
      "rationale": "Combo cliff says usable designs stop around eff_parallel=900 while timeouts start beyond it, so soft-demote joint-parallelism monsters.",
      "evidence_keys": [
        "__PARA__L0-32.__PARA__L1-32.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-30.__PARA__L1-3.__PIPE__L0-NA.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_flatten_l0_ge30",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 30},
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]}
        ]
      },
      "rationale": "L0=30 with PIPE flatten timed out in stage explosion, while flatten only succeeds up to L0=18, so demote high-L0 flatten.",
      "evidence_keys": [
        "__PARA__L0-30.__PARA__L1-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    }
  ]
}