{
  "diagnosis": "valley — full-L2/PIPE-off/TILE1 with low L0/L1 forms the dominant fast basin (848→790→761, then L0=8 regresses to 840), while one partial-L2/L1=16 alt sits at 818, so refine and sweep around that basin rather than stack larger factors.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Best is 761 at L0=4/L1=1; the L1 1→2 step improved every other full-L2 rung (848→844, 790→786), so it is the smallest safe push of the current best."
    },
    {
      "point": {
        "__PARA__L0": 16,
        "__PARA__L1": 16,
        "__PARA__L2": 1,
        "__PIPE__L1": "flatten",
        "__TILE__L1": 1
      },
      "strategy": "S2",
      "rationale": "Flatten with L0=16 improved from 2167 at L1=4 to 1297 at L1=8, while L1=32 timed out, so L1=16 is the untested flatten rung just below that scheduling wall."
    },
    {
      "neighbour": "N16",
      "strategy": "S3",
      "rationale": "The 818-cycle alternative uses L1=16/L2=32 at only 22% max util; raising L1 to 31 is the legal highest step in that same partial-L2 coupling and may cut the II-limited trip count."
    },
    {
      "neighbour": "N18",
      "strategy": "S3",
      "rationale": "Extending the 818-cycle alternative to full L2=116 while keeping L1=16 probes whether full L2 is the decisive axis at moderate L1, staying below the repeated L1=32 timeout."
    }
  ],
  "rules": [
    {
      "id": "bicg_demote_tile_gt1",
      "kind": "demote",
      "kernel": "bicg",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L1",
        "value": 2
      },
      "rationale": "TILE=2/4 produced OK_NO_FIXED_LATENCY even with full L2, while every fast usable design uses TILE=1.",
      "evidence_keys": [
        "__PARA__L0-8.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-4",
        "__PARA__L0-8.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-NA.__TILE__L1-2"
      ]
    },
    {
      "id": "bicg_promote_fullL2_lowL1_off_tile1",
      "kind": "promote",
      "kernel": "bicg",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 8
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L1",
            "value": 2
          },
          {
            "type": "slot_value_in",
            "slot": "__PARA__L2",
            "values": [116]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["off"]
          },
          {
            "type": "slot_value_in",
            "slot": "__TILE__L1",
            "values": [1]
          }
        ]
      },
      "rationale": "The full-L2/PIPE-off/TILE1/low-L1 basin contains the 761 best and its nearest rungs 786/790/840/844/848, so rank remaining variants in that confirmed region high.",
      "evidence_keys": [
        "__PARA__L0-4.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-1",
        "__PARA__L0-2.__PARA__L1-2.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-1",
        "__PARA__L0-2.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-1"
      ]
    },
    {
      "id": "bicg_demote_l1_32",
      "kind": "demote",
      "kernel": "bicg",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L1",
        "value": 32
      },
      "rationale": "Every L1=32 design in the log is slow or timed out, so demote the saturated high-L1 edge while keeping lower untested L1 refinements legal.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-116.__PIPE__L1-NA.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-1.__PIPE__L1-flatten.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-1.__PIPE__L1-off.__TILE__L1-1"
      ]
    }
  ]
}