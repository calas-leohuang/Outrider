#!/usr/bin/env python3
"""random_oracle.py — ranker for the noGNN_FORGE ablation ([noGNN] added 2026-08-24).

Replaces CoGNNOracle: **hash-based random scoring** instead of GNN prediction; the rest of the pipeline is untouched.
Purpose: quantitatively settle the contribution of GNN coarse ranking inside FORGE (ablating the final CoGNNs_FORGE).

Three design properties:
  (1) deterministic -- score = sha256(SEED:kernel:canonical_key) -> reproducible;
  (2) same design gets the same score across rounds -- consistent with a real predictor, so selection is stable;
  (3) zero correlation with design content -- pure random, clean ablation (no structural/physical features are looked at).
validity is always True: in CoGNNs_FORGE the real blockers of overflow monsters were always the physical guardrails
(DSP_CAP/IR_MAX/copies gating, all kept); the GNN valid bit was never trusted anyway.
Interface is fully equivalent to CoGNNOracle/HARPGNNOracle (compatible constructor args, predict_batch returns CostPrediction).
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from egraph_pragma_merlin.harp_cost_oracle import CostPrediction      # noqa: E402
from egraph_pragma_merlin.pragma_dsl import MerlinDesignConfig        # noqa: E402
from egraph_pragma_merlin.ground_truth_db import canonical_key_from_point  # noqa: E402

SEED = os.environ.get("NOGNN_SEED", "20260824")


class RandomOracle:
    """Interface mirrors CoGNNOracle; score = hash-based uniform random (see module docstring)."""

    def __init__(self, kernel_name: str, util_budget: Optional[Dict[str, float]] = None,
                 device: str = "cpu", batch_size: int = 64, **_kw):
        self.kernel = kernel_name

    def _score(self, ck: str) -> float:
        h = hashlib.sha256(f"{SEED}:{self.kernel}:{ck}".encode()).hexdigest()
        # 64bit -> uniform (0,1) -> scaled to "pseudo cycles" in 1..1e6 (only the ordering is used)
        u = int(h[:16], 16) / float(1 << 64)
        return 1.0 + u * 1e6

    def predict(self, config: MerlinDesignConfig) -> CostPrediction:
        return self.predict_batch([config])[0]

    def predict_batch(self, configs: List[MerlinDesignConfig]) -> List[CostPrediction]:
        out: List[CostPrediction] = []
        for c in configs:
            ck = canonical_key_from_point(c.to_point())
            out.append(CostPrediction(perf=self._score(ck), utils={}, valid=True,
                                      source="random", canonical_key=ck))
        return out
