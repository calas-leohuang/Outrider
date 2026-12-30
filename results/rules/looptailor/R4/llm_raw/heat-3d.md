{
  "diagnosis": "valley — the L1+L2 double-flatten design is an isolated reproducible low at 777841; R2/R3 showed PARA_L0=2 duplicates it but every tile/flatten neighbour either regressed to 1.19M+/1.53M+ or lost fixed latency, while diag still shows the unpipelined 40-trip L0 carrying 100% of latency, so the remaining path is to probe outer-L0 pipelining / structural variants rather than refine the same point.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 4,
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
      "strategy": "S1",
      "rationale": "The 777841 winner's diag attributes 100% latency to the unpipelined L0 trip40, and R2 showed PARA_L0=2 is USABLE on this combo, so stack the next L0 unroll step with the never-tried L0 pipeline option to attack exactly that bottleneck."
    },
    {
      "point": {
        "__PARA__L0": 2,
        "__PIPE__L0": "",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__PIPE__L3": "flatten",
        "__PIPE__L4": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1,
        "__TILE__L3": 1,
        "__TILE__L4": 1
      },
      "strategy": "S2",
      "rationale": "R1's L3+L4 flatten is the only other complete two-nest flatten family and gave 1195041; adding the L0 pipeline option with the R2-proven USABLE PARA_L0=2 explores a structurally different route out of the exhausted double-flatten valley."
    }
  ],
  "rules": [
    {
      "id": "promote_doubleflatten_default_tiles",
      "kind": "promote",
      "kernel": "heat-3d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L2", "values": ["flatten"]},
          {"type": "slot_value_le", "slot": "__TILE__L0", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L1", "value": 1},
          {"type": "slot_value_le", "slot": "__TILE__L2", "value": 1}
        ]
      },
      "rationale": "The only repeatable low-latency structure is L1+L2 flatten at default tiles (777841 cycles), and its PARA_L0=2 copy also synthesizes USABLE at the same cycles.",
      "evidence_keys": [
        "__PARA__L0-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"
      ]
    },
    {
      "id": "demote_l0_flatten_family",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "R0's single L0-flatten probe timed out, and the winning L1/L2 flatten structure cannot legally coexist with outer L0 flatten, so do not steer the search there.",
      "evidence_keys": [
        "__PARA__L0-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"
      ]
    },
    {
      "id": "demote_doubleflatten_tileL0_ge2",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L2", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__TILE__L0", "value": 2}
        ]
      },
      "rationale": "TILE_L0=2 on the exact winning flatten pair produced OK_NO_FIXED_LATENCY, so the tile variant of this combo is not a usable route.",
      "evidence_keys": [
        "__PARA__L0-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-2.__TILE__L1-1.__TILE__L2-1.__TILE__L3-1.__TILE__L4-1"
      ]
    },
    {
      "id": "demote_doubleflatten_tileL2_ge2",
      "kind": "demote",
      "kernel": "heat-3d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]},
          {"type": "slot_value_in", "slot": "__PIPE__L2", "values": ["flatten"]},
          {"type": "slot_value_ge", "slot": "__TILE__L2", "value": 2}
        ]
      },
      "rationale": "TILE_L2=2 on the exact winning flatten pair produced OK_NO_FIXED_LATENCY, so increasing the tile under the winning flatten pair is counterproductive.",
      "evidence_keys": [
        "__PARA__L0-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__PIPE__L3-off.__PIPE__L4-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-2.__TILE__L3-1.__TILE__L4-1"
      ]
    }
  ]
}