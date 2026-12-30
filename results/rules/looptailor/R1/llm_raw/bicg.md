{
  "diagnosis": "ladder: the best cycle counts all climb the full innermost-unroll (L2=116) or flatten-with-L1 axes (848 vs 1462 cycles), and 13% max util plus 14.4x roofline headroom indicate the winning ladder can still be pushed.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "Keeps the P2=116 winning structure and raises L1 by one step with TILE=1; the analogous TILE=4 variant failed, so this isolates the safe L1 increment."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Modifies only L0 of the current best, checking whether the untouched outer loop contributes latency or just extra copies."
    },
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "This systematically enumerated family combines L1=32 with the proven L2=116; L1 alone looked poor, but joint effects can differ and no TILE>1 is present."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 32,
        "__PARA__L2": 1,
        "__PIPE__L1": "flatten",
        "__TILE__L1": 1
      },
      "strategy": "S1",
      "rationale": "The flatten family improved from L1=4 to L1=8 (2332 to 1462 cycles) with only 9% util, so pushing L1 to the largest legal value 32 shortens the flattened trip further."
    }
  ],
  "rules": [
    {
      "id": "promote_p2_full",
      "kind": "promote",
      "kernel": "bicg",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L2",
        "value": 116
      },
      "rationale": "The only huge single-lever gain came from unrolling L2 to 116 (848 cycles), so candidates retaining full innermost parallelism inherit the winning structure.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-1"
      ]
    },
    {
      "id": "promote_flat_l1_ge8",
      "kind": "promote",
      "kernel": "bicg",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["flatten"]
          },
          {
            "type": "slot_value_ge",
            "slot": "__PARA__L1",
            "value": 8
          }
        ]
      },
      "rationale": "Within the flatten family, raising L1 from 4 to 8 cut cycles from 2332 to 1462, so untested L1>=8 flatten designs are promising.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-8.__PARA__L2-1.__PIPE__L1-flatten.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_tile_ge2",
      "kind": "demote",
      "kernel": "bicg",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L1",
        "value": 2
      },
      "rationale": "TILE=2 and TILE=4 designs near the best structure hit OK_NO_FIXED_LATENCY, while every USABLE low-cycle design has TILE=1, so high TILE should be down-ranked.",
      "evidence_keys": [
        "__PARA__L0-16.__PARA__L1-1.__PARA__L2-16.__PIPE__L1-NA.__TILE__L1-2",
        "__PARA__L0-2.__PARA__L1-2.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-4"
      ]
    }
  ]
}