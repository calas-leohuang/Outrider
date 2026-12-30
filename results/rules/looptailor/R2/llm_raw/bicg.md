{
  "diagnosis": "ladder — full-L2/low-L1/TILE1 designs dominate the best cycle counts (848/844/790), and raising L0 from 1 to 2 already improved 848→790 at only 13% DSP utilisation, so the near-best full-L2 rungs are the highest-yield next tests.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "R1 confirmed the L0 rung on the full-L2 structure (1→2 improved 848→790); N1 is the next TILE=1 rung and avoids the previous TILE>1 no-fixed-latency failures paired with L0=4/8."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PARA__L1": 1,
        "__PARA__L2": 116,
        "__PIPE__L1": "off",
        "__TILE__L1": 1
      },
      "strategy": "S3",
      "rationale": "The only existing full-L2 L0=8 sample also had TILE=2 and lost fixed latency, so testing L0=8 with TILE=1 isolates whether TILE rather than the L0 rung caused the no-fixed-latency outcome."
    },
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "This best-anchor L1=2 variant with TILE=1 is unsynthesised; the one-step L0=2 and L1=2 variants were 790 and 844 cycles, so the joint L0=2/L1=2 point tests whether the effects add or interact non-additively."
    },
    {
      "family": "F2",
      "strategy": "S2",
      "rationale": "F2 is an untested deep-para family that still unrolls the inner loop, with effective parallelism 512 below the 928 timeout fence, unlike the L1=32/L2=116 combination that timed out."
    }
  ],
  "rules": [
    {
      "id": "promote_full_l2_low_l1_tile1",
      "kind": "promote",
      "kernel": "bicg",
      "condition": {
        "type": "and",
        "subs": [
          {
            "type": "slot_value_in",
            "slot": "__PARA__L2",
            "values": [116]
          },
          {
            "type": "slot_value_le",
            "slot": "__PARA__L1",
            "value": 2
          },
          {
            "type": "slot_value_in",
            "slot": "__PIPE__L1",
            "values": ["off", ""]
          },
          {
            "type": "slot_value_in",
            "slot": "__TILE__L1",
            "values": [1]
          }
        ]
      },
      "rationale": "Every sub-850-cycle usable design keeps L2=116, L1<=2, non-flatten and TILE=1; the confirmed remaining lever is the L0 factor.",
      "evidence_keys": [
        "__PARA__L0-2.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-2.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-1"
      ]
    },
    {
      "id": "demote_l1_ge32",
      "kind": "demote",
      "kernel": "bicg",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__PARA__L1",
        "value": 32
      },
      "rationale": "Every synthesized L1=32 variant either timed out (with flatten or with L2=116) or produced 34k-68k cycles, so high L1 should not be stacked near the full-L2 winner.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-116.__PIPE__L1-NA.__TILE__L1-1",
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-1.__PIPE__L1-flatten.__TILE__L1-1",
        "__PARA__L0-32.__PARA__L1-32.__PARA__L2-1.__PIPE__L1-off.__TILE__L1-1"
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
      "rationale": "TILE_L1 values above 1 accompany every OK_NO_FIXED_LATENCY/no-cycle outcome in the full-L2 samples, and the per-slot signal shows usable TILE only at value 1.",
      "evidence_keys": [
        "__PARA__L0-8.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-2",
        "__PARA__L0-4.__PARA__L1-1.__PARA__L2-116.__PIPE__L1-off.__TILE__L1-4",
        "__PARA__L0-16.__PARA__L1-1.__PARA__L2-16.__PIPE__L1-NA.__TILE__L1-2"
      ]
    },
    {
      "id": "demote_eff_gt_928",
      "kind": "demote",
      "kernel": "bicg",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 928
      },
      "rationale": "Usable designs top out at effective parallelism 928 while the L1=32/L2=116 timeout reached 3712, so high joint-parallelism stacks should be demoted as a soft scheduling-explosion fence.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-32.__PARA__L2-116.__PIPE__L1-NA.__TILE__L1-1"
      ]
    }
  ]
}