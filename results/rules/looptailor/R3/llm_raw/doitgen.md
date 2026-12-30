{
  "diagnosis": "ladder — the L0-off/L1-flatten-or-empty structure is a strong fixed point at ~15.6k cycles with 10% util and 17x roofline headroom, while the measured cliffs are L0 flatten, TILE_L0=2/partial tiling, and high-eff_parallel timeouts, so keep climbing legal pipeline/tile variants in that family.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "flatten",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 2,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "Current best has never been tested with TILE_L1=2 in the L1-flatten structure; previous TILE_L1=2 probes used non-flatten L1, so this exact combination decides whether tiling the already-flattened L1 can attack the II=30 bottleneck."
    },
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "",
        "__PIPE__L2": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 30
      },
      "strategy": "S2",
      "rationale": "R2 showed L1-empty + L2-flatten + TILE_L2=8 is a 15557-cycle usable design; pushing TILE_L2 to its full legal value 30 removes partial-tile overhead and is the untested max on that winning inner-path slot."
    },
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "",
        "__PIPE__L2": "",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S2",
      "rationale": "R2's L1-empty + L2-empty family was only tested with TILE_L2=8; tile-units=1 isolates the pipeline contribution from the tile-size effect in this otherwise-untested minimum-tile subfamily."
    },
    {
      "point": {
        "__PIPE__L0": "off",
        "__PIPE__L1": "",
        "__PIPE__L2": "flatten",
        "__TILE__L0": 25,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "TILE_L0=25 was only 8 cycles worse than best in the L1-flatten family, so test the same full-outer-tile legal point with L1-empty + L2-flatten to see whether collapsing L0 changes the 500-trip II=30 pipeline body."
    }
  ],
  "rules": [
    {
      "id": "promote_l1_ladder",
      "kind": "promote",
      "kernel": "doitgen",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten", ""]},
          {"type": "slot_value_in", "slot": "__TILE__L0", "values": [1, 25]}
        ]
      },
      "rationale": "Every usable fast design keeps L0 off and L1 flattened/empty, with L0 tile only 1 or the full 25; L0 tile 2 in this family lost fixed latency.",
      "evidence_keys": [
        "__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1",
        "__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l0_flatten",
      "kind": "demote",
      "kernel": "doitgen",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "L0 flatten timed out as a single lever and has never produced a usable design in this kernel's own synthesis runs.",
      "evidence_keys": [
        "__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_tile0_eq2",
      "kind": "demote",
      "kernel": "doitgen",
      "condition": {
        "type": "slot_value_in",
        "slot": "__TILE__L0",
        "values": [2]
      },
      "rationale": "TILE_L0=2 produced OK_NO_FIXED_LATENCY in both the L1-flatten and L1-empty fast families, whereas TILE_L0=25 stayed usable.",
      "evidence_keys": [
        "__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-2.__TILE__L1-1.__TILE__L2-1",
        "__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-flatten.__TILE__L0-2.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_eff_parallel_gt900",
      "kind": "demote",
      "kernel": "doitgen",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 900
      },
      "rationale": "Usable designs top out at effective parallelism 900 while the timeout in this kernel lies at 18000; demote beyond the fence as a soft timeout-complexity guard.",
      "evidence_keys": [
        "__PIPE__L0-NA.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    }
  ]
}