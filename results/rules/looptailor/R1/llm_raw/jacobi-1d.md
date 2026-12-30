{
  "diagnosis": "valley — PIPE=flatten gives a robust 603-cycle plateau for L0=1/5/8, but flatten at L0=20 times out and the best no-flatten sibling-para point is only 803, so 25x headroom remains around a narrow flatten-dependent local peak.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 5,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 2
      },
      "strategy": "S3",
      "rationale": "N4 is the unsynthesized tile neighbour of the 603-cycle design and is the cheapest way to test whether TILE can change the achieved_II=60 flatten bottleneck."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 118,
        "__PARA__L2": 118,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S2",
      "rationale": "F1 is the untested dual-sibling deep-para family; the no-flatten points that parallelise both L1 and L2 reach 803/806 cycles, while single siblings stall near 5.8k."
    },
    {
      "point": {
        "__PARA__L0": 40,
        "__PARA__L1": 118,
        "__PARA__L2": 118,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "The 803-cycle 40/118/118 point used PIPE=NA; the untested legal PIPE='' state is the remaining one-pragma toggle that could make the strongest no-flatten family pipeline below the flatten plateau."
    },
    {
      "point": {
        "__PARA__L0": 40,
        "__PARA__L1": 118,
        "__PARA__L2": 1,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S2",
      "rationale": "F4 isolates whether full L0 unroll plus only the L1 deep-para branch reproduces the 803-cycle result or makes the remaining L2 loop the sole bottleneck."
    }
  ],
  "rules": [
    {
      "id": "promote_flatten_low_l0",
      "kind": "promote",
      "kernel": "jacobi-1d",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 8
          }
        ]
      },
      "rationale": "All PIPE=flatten designs with L0<=8 are USABLE at 603 cycles with 18-22% util, so flatten combined with small L0 is the known fast region.",
      "evidence_keys": [
        "__PARA__L0-5.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-8.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_flatten_high_l0",
      "kind": "demote",
      "kernel": "jacobi-1d",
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
            "slot": "__PARA__L0",
            "value": 20
          }
        ]
      },
      "rationale": "The flatten+L0=20 exact point timed out while the same flatten structure at L0<=8 is usable, so demote this high-L0 flatten combination.",
      "evidence_keys": [
        "__PARA__L0-20.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    },
    {
      "id": "promote_both_inner_para",
      "kind": "promote",
      "kernel": "jacobi-1d",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L1",
            "value": 118
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 32
          }
        ]
      },
      "rationale": "The two no-flatten designs that jointly parallelise L1 and L2 reach 803/806 cycles, whereas either sibling alone stays near 5.8k, so promote the sibling-coupling condition.",
      "evidence_keys": [
        "__PARA__L0-40.__PARA__L1-118.__PARA__L2-118.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-8.__PARA__L1-118.__PARA__L2-32.__PIPE__L0-NA.__TILE__L0-1"
      ]
    }
  ]
}