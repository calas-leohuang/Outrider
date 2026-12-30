{
  "diagnosis": "valley — the current best (2478) is only 25 cycles below baseline in a fragile flatten+untiled pocket, every __TILE__L0=8 design loses fixed latency, and the memory-bound roofline still shows ~245x headroom, so this R0 best is not an established near-optimal structure.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "Deep-para without flatten is the only unmeasured structural family; it tests whether the 19761 full-para-off collapse is caused by full PARAL0=494 or by the absence of flatten."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "The best uses 494 copies with only 4% LUT utilization; lowering PARAL0 to 32 tests whether the full copy count is needed for 2478 cycles or merely over-parallelizes."
    },
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "Fills the small-parallel end of the flatten+untiled curve between the 2503-cycle PARA1 flatten probe and the 2478-cycle PARA494 flatten best."
    },
    {
      "point": {
        "__PARA__L0": 32,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 2
      },
      "strategy": "S4",
      "rationale": "All observed TILE=8 designs lose fixed latency, but TILE=2 is the first exact-divisor tile and is untested, so this establishes whether the tile cliff starts at 2 or only at 8."
    },
    {
      "point": {
        "__PARA__L0": 494,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "At full PARAL0, flatten gives the 2478 best while off gives 19761; the third legal PIPE value (empty) is the only uncharted full-count pipeline state."
    }
  ],
  "rules": [
    {
      "id": "flatten_untiled_lowlat",
      "kind": "promote",
      "kernel": "spmv-ellpack",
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
            "slot": "__TILE__L0",
            "value": 1
          }
        ]
      },
      "rationale": "The two best/equal usable low-latency designs are both flatten+untiled, and flatten is the difference between 2478 and the 19761 full-para-off design.",
      "evidence_keys": [
        "__PARA__L0-494.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    },
    {
      "id": "tile8_nolat",
      "kind": "demote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 8
      },
      "rationale": "All six synthesized TILE=8 designs are OK_NO_FIXED_LATENCY with variable-bound/no-flatten diagnostics, and the per-slot signal says TILE high -> FAIL.",
      "evidence_keys": [
        "__PARA__L0-16.__PIPE__L0-flatten.__TILE__L0-8",
        "__PARA__L0-1.__PIPE__L0-NA.__TILE__L0-8",
        "__PARA__L0-16.__PIPE__L0-off.__TILE__L0-8",
        "__PARA__L0-32.__PIPE__L0-flatten.__TILE__L0-8",
        "__PARA__L0-32.__PIPE__L0-NA.__TILE__L0-8",
        "__PARA__L0-13.__PIPE__L0-flatten.__TILE__L0-8"
      ]
    },
    {
      "id": "full_para_off_poor",
      "kind": "demote",
      "kernel": "spmv-ellpack",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 494
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off"]
          }
        ]
      },
      "rationale": "At PARAL0=494/TILE=1, disabling flatten gives 19761 cycles while flattening gives 2478, so full unroll should not be paired with PIPE off.",
      "evidence_keys": [
        "__PARA__L0-494.__PIPE__L0-off.__TILE__L0-1"
      ]
    }
  ]
}