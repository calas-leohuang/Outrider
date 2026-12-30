{
  "diagnosis": "near-optimal — the current best is 10961 cycles, only 6.9x from the 1581-cycle compute floor, and all R3 one-coordinate probes around the previous full-leaf best landed at 11361-12841 except the L0_0=2 move that produced the new best; remaining progress is local refinement of that fast island.",
  "pool_mode": "refine",
  "seed_proposals": [
    {
      "neighbour": "N2",
      "strategy": "S3",
      "rationale": "R3 showed the only successful extra factor on the full-leaf fast island was L0_0=2 (12561 to 10961); legal headroom on the same slot is next at 4, so test that coordinate before adding other changes."
    },
    {
      "neighbour": "N5",
      "strategy": "S3",
      "rationale": "On the previous full-leaf anchor, L0_2=2 was the best non-L0_0 small-middle move (11361); combine that confirmed positive axis with the current L0_0=2."
    },
    {
      "neighbour": "N7",
      "strategy": "S3",
      "rationale": "L0_3=2 independently gave 11401 on the previous anchor, so with L0_0=2 it is the second clean untested coordinate of the same fast island."
    },
    {
      "neighbour": "N1",
      "strategy": "S3",
      "rationale": "Outer L0=2 was nearly neutral on the previous anchor (12541 vs 12561) and is legal at eff_parallel 160; with L0_0=2 it tests the final structural axis without crossing the >160 fence."
    },
    {
      "neighbour": "N3",
      "strategy": "S3",
      "rationale": "L0_1=2 was only slightly negative on the previous anchor (12841) while high L0_1 values time out; the low-factor value combined with L0_0=2 remains a legal coverage probe of the fast island."
    }
  ],
  "rules": [
    {
      "id": "promote_fullleaf_na_combo",
      "kind": "promote",
      "kernel": "fdtd-2d",
      "condition": {
        "type": "and",
        "subs": [
          {"type": "slot_value_in", "slot": "__PIPE__L0_1", "values": ["NA"]},
          {"type": "slot_value_in", "slot": "__PIPE__L0_2", "values": ["NA"]},
          {"type": "slot_value_in", "slot": "__PIPE__L0_3", "values": ["NA"]},
          {"type": "slot_value_ge", "slot": "__PARA__L0_0", "value": 2},
          {"type": "slot_value_ge", "slot": "__PARA__L0_1_0", "value": 32},
          {"type": "slot_value_ge", "slot": "__PARA__L0_2_0", "value": 32},
          {"type": "slot_value_ge", "slot": "__PARA__L0_3_0", "value": 32}
        ]
      },
      "rationale": "The only fast cluster (10961, 11361, 11401, 12541 etc.) is the full-deep-leaf combo with NA middle pipes, while designs missing any full leaf are 222k-1.3M cycles.",
      "evidence_keys": ["best-10961", "fullleaf-12561", "fullleaf_l02-11361", "fullleaf_l03-11401"]
    },
    {
      "id": "demote_high_para_L0_1",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {"type": "slot_value_ge", "slot": "__PARA__L0_1", "value": 16},
      "rationale": "__PARA__L0_1=59 timed out twice and the per-slot signal marks high values on this middle loop FAIL, so large factors here should be ranked below the usable low-factor versions.",
      "evidence_keys": ["TIMEOUT-copies-4720", "R3-TIMEOUT-L0_1-59"]
    },
    {
      "id": "demote_eff_parallel_gt_160",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {"type": "eff_parallel_gt", "threshold": 160},
      "rationale": "The combo_cliff diagnostic says usable designs stop at eff_parallel=160 and timeouts appear beyond it, so deprioritize joint-unroll monsters while keeping the fence reversible.",
      "evidence_keys": ["combo_cliff-soft-fence", "TIMEOUT-copies-320", "TIMEOUT-copies-4720"]
    },
    {
      "id": "demote_pipe_L0_flatten",
      "kind": "demote",
      "kernel": "fdtd-2d",
      "condition": {"type": "slot_value_in", "slot": "__PIPE__L0", "values": ["flatten"]},
      "rationale": "The only attempt to flatten the L0 ancestor produced NO_REPORT, and diagnostics warn it cannot flatten more than one subloop, so this pragma value should not be prioritized.",
      "evidence_keys": ["R0-PIPE_L0-flatten-NO_REPORT"]
    }
  ]
}