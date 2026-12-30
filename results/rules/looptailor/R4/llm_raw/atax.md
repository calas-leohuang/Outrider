{
  "diagnosis": "valley: R3 confirmed the no-flatten TILE=1 family is flat at 863-866 while P>=16/flatten/TILE>1 escapes time out or lose fixed latency, so this round should refine inside that valley and probe only missing low-risk structural cells.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "F1 is the untested exact-divisor 31/31 inner coupling between the known 32/32 plateau points (866/867) and the 124/124 valley floor (864)."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PARA__L0_0": 31,
        "__PARA__L0_1": 124,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "R2 showed L0=8 with L0_1=124 and L0_0=32 ties the 863 best, so stepping L0_0 to the untested divisor 31 tests whether fewer L0_0 copies preserve the same memory-limited latency."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PARA__L0_0": 1,
        "__PARA__L0_1": 1,
        "__PIPE__L0": "flatten",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "Flatten P8 has only been tried with TILE>1 and produced no-fixed-latency, while flatten P16 with TILE=1 is usable at 962 cycles, so TILE=1 fills the missing flatten/P8 fixed-latency cell."
    },
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L0_0": 32,
        "__PARA__L0_1": 32,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "P4 is the safe outer level whose 124/124 no-flatten design is already 865, and the symmetric 32/32 inner coupling is untested at this outer level."
    }
  ],
  "rules": [
    {
      "id": "promote_winning_noflat_profile",
      "kind": "promote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 8
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0_0",
            "value": 31
          },
          {
            "type": "slot_value_in",
            "slot": "__PARA__L0_1",
            "values": [124]
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L0",
            "value": 1
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off", "", "NA"]
          }
        ]
      },
      "rationale": "Every usable sub-870 design is the no-flatten TILE=1 family with L0<=8, L0_0>=31 and L0_1=124; prefer that exact coupling instead of stacking further outer parallelism.",
      "evidence_keys": [
        "__PARA__L0-8.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-8.__PARA__L0_0-32.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_L0_high_with_L00_high",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 16
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0_0",
            "value": 31
          }
        ]
      },
      "rationale": "All R1-R3 attempts with L0>=16 and L0_0>=31 timed out, while L0<=8 no-flatten designs are the only ones reaching the 863 plateau.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L0_0-32.__PARA__L0_1-32.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-16.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-32.__PARA__L0_0-32.__PARA__L0_1-1.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-29.__PARA__L0_0-31.__PARA__L0_1-1.__PIPE__L0-NA.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_TILE_ge2",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "TILE>1 versions of otherwise fast designs repeatedly produced OK_NO_FIXED_LATENCY, so TILE=1 is the only usable tile value in the fast valley.",
      "evidence_keys": [
        "__PARA__L0-8.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-2",
        "__PARA__L0-1.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-flatten.__TILE__L0-2"
      ]
    },
    {
      "id": "demote_flatten_L0_ge29",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 29
          }
        ]
      },
      "rationale": "Flatten at L0=29 and L0=32 timed out despite flatten at L0=16 being usable at 962 cycles, so the flatten family should not be extrapolated to L0>=29.",
      "evidence_keys": [
        "__PARA__L0-29.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-32.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    }
  ]
}