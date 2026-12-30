{
  "diagnosis": "near-optimal — the confirmed L1=90/L0=3 structure reaches 313 cycles with II=1 and 88% util, only ~9.4x above the loose memory floor, so refine 1-coordinate neighbours instead of opening a different structural family.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 4,
        "__PARA__L1": 90,
        "__PIPE__L0": "off",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "L0=1->2->3 on the full-L1 structure improved 373->328->313 cycles, so stepping L0 to its next legal neighbour tests whether the proven axis still has room before the util cliff."
    },
    {
      "point": {
        "__PARA__L0": 3,
        "__PARA__L1": 90,
        "__PIPE__L0": "off",
        "__TILE__L0": 2
      },
      "strategy": "S3",
      "rationale": "The best point is at 88% util; toggling TILE to 2 is the only untested coordinate on this exact winner and may reduce memory-port pressure without adding unroll copies."
    },
    {
      "point": {
        "__PARA__L0": 3,
        "__PARA__L1": 90,
        "__PIPE__L0": "",
        "__TILE__L0": 1
      },
      "strategy": "S3",
      "rationale": "The empty/non-off PIPE value is untested on the current best and changed another design's outcome dramatically (L1=32: 25831 off vs 466 NA/empty), so it is a cheap single-coordinate probe."
    }
  ],
  "rules": [
    {
      "id": "promote_l1full_l0small",
      "kind": "promote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L1",
            "value": 90
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L0",
            "value": 3
          }
        ]
      },
      "rationale": "The best known designs are all L1=90 full-unroll points with small L0: 373 at L0=1, 328 at L0=2, 313 at L0=3, so keep unseen near-best variants of that combo ranked high.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-90.__PIPE__L0-off.__TILE__L0-1",
        "__PARA__L0-2.__PARA__L1-90.__PIPE__L0-off.__TILE__L0-1",
        "__PARA__L0-3.__PARA__L1-90.__PIPE__L0-off.__TILE__L0-1"
      ]
    },
    {
      "id": "demote_high_l0_with_l1_gt1",
      "kind": "demote",
      "kernel": "gesummv",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L0",
            "value": 18
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L1",
            "value": 2
          }
        ]
      },
      "rationale": "Every synthesized high-L0/L1>1 combination is either slow (18,010-25,225 cycles), TIMEOUT, or OVER_RESOURCE, so demote that quadrant and keep budget on the L1=90/L0<=3 winner.",
      "evidence_keys": [
        "__PARA__L0-30.__PARA__L1-3.__PIPE__L0-off.__TILE__L0-1",
        "__PARA__L0-18.__PARA__L1-18.__PIPE__L0-NA.__TILE__L0-1",
        "__PARA__L0-32.__PARA__L1-3.__PIPE__L0-NA.__TILE__L0-1"
      ]
    }
  ]
}