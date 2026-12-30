{
  "diagnosis": "ladder — full inner L2 and full inner L3 each independently reproduce the 45008-cycle best at 19% DSP, so with 763x roofline headroom the next rung is opening untested structural families rather than refining the single best locally.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "F1 couples the two full inner loops that each independently reached the current best; it is the unsynthesized structural family with the same per-path copy count as the best, so it should at least replicate the winning axis and can optimize both passes together."
    },
    {
      "family": "F4",
      "strategy": "S2",
      "rationale": "F4 adds the untested outer L0 factor to the proven L2=120 inner unroll; the best uses only 19% DSP and the separate L0=32 probe was usable, so this attacks the remaining serial outer trip count on the winning path."
    },
    {
      "family": "F9",
      "strategy": "S2",
      "rationale": "Flattening L0 alone gained 1.71x over baseline and remained usable; F9 is the untested both-paths flatten structure that may realize inner-loop parallelism without the resource cost of large PARA factors."
    },
    {
      "neighbour": "N8",
      "strategy": "S3",
      "rationale": "N8 adds PIPE_L1=flatten to the current best while preserving L2=120; the analogous R0 design with L0=8/L2=16/PIPE_L1=flatten reached 45571, so this cheap one-coordinate sweep may push below 45008."
    }
  ],
  "rules": [
    {
      "id": "promote_l2_120",
      "kind": "promote",
      "kernel": "mvt",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 120
      },
      "rationale": "L2=120 is the exact parallelization of the current best (45008, 19% DSP), so preserving it reranks candidates toward the known-usable winning axis.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-120.__PARA__L3-1.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "promote_l3_120",
      "kind": "promote",
      "kernel": "mvt",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L3",
        "value": 120
      },
      "rationale": "L3=120 alone is the symmetric twin of the best (45008), so full L3 is also a usable high-value axis.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-120.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_para_l1_high",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L1",
        "value": 8
      },
      "rationale": "All usable designs keep __PARA__L1 at 1, and every synthesized design with L1=8/10 is NOLAT or OVER_RESOURCE.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-10.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-8.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-10.__PARA__L2-1.__PARA__L3-20.__PIPE__L0-flatten.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-8.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-8.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_flatl0_tile8",
      "kind": "demote",
      "kernel": "mvt",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_ge",
            "slot": "__TILE__L0",
            "value": 8
          }
        ]
      },
      "rationale": "The two NOLAT failures share PIPE_L0=flatten with TILE_L0=8 and lose fixed latency with II=3, while PIPE_L0=flatten alone is usable.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-10.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-8.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-8.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-8.__TILE__L1-1"
      ]
    }
  ]
}