{
  "diagnosis": "valley — the L1+L2 double-flatten point is a strong isolated low at 777841, and every R2 refinement either reproduced it, regressed to 1.19M+/1.53M+, or lost fixed latency, yet 104x roofline headroom means the search should still reach for a structurally different winner.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Sweep one arm off the winning double flatten to isolate whether L1 flatten is the essential half or creates the load-scheduling conflict."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "Symmetric local probe: keep L1 flatten, turn off L2 flatten, testing whether one flattened subloop alone can beat the paired structure."
    },
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "Only untested scalar legal coordinate of the exact winner; tests whether outer L0 tiling changes the serial outer bottleneck while preserving the proven flatten pair."
    },
    {
      "neighbour": "N6",
      "strategy": "S3",
      "rationale": "Adjacent tile change on the winning double-flatten pair to check whether a non-unit TILE_L2 is viable or, like TILE_L1=2, destroys fixed latency."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PIPE__L0": "off",
        "__PIPE__L1": "",
        "__PIPE__L2": "",
        "__PIPE__L3": "off",
        "__PIPE__L4": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1,
        "__TILE__L4": 1
      },
      "strategy": "S4",
      "rationale": "No empty-pipeline mode has ever been synthesized; keeping the exact winning double-pipe slots but removing explicit flatten tests whether sibling flatten or mere pipelining is the actual mechanism."
    }
  ],
  "rules": [
    {
      "id": "heat3d_promote_double_flatten_tile1",
      "kind": "promote",
      "kernel": "heat-3d",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"] },
          { "type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"] },
          { "type": "slot_value_in", "slot": "__PIPE__L2", "values": ["flatten"] },
          { "type": "slot_value_in", "slot": "__PIPE__L3", "values": ["off"] },
          { "type": "slot_value_in", "slot": "__PIPE__L4", "values": ["off"] },
          { "type": "slot_value_in", "slot": "__TILE__L1", "values": [1] },
          { "type": "slot_value_in", "slot": "__TILE__L2", "values": [1] }
        ]
      },
      "rationale": "Only the L1+L2 double-flatten structure with unit tiles reached the 777841-cycle level; both PARA=1 and PARA=2 copies of it are the two best USABLE runs.",
      "evidence_keys": [
        "__PARA__L0-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1",
        "__PARA__L0-2.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"
      ]
    },
    {
      "id": "heat3d_demote_l0_para_ge8",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L0",
        "value": 8
      },
      "rationale": "High L0 PARA never improved cycles: PARA=10 alone stayed at baseline, PARA=40 flattened variants gave 1.53M, and every >20-PARA flatten/tile combo lost fixed latency or produced no report.",
      "evidence_keys": [
        "__PARA__L0-10.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1",
        "__PARA__L0-40.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"
      ]
    },
    {
      "id": "heat3d_demote_l4_flatten",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L4",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L4=flatten dominates the same-round NO_FIXED_LATENCY/NO_REPORT failures and even its usable survivors are 1.53M+, so down-rank it while keeping it reversible.",
      "evidence_keys": [
        "__PARA__L0-20.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-flatten.__TILE__L0-1.__TILE__L1-8.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1",
        "__PARA__L0-32.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-NA.__PIPE__L4-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-8.__TILE__L3-18.__TILE__L4-1"
      ]
    },
    {
      "id": "heat3d_demote_tile_on_flat_pair",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "and",
        "subs": [
          { "type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"] },
          { "type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"] },
          { "type": "slot_value_in", "slot": "__PIPE__L2", "values": ["flatten"] },
          { "type": "slot_value_in", "slot": "__TILE__L1", "values": [2, 4, 8, 18] }
        ]
      },
      "rationale": "The only attempt to tile the flattened L1 arm made the otherwise-identical winning structure lose fixed latency, so tile-on-flattened-pair variants should rank below the proven unit-tile pairing.",
      "evidence_keys": [
        "__PARA__L0-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-2.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"
      ]
    },
    {
      "id": "heat3d_demote_l0_flatten",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0=flatten timed out as the single-lever probe, and legal cross-constraints prevent it from combining with the proven L1/L2 flatten structure.",
      "evidence_keys": [
        "__PARA__L0-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"
      ]
    }
  ]
}