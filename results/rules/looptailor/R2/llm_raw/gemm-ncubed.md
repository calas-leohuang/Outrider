{
  "diagnosis": "near-optimal — 11 usable designs across three structural routes land at exactly 4295 cycles with the same pipelined-outer achieved-II=32/load bottleneck and 47% max util, so remaining effort should be local PIPE/TILE refinement around that plateau.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 32,
        "__PARA__L2": 64,
        "__PIPE__L0": "NA",
        "__PIPE__L1": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 2
      },
      "strategy": "S3",
      "rationale": "Keep the confirmed L0=1/L2=64 fast spine, tile L1 by 2, and cap L1 unroll at the legal maximum 32; this directly tests whether localizing L1 work changes the repeated achieved-II=32 load bottleneck."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 16,
        "__PARA__L2": 64,
        "__PIPE__L0": "NA",
        "__PIPE__L1": "NA",
        "__TILE__L0": 1,
        "__TILE__L1": 4
      },
      "strategy": "S3",
      "rationale": "Stronger L1 tiling with a legal L1 unroll of 16 probes the same memory-port/tiling hypothesis without changing the only configuration family that has produced 4295 cycles."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 64,
        "__PARA__L2": 1,
        "__PIPE__L0": "NA",
        "__PIPE__L1": "flatten",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "The flatten-L1 route gives 4295 at L1=2/4/8; raising L1 to 64 while forcing L2=1 tests whether maximal L1 unroll inside the fast flatten family sustains the plateau or exposes a different schedule."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 64,
        "__PARA__L2": 64,
        "__PIPE__L0": "NA",
        "__PIPE__L1": "",
        "__TILE__L0": 1,
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "PIPE_L1 has only been seen as NA/off/flatten in this kernel; the legal empty mode is untested on the best structure, so this is a direct one-coordinate sweep of PIPE_L1 mode at the 4295 anchor."
    }
  ],
  "rules": [
    {
      "id": "promote_l2_low_l0",
      "kind": "promote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L2", "value": 64},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 1}
        ]
      },
      "rationale": "Every non-flatten fast design keeps L0 at 1 and fully unrolls L2 to 64, yielding 4295 with L1 values 1,4,32,64.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-64.__PARA__L2-64.__PIPE__L0-NA.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_para_l0_high",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L0",
        "value": 32
      },
      "rationale": "High outer-loop parallelism never approaches 4295: L0=64 gives ~144k cycles and L0=32 with L2=64 still gives ~144k cycles.",
      "evidence_keys": [
        "__PARA__L0-64.__PARA__L1-1.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-off.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-1.__PARA__L2-64.__PIPE__L0-off.__PIPE__L1-NA.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_tile_l0_high",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "Every tested TILE_L0 > 1 variant lost fixed latency (OK_NO_FIXED_LATENCY), even when it was otherwise the fast 4295 structure.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-4.__PARA__L2-1.__PIPE__L0-NA.__PIPE__L1-flatten.__TILE__L0-8.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-64.__PARA__L2-64.__PIPE__L0-NA.__PIPE__L1-NA.__TILE__L0-2.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_off_flatten_l1",
      "kind": "demote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["off"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]}
        ]
      },
      "rationale": "Setting PIPE_L0 to off breaks the otherwise fast flatten-L1 route: identical L1=4 flatten designs go from 4295 (L0=NA) to 131209 cycles (L0=off).",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-4.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-64.__PARA__L1-2.__PARA__L2-1.__PIPE__L0-off.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1"
      ]
    },
    {
      "id": "promote_na_flatten_l1",
      "kind": "promote",
      "kernel": "gemm-ncubed",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["NA"]},
          {"type": "slot_value_in", "slot": "__PIPE__L1", "values": ["flatten"]}
        ]
      },
      "rationale": "Flattening L1 while leaving L0 unspecified is a reproducible fast route: flatten L1 with L1=2/4/8 all synthesise to 4295 cycles.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-4.__PARA__L2-1.__PIPE__L0-NA.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-8.__PARA__L2-1.__PIPE__L0-NA.__PIPE__L1-flatten.__TILE__L0-1.__TILE__L1-1"
      ]
    }
  ]
}