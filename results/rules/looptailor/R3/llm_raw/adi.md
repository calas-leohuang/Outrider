{
  "diagnosis": "valley — the fastest point is a symmetric all-inner-29 structure, while all-58 joint attempts time out or plateau and the low all-16 side is untested, so the remaining evidence points to refining the 29/32 inner sweet spot.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 32,
        "__PARA__L4": 32,
        "__PARA__L5": 32,
        "__PARA__L6": 32,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "Take the proven all-29 inner combo one legal step to 32 on all four inner loops, avoiding the all-58 stage-explosion cliff while testing whether the interior optimum shifts upward."
    },
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "All-16 is the untested lower side of the 16/29/58 valley, so synthesize the symmetric lower-stress variant to see whether scheduling headroom rather than higher unroll drives the factor-29 win."
    },
    {
      "neighbour": "N8",
      "strategy": "S3",
      "rationale": "Step only L5 from 29 to 32 because L5 is the slot whose 58-only probe synthesized but whose all-58 joint runs timed out, isolating whether L5 is the cliff slot around the current best."
    }
  ],
  "rules": [
    {
      "id": "promote_inner_16_32",
      "kind": "promote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PARA__L3",
            "values": [16, 29, 32]
          },
          {
            "type": "slot_value_in",
            "slot": "__PARA__L4",
            "values": [16, 29, 32]
          },
          {
            "type": "slot_value_in",
            "slot": "__PARA__L5",
            "values": [16, 29, 32]
          },
          {
            "type": "slot_value_in",
            "slot": "__PARA__L6",
            "values": [16, 29, 32]
          }
        ]
      },
      "rationale": "The fastest usable design has all four inner paths unrolled by 29 and all-58 joint designs time out, so the promising search band is the inner 16-32 valley.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-29.__PARA__L4-29.__PARA__L5-29.__PARA__L6-29.__PIPE__L0-off.__PIPE__L1-NA.__PIPE__L2-NA.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_all_inner_58",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L3",
            "value": 58
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L4",
            "value": 58
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L5",
            "value": 58
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L6",
            "value": 58
          }
        ]
      },
      "rationale": "The all-58 four-inner design timed out while the all-29 version is fastest, so demote the full-inner over-unroll family.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-58.__PARA__L4-58.__PARA__L5-58.__PARA__L6-58.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l1_high_on_inner_high",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L1",
            "value": 2
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L3",
            "value": 29
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L6",
            "value": 29
          }
        ]
      },
      "rationale": "Unrolling middle loop L1 while inner loops are already deeply unrolled produced a stage-explosion timeout in R2.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-2.__PARA__L2-1.__PARA__L3-58.__PARA__L4-1.__PARA__L5-1.__PARA__L6-58.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_l2_high_on_inner_high",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 2
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L3",
            "value": 29
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L6",
            "value": 29
          }
        ]
      },
      "rationale": "Unrolling middle loop L2 while inner loops are already deeply unrolled caused scheduling explosion in R2, so keep the winning structure's L2 at 1.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-2.__PARA__L3-58.__PARA__L4-1.__PARA__L5-1.__PARA__L6-58.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_double_flatten",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L2",
            "values": ["flatten"]
          }
        ]
      },
      "rationale": "Multiple L1+L2 flatten combinations timed out or lost fixed latency, so down-rank this flatten coupling family.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-4.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-4"
      ]
    }
  ]
}