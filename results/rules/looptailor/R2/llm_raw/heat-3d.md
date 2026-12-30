{
  "diagnosis": "ladder — R1 flattening L1+L2 already cut baseline 2.4x, but the best point is still only ~10% utilised and its residual 100% bottleneck is the unpipelined 40-trip L0, so continue climbing from that proven flatten pair while probing neighboring pipeline/tile coordinates.",
  "pool_mode": "mixed",
  "seed_proposals": [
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
      "strategy": "S2",
      "rationale": "Flattening L1+L2 produced the best step, but the same two branch loops have never been tested with the pipeline option, which is the direct way to attack the unpipelined body while util is still only 10%."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PIPE__L0": "",
        "__PIPE__L1": "flatten",
        "__PIPE__L2": "flatten",
        "__PIPE__L3": "off",
        "__PIPE__L4": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1,
        "__TILE__L4": 1
      },
      "strategy": "S2",
      "rationale": "The best diag shows 100% latency in VITIS_LOOP_12_1 with trip=40 and pipelined=false, so give exactly that L0 bottleneck a pipeline directive without removing the proven L1/L2 flatten pair."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "The winning flatten structure still has only 10% max util, so a one-step L0 unroll from 1 to 2 tests whether the outer 40-trip bottleneck can be attacked under the proven pair at minimal risk."
    },
    {
      "neighbour": "N7",
      "strategy": "S3",
      "rationale": "TILE_L2 and TILE_L3 are already flagged high-fail, but TILE_L1 is not; a one-step TILE_L1=2 sweep on the current best probes a local body-reuse coordinate that is still untested."
    },
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "F1 is the sole untested structural-family item and is legal/feasible; with a compute-bound roofline and low best utilisation, one forced PARA-only coverage probe is warranted before discarding that family."
    }
  ],
  "rules": [
    {
      "id": "promote_l1_l2_flatten_pair",
      "kind": "promote",
      "kernel": "heat-3d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L2", "values": ["flatten"]},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L0", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L1", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L2", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L3", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L4", "value": 1}
        ]
      },
      "rationale": "Flattening both sibling branch loops L1 and L2 is the exact structure that produced 777841 cycles, so candidates preserving that pair should outrank unproven stacks.",
      "evidence_keys": ["__PARA__L0-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"]
    },
    {
      "id": "demote_l0_flatten",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "Direct L0 flatten was the single-lever design that timed out, and L0 contains two subloops, so flattening L0 should not be re-ranked high.",
      "evidence_keys": ["__PARA__L0-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"]
    },
    {
      "id": "demote_high_tile_l2",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L2",
        "value": 8
      },
      "rationale": "All successful usable designs use TILE_L2=1 while every tested TILE_L2>=8 point lost fixed latency or produced no report, so high TILE_L2 should be demoted.",
      "evidence_keys": ["__PARA__L0-20.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-8.__TILE__L3-18.__TILE__L4-1"]
    },
    {
      "id": "demote_inner_depth_flatten",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L3", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L4", "values": ["flatten"]}
        ]
      },
      "rationale": "Flattening the inner-depth pair L3+L4 measured 1195041 cycles, about 1.5x slower than flattening the outer sibling pair L1+L2, so the inner-depth family should not outrank the winning one.",
      "evidence_keys": ["__PARA__L0-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-flatten.__PIPE__L4-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"]
    }
  ]
}