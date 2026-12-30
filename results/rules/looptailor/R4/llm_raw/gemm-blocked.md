{
  "diagnosis": "valley — every L2-flatten/PARA2-8 design sits on the same 102415-cycle plateau (<1% util, II*trip constant), while the strongest no-flatten family is unpipelined at 124161-125441, so the current best is a carried-dependence wall rather than the final structure.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L2": 4,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "flatten",
        "__PIPE__L3": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 8,
        "__TILE__L3": 1
      },
      "strategy": "S1",
      "rationale": "R1 proved TILE_L2 is synthesizable under the L2-flatten family, and max TILE_L2=8 with PARA=4 stays at the safe product/copy level while adding an untouched tiling axis to the 102415 plateau."
    },
    {
      "point": {
        "__PARA__L2": 32,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "",
        "__PIPE__L3": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1
      },
      "strategy": "S2",
      "rationale": "The all-off/PARA32 family is usable but unpipelined at 124161, and the legal empty-string PIPE_L2 mode has never been sampled, so this probes the missing middle pipeline mode without forcing flatten's saturated dependence wall."
    },
    {
      "point": {
        "__PARA__L2": 32,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 2
      },
      "strategy": "S4",
      "rationale": "The best unpipelined no-flatten family (PARA32/all-off, 124161) has never been combined with the legal innermost L3 tile axis, which could shorten the non-pipelined bottleneck trip without adding flatten."
    },
    {
      "point": {
        "__PARA__L2": 8,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 4
      },
      "strategy": "S4",
      "rationale": "No design has tiled L3 at all; this moderate-PARA/L3-tile split sweeps the deepest inner trip axis more safely than the PARA32 version, testing whether L3/_U5 controls the barrier."
    }
  ],
  "rules": [
    {
      "id": "promote_l2flat_para2to8",
      "kind": "promote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 2
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L2",
            "value": 8
          }
        ]
      },
      "rationale": "Every useful 102415-cycle design combines PIPE_L2=flatten with PARA_L2 in [2,8]; PARA=1 is 131080 and flatten-PARA16 is worse or timeout, so this is the proven low-latency envelope.",
      "evidence_keys": ["R0_102415", "R1_102415", "R2_102415", "R3_102415"]
    },
    {
      "id": "demote_l3_flatten",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L3",
        "values": ["flatten"]
      },
      "rationale": "The only tested PIPE_L3=flatten design reached 1053057 cycles, the worst usable outcome, so demote L3 flatten as a stand-alone axis.",
      "evidence_keys": ["R2_1053057_PARA32_L3flatten"]
    },
    {
      "id": "demote_flat_l2_para16_tile0ge8",
      "kind": "demote",
      "kernel": "gemm-blocked",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 16
          },
          {
            "type": "slot_value_ge",
            "slot": "__TILE__L0",
            "value": 8
          }
        ]
      },
      "rationale": "PARA16/TILE_L0=8 with L2 flatten degraded to 164609 cycles and PARA64 with the same flat family timed out, so stacking large TILE_L0 onto high flat-PARA is counterproductive.",
      "evidence_keys": ["R1_164609", "R0_TIMEOUT_PARA64"]
    }
  ]
}