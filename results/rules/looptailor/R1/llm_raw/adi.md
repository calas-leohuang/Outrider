{
  "diagnosis": "ladder — L3=58 is the only confirmed healthy parallel rung (515681->447881 cycles, max_util 8.6%), headroom vs the compute floor is still ~72x, and the analogous untouched inner loops L4/L5/L6 are the next place to stack, while L1/L2/outer/flatten cliffs are already evidenced by TIMEOUTs.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 58,
        "__PARA__L4": 1,
        "__PARA__L5": 58,
        "__PARA__L6": 1,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S1",
      "rationale": "The proven best rung is L3=58; L5 has the same 59-trip inner-loop shape in the other L2 child, so keep L3=58 and stack L5=58."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 58,
        "__PARA__L4": 1,
        "__PARA__L5": 1,
        "__PARA__L6": 58,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S1",
      "rationale": "With L3 already unrolled, L6 is the untouched second inner loop under L2 at trip 57, so test that same innermost-unroll lever in isolation while preserving the best."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 58,
        "__PARA__L4": 58,
        "__PARA__L5": 1,
        "__PARA__L6": 1,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S1",
      "rationale": "L4 is the remaining inner loop in the same L1 child as the successful L3, so unroll it next while keeping the best intact."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 58,
        "__PARA__L4": 1,
        "__PARA__L5": 58,
        "__PARA__L6": 58,
        "__PIPE__L0": "off",
        "__PIPE__L1": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L1": 1,
        "__TILE__L2": 1
      },
      "strategy": "S2",
      "rationale": "Combining the two second-nest innermost unrolls with the known L3 win is the next structural step before trying the full four-loop family."
    },
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "F2 opens all four untouched innermost loops together without raising L1/L2 or using the flatten/pipeline modes that already timed out, matching the low-utilization room shown by the best design."
    }
  ],
  "rules": [
    {
      "id": "promote_L3_58",
      "kind": "promote",
      "kernel": "adi",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L3",
        "value": 58
      },
      "rationale": "L3=58 is the only successfully parallelized slot in a usable design and is responsible for reducing cycles from 515681 to 447881 with only 8.6% max LUT utilization.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-58.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_L1_58",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L1",
        "value": 58
      },
      "rationale": "L1=58 alone timed out even with all PIPE/tile defaults, so unrolling the non-innermost parent of L3/L4 is a synthesis cliff.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-58.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_L2_58",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 58
      },
      "rationale": "L2=58 alone timed out just like L1=58, so unrolling the parent of L5/L6 should be demoted in favor of unrolling the innermost loops themselves.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-58.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_L0_flatten",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "Outer flatten with every other slot default timed out at copies=1, so this is a pure flatten cliff independent of parallel size.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-flatten.__PIPE__L1-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_high_L0",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L0",
        "value": 10
      },
      "rationale": "All tested designs that raised the outer time loop to 10 or 32 timed out, and no usable design has L0>1, so high outer unrolling is not a useful axis.",
      "evidence_keys": [
        "__PARA__L0-10.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PARA__L4-1.__PARA__L5-16.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-8",
        "__PARA__L0-32.__PARA__L1-1.__PARA__L2-2.__PARA__L3-1.__PARA__L4-1.__PARA__L5-32.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L1-1.__TILE__L2-8"
      ]
    },
    {
      "id": "demote_double_flatten_with_L2_high",
      "kind": "demote",
      "kernel": "adi",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L2",
            "value": 8
          },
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
      "rationale": "R0 repeatedly timed out when L2>=8 was combined with both L1 and L2 flatten despite low copy counts, so demote that exact stack rather than all flatten variants.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-8.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__TILE__L0-8.__TILE__L1-1.__TILE__L2-1",
        "__PARA__L0-1.__PARA__L1-29.__PARA__L2-8.__PARA__L3-1.__PARA__L4-1.__PARA__L5-1.__PARA__L6-1.__PIPE__L0-off.__PIPE__L1-flatten.__PIPE__L2-flatten.__TILE__L0-1.__TILE__L1-1.__TILE__L2-1"
      ]
    }
  ]
}