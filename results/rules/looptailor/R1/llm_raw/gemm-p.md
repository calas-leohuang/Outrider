{
  "diagnosis": "Ladder: the L3=70 inner unroll is a clear 9.3x first rung, but at 29.7x above the compute floor with only 3.9% max_util the best is not saturated, so I refine that ladder while probing the untouched outer-unroll/structural families.",
  "pool_mode": "mixed",
  "seed_proposals": [
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 70,
        "__PIPE__L0": "off",
        "__PIPE__L2": "",
        "__TILE__L0": 1,
        "__TILE__L2": 1
      },
      "strategy": "S3",
      "rationale": "The best design still reports a non-pipelined trip-60 latency bottleneck with an II-violation warning and 3.9% util; enabling the L2 pipeline slot without flatten while keeping the winning L3=70 unroll directly targets that bottleneck."
    },
    {
      "point": {
        "__PARA__L0": 8,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 70,
        "__PIPE__L0": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L2": 1
      },
      "strategy": "S4",
      "rationale": "R0 high-para designs used only L3=32 with many sibling paras; testing a moderate L0=8 stack over the actual winning L3=70 has copies ~560, far below the 2048 synthesis fence, and attacks the remaining outer serialisation."
    },
    {
      "family": "F7",
      "strategy": "S2",
      "rationale": "No R0 point unrolled the outer L0=60 loop while leaving inner loops at defaults; this untouched structural family has comparable effective copies to the best (~60 vs 70) and could expose row-parallelism that inner L3 alone misses."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L1": 1,
        "__PARA__L2": 1,
        "__PARA__L3": 70,
        "__PIPE__L0": "off",
        "__PIPE__L2": "off",
        "__TILE__L0": 1,
        "__TILE__L2": 2
      },
      "strategy": "S3",
      "rationale": "The repeated no-fixed-latency root causes point to B_0 memory-port pressure; TILE_L2=2 is the only legal tile increment on the winning point and tests whether splitting the 80-trip L2 dimension relieves that port bottleneck."
    }
  ],
  "rules": [
    {
      "id": "prom_l3deep_low",
      "kind": "promote",
      "kernel": "gemm-p",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_ge", "slot": "__PARA__L3", "value": 70},
          {"type": "slot_value_le", "slot": "__PARA__L0", "value": 1},
          {"type": "slot_value_le", "slot": "__PARA__L1", "value": 1},
          {"type": "slot_value_le", "slot": "__PARA__L2", "value": 1},
          {"type": "slot_value_in", "slot": "__TILE__L0", "values": [1]},
          {"type": "slot_value_in", "slot": "__TILE__L2", "values": [1]}
        ]
      },
      "rationale": "The only measured 9.3x speedup and current best is exactly L3=70 with no upper/sibling PARA and no tiling; preserve that exact winning structure rather than stacking weak L1/L2 levers.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-70.__PIPE__L0-off.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_pipeL0_flatten",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "PIPE_L0=flatten timed out even at all-default PARA settings, so top-level flatten is a scheduling/stage-explosion hazard.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-1.__PARA__L2-1.__PARA__L3-1.__PIPE__L0-flatten.__PIPE__L2-off.__TILE__L0-1.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_tileL0_ge2",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "slot_value_ge",
        "slot": "__TILE__L0",
        "value": 2
      },
      "rationale": "Every USABLE design has TILE_L0=1, while TILE_L0=8 appears in every no-fixed-latency failure; demote larger L0 tiling until contradicted.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L1-14.__PARA__L2-16.__PARA__L3-1.__PIPE__L0-off.__PIPE__L2-flatten.__TILE__L0-8.__TILE__L2-1",
        "__PARA__L0-6.__PARA__L1-16.__PARA__L2-20.__PARA__L3-1.__PIPE__L0-off.__PIPE__L2-flatten.__TILE__L0-8.__TILE__L2-1",
        "__PARA__L0-1.__PARA__L1-16.__PARA__L2-16.__PARA__L3-1.__PIPE__L0-off.__PIPE__L2-flatten.__TILE__L0-8.__TILE__L2-1"
      ]
    },
    {
      "id": "demote_eff_parallel_gt_2048",
      "kind": "demote",
      "kernel": "gemm-p",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 2048
      },
      "rationale": "Combo_cliff shows USABLE designs stop at eff_parallel=2048 and the counted complex failure is at 5600; demote joint stacking beyond the soft synthesis fence.",
      "evidence_keys": [
        "__PARA__L0-6.__PARA__L1-16.__PARA__L2-20.__PARA__L3-1.__PIPE__L0-off.__PIPE__L2-flatten.__TILE__L0-8.__TILE__L2-1"
      ]
    }
  ]
}