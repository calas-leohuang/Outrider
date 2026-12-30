{
  "diagnosis": "valley — the full-L2+flatten point at 219677 cycles is a narrow island above L2-only 296010 and L2=32 305448, but R3's attempts to push that family via L1>1/tile>0 collapsed into timeouts/no-fixed-latency while roofline headroom is still ~79x, so low-risk neighbour sweeps plus one untested pipe-mode counter-check are the right scope.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Current best with one legal outer-para step has never been synthesized, and L0=2 was usable near L2=32, so it directly tests whether the flatten/full-L2 combo can absorb outer parallelism."
    },
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "All TILE_L1=2/4 attempts near L2=118 were only OK/no-latency, but the exact flatten+full-L2+TILE_L1=2 variant is missing, so sweep it before declaring tile dead."
    },
    {
      "neighbour": "N8",
      "strategy": "S3",
      "rationale": "Lowering one alt-anchor's L2 from 118 to 32 probes the 305k L2=32 island with a different outer/L1 structure without going over the moderate copy-count fence."
    },
    {
      "neighbour": "N13",
      "strategy": "S3",
      "rationale": "The second alt-anchor L2 reduction gives a structurally distinct cross-check against N8 before treating 118 as the only useful L2 factor."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 118,
        "__PIPE__L0": "",
        "__PIPE__L1": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S4",
      "rationale": "Every successful L2=118 run has PIPE_L0=off; PIPE_L0=flatten timed out, so the never-tried empty PIPE_L0 value is the remaining legal outer-pipeline counter-check without flattening."
    }
  ],
  "rules": [
    {
      "id": "promote_full_l2_flatten",
      "kind": "promote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L2", "value": 118},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]}
        ]
      },
      "rationale": "This exact combination is the only point below 250k cycles and beats L2=118-off (296010) and L2=32 (305448), so promote it as one coupled structure rather than re-stacking L0/L1.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-118.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1"]
    },
    {
      "id": "demote_flatten_with_l1_gt1",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__PARA__L1", "value": 2}
        ]
      },
      "rationale": "R0 and R3 repeatedly timed out when L1 flatten was combined with L1 parallelism, while the only successful flatten point keeps L1=1.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L1-8.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-2.__TILE__L1-1",
        "__PARA__L0-4.__PARA__L1-8.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-16.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-2.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_pipe_l0_flatten",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0=flatten timed out even with only one copy, so promoting flatten on the outermost loop should be deprioritized.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-flatten.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"]
    },
    {
      "id": "demote_tile_l0_gt1",
      "kind": "demote",
      "kernel": "seidel-2d",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "All low-cycle usable diagnostics have TILE_L0=1; R3's TILE_L0=2 designs were either no-fixed-latency or timeout, so demote tile-L0 increases.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-2.__PARA__L2-8.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-2.__TILE__L1-1",
        "__PARA__L0-2.__PARA__L1-8.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-2.__TILE__L1-1"
      ]
    }
  ]
}