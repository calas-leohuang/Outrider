{
  "diagnosis": "ladder - the L0×L3 stack is confirmed best (19269 -> 17431 -> 16366) but remains 13.3x above the compute floor at only 20% util, so keep climbing that stack and sweep its nearest one-coordinate variants.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Best bottleneck is the L0 residual trip=3 and cycles improved monotonically for L0=8/10/20 at fixed L3=70; N1 tests the next legal L0 step (30) on that same confirmed stack."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "L1 is still 1 while pragma_signal says L1 parallelism is USABLE; a minimal sibling L1=2 may cut serial cost without entering the high-L1 failure region."
    },
    {
      "neighbour": "N4",
      "strategy": "S3",
      "rationale": "The best currently leaves L2=1, so the 80-trip L2 loop is serial; the minimum legal L2=2 is a low-risk one-coordinate test and is below the per-slot high-L2 FAIL range."
    },
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "L3=32 produced a near-best 20671 cycles at low L0 with the P2=NA form, so test whether full L3=70 at L0=20 is already past the memory/port sweet spot."
    },
    {
      "neighbour": "N6",
      "strategy": "S3",
      "rationale": "P2 off->NA changed the L0=4/L3=32 point from 112456 to 20671 cycles and is a cheap one-coordinate check on the exact best stack."
    }
  ],
  "rules": [
    {
      "id": "promote_l0_l3_low_siblings",
      "kind": "promote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L0", "value": 8},
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 70},
          {"type": "slot_value_le", "slot": "__PARA__L1", "value": 1},
          {"type": "slot_value_le", "slot": "__PARA__L2", "value": 1}
        ]
      },
      "rationale": "The three fastest usable cycles (19269/17431/16366) are all on this exact L0>=8 + full L3 stack with L1=L2=1.",
      "evidence_keys": ["__PARA__L0-20.__PARA__L1-1.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"]
    },
    {
      "id": "demote_ancestor_flatten_off",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "ancestor_flatten_descendant_off"
      },
      "rationale": "P0=flatten with P2=off timed out even at copies=1, and no useful design uses P0 flatten.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"]
    },
    {
      "id": "demote_L2_ge8",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 8
      },
      "rationale": "All designs with L2>=8 are slow, no-fixed-latency, or timeout; the best family stays at L2=1 and per-slot signal marks high L2 as FAIL.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-16.__PARA__L2-8.__PARA__L3-1.__PIPE__L0-off.__PIPE__L2-flatten.__TILE__L0-8.__TILE__L2-1",
        "__PARA__L0-15.__PARA__L1-16.__PARA__L2-10.__PARA__L3-7.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_p2flatten_tileL0",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L2", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__TILE__L0", "value": 2}
        ]
      },
      "rationale": "P2=flatten with TILE_L0=8 produced OK_NO_FIXED_LATENCY due to B_0 memory-port II=35; no usable fast design uses this flattened/tiled combination.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-16.__PARA__L2-8.__PARA__L3-1.__PIPE__L0-off.__PIPE__L2-flatten.__TILE__L0-8.__TILE__L2-1"]
    }
  ]
}