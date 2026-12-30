{
  "diagnosis": "Valley: the R0 map is a valley at the default point — every measured PARALLEL single-lever move raises cycles to 1.315M-1.511M and flattening L0 fails, yet the compute floor is 1581 cycles and untouched axes such as __PARA__L0, PIPE on ('') and TILE have never been synthesized, so the default should only be treated as an anchor not an optimum.",
  "pool_mode": "explore",
  "seed_proposals": [
    {
      "family": "F9",
      "strategy": "S2",
      "rationale": "R0 never isolates a pure flatten of the sibling loop nests without stacking inner PARA, and F9 is the legal way to probe whether restructuring the whole L0 body itself is the missing transform after top flatten already failed."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L0_0": 1,
        "__PARA__L0_1": 1,
        "__PARA__L0_1_0": 1,
        "__PARA__L0_2": 1,
        "__PARA__L0_2_0": 1,
        "__PARA__L0_3": 1,
        "__PARA__L0_3_0": 1,
        "__PIPE__L0": "",
        "__PIPE__L0_1": "off",
        "__PIPE__L0_2": "off",
        "__PIPE__L0_3": "off",
        "__TILE__L0": 1,
        "__TILE__L0_1": 1,
        "__TILE__L0_2": 1,
        "__TILE__L0_3": 1
      },
      "strategy": "S4",
      "rationale": "Every usable diagnosis shows the unpipelined trip-40 L0 loop as the 100% bottleneck, and PIPE__L0='' (pipeline-on) is the untested top-level schedule transform while PIPE__L0='flatten' already gave NO_REPORT."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "__PARA__L0 was never swept in R0, so increasing the outer time loop from 1 to 2 is a low-copy, below-the-80-wall test of whether time-step unrolling can break the 570281-cycle L0 bottleneck."
    },
    {
      "neighbour": "N16",
      "strategy": "S3",
      "rationale": "No R0 design changes any __TILE__ slot, so a single tile-2 on L0 gives the first real evidence of whether tiling can restructure the access/reuse pattern without adding PARALLEL pressure."
    },
    {
      "point": {
        "__PARA__L0": 1,
        "__PARA__L0_0": 1,
        "__PARA__L0_1": 1,
        "__PARA__L0_1_0": 80,
        "__PARA__L0_2": 1,
        "__PARA__L0_2_0": 1,
        "__PARA__L0_3": 1,
        "__PARA__L0_3_0": 1,
        "__PIPE__L0": "off",
        "__PIPE__L0_1": "off",
        "__PIPE__L0_2": "off",
        "__PIPE__L0_3": "off",
        "__TILE__L0": 1,
        "__TILE__L0_1": 8,
        "__TILE__L0_2": 1,
        "__TILE__L0_3": 1
      },
      "strategy": "S4",
      "rationale": "The R0 L0_1_0=80 run was usable but hit an 'Unable to schedule load' II violation; combining that same parallel demand with the never-tested TILE_L0_1=8 is the evidence-based attempt to supply the missing memory-side transform rather than abandoning parallelism."
    }
  ],
  "rules": [
    {
      "id": "demote_outer_l0_flatten",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "slot_value_in",
        "slot": "__PIPE__L0",
        "values": ["flatten"]
      },
      "rationale": "Flattening the top L0 loop produced NO_REPORT even though the identical point with PIPE__L0='off' is the current best usable design.",
      "evidence_keys": ["__PARA__L0-1.__PARA__L0_0-1.__PARA__L0_1-1.__PARA__L0_1_0-1.__PARA__L0_2-1.__PARA__L0_2_0-1.__PARA__L0_3-1.__PARA__L0_3_0-1.__PIPE__L0-flatten.__PIPE__L0_1-off.__PIPE__L0_2-off.__PIPE__L0_3-off.__TILE__L0-1.__TILE__L0_1-1.__TILE__L0_2-1.__TILE__L0_3-1"]
    },
    {
      "id": "demote_eff_parallel_gt_80",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "eff_parallel_gt",
        "threshold": 80
      },
      "rationale": "All usable designs top out at effective parallelism 80, while the two R0 timeouts sit at effective copies 320 and 4720, so stacked hyper-parallel designs should be ranked below that fence.",
      "evidence_keys": [
        "__PARA__L0-1.__PARA__L0_0-1.__PARA__L0_1-59.__PARA__L0_1_0-80.__PARA__L0_2-1.__PARA__L0_2_0-1.__PARA__L0_3-1.__PARA__L0_3_0-1.__PIPE__L0-off.__PIPE__L0_1-off.__PIPE__L0_2-off.__PIPE__L0_3-flatten.__TILE__L0-1.__TILE__L0_1-1.__TILE__L0_2-1.__TILE__L0_3-1",
        "__PARA__L0-1.__PARA__L0_0-1.__PARA__L0_1-16.__PARA__L0_1_0-20.__PARA__L0_2-1.__PARA__L0_2_0-1.__PARA__L0_3-1.__PARA__L0_3_0-1.__PIPE__L0-off.__PIPE__L0_1-off.__PIPE__L0_2-flatten.__PIPE__L0_3-off.__TILE__L0-1.__TILE__L0_1-1.__TILE__L0_2-1.__TILE__L0_3-1"
      ]
    }
  ]
}