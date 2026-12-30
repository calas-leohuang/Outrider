{
  "diagnosis": "Valley: no-flatten TILE=1 designs with L0=1-8 and inner unrolls 32/124/124 form a 863-866 plateau, while the next outer/effective-parallel steps time out, so remaining search is within/beside this valley rather than further stacking.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "family": "F1",
      "strategy": "S2",
      "rationale": "F1 is the low-risk structural-family entry that deep-parallelises both inner loops at 32 without raising L0; it tests whether the 863 no-flatten valley needs 124 inner unrolls or whether the joint 32/32 family preserves it."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PARA__L0_0": 32,
        "__PARA__L0_1": 32,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "Mirroring the 863 (8/32/124) and 866 (8/124/32) points at equal 32/32 keeps L0 high and TILE=1; it is the nearest untested no-flatten plateau point and will show whether one 124 inner is still required."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PARA__L0_0": 124,
        "__PARA__L0_1": 32,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "The 866 8/124/32 point used the absent-pipeline NA mode, while the 863 8/124/124 point used explicit off; run this exact asymmetry with off to see if the PIPE mode choice closes the 3-cycle gap."
    },
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L0_0": 32,
        "__PARA__L0_1": 124,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "Since 4/124/124 is 865 and 8/32/124 is 863, lower the outer factor with one half inner and one full inner to map the flattened lower edge of the plateau before the first timeout fence."
    },
    {
      "point": {
        "__PARA__L0": 16,
        "__PARA__L0_0": 32,
        "__PARA__L0_1": 32,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S4",
      "rationale": "R2 bottleneck at L0=8 has trip14/II24; raising L0 to16 while cutting inner unrolls to32 attacks that outer trip without entering the 1984-copy full-unroll timeout region."
    }
  ],
  "rules": [
    {
      "id": "promote_noflat_tile1_lowL0_midInner",
      "kind": "promote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["off", "NA", ""]
          },
          {
            "type": "slot_value_in",
            "slot": "__PARA__L0",
            "values": [1, 2, 4, 8]
          },
          {
            "type": "slot_value_in",
            "slot": "__PARA__L0_0",
            "values": [32, 124]
          },
          {
            "type": "slot_value_in",
            "slot": "__PARA__L0_1",
            "values": [32, 124]
          },
          {
            "type": "slot_value_le",
            "slot": "__TILE__L0",
            "value": 1
          }
        ]
      },
      "rationale": "All USABLE designs with 863-866 cycles have TILE=1, no flatten, L0 in 1-8 and inner unroll factors 32/124; promote this exact valley.",
      "evidence_keys": [
        "__PARA__L0-8.__PARA__L0_0-32.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-8.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_tile_gt1",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "No USABLE fast design uses TILE>1; TILE=2/4/8 variants are OK-no-fixed-latency or timeout, so deprioritise tiled variants.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-2"
      ]
    },
    {
      "id": "demote_eff_parallel_gt_992",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 992
      },
      "rationale": "The usable wall is at effective parallel copies=992 and failures start around 1984-3596; demote above the observed soft cliff.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-NA.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_high_outer_plus_inner0",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 29
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0_0",
            "value": 31
          }
        ]
      },
      "rationale": "29/31 and 32/32 outer-L0_0 combinations timed out even below the nominal eff fence, so demote that high-outer-with-inner-0 stack.",
      "evidence_keys": [
        "__PARA__L0-29.__PARA__L0_0-31.__PARA__L0_1-1.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-32.__PARA__L0_0-32.__PARA__L0_1-1.__PIPE__L0-NA.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_flatten_outer_ge29",
      "kind": "demote",
      "kernel": "atax",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 29
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L0",
            "values": ["flatten"]
          }
        ]
      },
      "rationale": "Flattened designs blow up at L0=29/32 while L0=16 flatten is only 962; demote flatten with very high outer factors.",
      "evidence_keys": [
        "__PARA__L0-29.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-flatten.__TILE__L0-1",
        "__PARA__L0-32.__PARA__L0_0-1.__PARA__L0_1-1.__PIPE__L0-flatten.__TILE__L0-1"
      ]
    }
  ]
}