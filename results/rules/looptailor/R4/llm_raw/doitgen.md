{
  "diagnosis": "ladder — the measured L0-off/L1-flatten family is a strong 15557-cycle anchor at ~10% util, but nearby legal variants either tie at 15557/15565 or lose fixed latency/time out, so the remaining move is to sweep the untried full/mid tile neighbours in that family while demoting the measured L0-flatten and partial-tile cliffs.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "flatten",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 20,
        "__TILE__L2": 1
      },
      "strategy": "S1",
      "rationale": "The best L0-off/L1-flatten point has never been tried with the full legal __TILE__L1=20 trip; the measured TILE_L1=2 neighbour lost fixed latency, so this tests whether a full non-partial tile behaves differently in that family."
    },
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "",
        "__PIPE__L2": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 4
      },
      "strategy": "S4",
      "rationale": "The L1-empty/L2-flatten family also ties at 15557 cycles, but only T_L2=1/8/30 have been synthesized; sample the legal mid-tile 4 to test whether tile granularity can attack the persistent II=30 bottleneck without adding copies."
    }
  ],
  "rules": [
    {
      "id": "promote_l1flatten_l0off_fulltile",
      "kind": "promote",
      "kernel": "doitgen",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["off"]
          },
          {
            "type": "slot_value_in",
            "slot": "__TILE__L0",
            "values": [1, 25]
          },
          {
            "type": "slot_value_in",
            "slot": "__TILE__L1",
            "values": [1]
          },
          {
            "type": "slot_value_in",
            "slot": "__TILE__L2",
            "values": [1]
          }
        ]
      },
      "rationale": "Every measured usable low-cycle design has L0=off with L1=flatten and no partial L0/L1 tiling, so promote that exact structural core.",
      "evidence_keys": [
        "__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1",
        "__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-25.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l0_nonoff",
      "kind": "demote",
      "kernel": "doitgen",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten", ""]
      },
      "rationale": "Attempts that move L0 away from off are consistently TIMEOUT or unusable, including L0=flatten and L0=NA/empty variants in the recorded runs.",
      "evidence_keys": [
        "__PIPE__L0-NA.__PIPE__L1-off.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-8",
        "__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_tile0_partial",
      "kind": "demote",
      "kernel": "doitgen",
      "condition": {
        "type": "slot_value_in",
        "slot": "__TILE__L0",
        "values": [2, 4, 8]
      },
      "rationale": "Partial tiling of the 25-trip outer loop loses fixed latency in the fast family, whereas the full T_L0=25 tile is usable at 15565 cycles.",
      "evidence_keys": [
        "__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-2.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_tile1_measured_failure",
      "kind": "demote",
      "kernel": "doitgen",
      "condition": {
        "type": "slot_value_in",
        "slot": "__TILE__L1",
        "values": [2]
      },
      "rationale": "The measured T_L1=2 neighbour of the best family synthesized without fixed latency; no usable T_L1>1 point has been observed yet.",
      "evidence_keys": [
        "__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-2.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_eff_parallel_gt_900",
      "kind": "demote",
      "kernel": "doitgen",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 900
      },
      "rationale": "The combo cliff shows USABLE effective parallelism topping out at 900 while the timeout designs sit at 18000, so demote joint parallelism above 900.",
      "evidence_keys": [
        "__PIPE__L0-flatten.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    }
  ]
}