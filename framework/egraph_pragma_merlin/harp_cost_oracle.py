"""
harp_cost_oracle.py — Cost oracle interface (Merlin pragma system)

Counterpart of ../egraph_pragma_vitis/gnn_cost_oracle.py.

=== Design: two kinds of Oracle ===

Phase 2 provides two oracle implementations; the caller chooses:

  1. GTLookupOracle       — ground-truth table lookup (GT-lookup mode)
                              · config in the HARP v21 db: return real perf + util
                              · not in db: return +inf (excluded from top-K)
                              · pro: zero dependencies, perf is ground truth not prediction
                              · con: under sparse GT, many candidates are masked by +inf
                              · use case: apples-to-apples comparison with HARP top-K
                                          (HARP can also only report perf for designs in GT)

  2. HARPGNNOracle        — HARP v21 GNN inference (GNN-inference mode, to be integrated)
                              · reuses HARP/src/dse.py::Explorer.get_results()
                              · gives predictions for any config (including those not in GT)
                              · pro: can discover designs not covered by GT that may be good
                              · con: depends on sys.path injection of the HARP repo source +
                                      working around FLAGS / saver global state
                              · current status: interface/skeleton complete, predict() marked TODO

  3. HybridOracle         — GT-lookup first, fall back to GNN on miss
                              · enabled once GNN-inference mode lands

=== Interface contract ===

All oracles implement ``MerlinCostOracleProtocol``::

    pred = oracle.predict(config)              # → CostPrediction
    preds = oracle.predict_batch(configs)      # → List[CostPrediction]

    pred.perf       # cycles, lower-is-better. +inf means 'unknown / invalid'
    pred.utils      # {'BRAM', 'DSP', 'LUT', 'FF'} → util ratio (0-1)
    pred.valid      # whether the util budget is violated
    pred.source     # 'gt_lookup' / 'harp_gnn' / 'gt_default'
                    # used in Phase 2.5 evaluation to distinguish "from GT truth" vs "from model prediction"

=== Phase 2.5 usage ===

    from .harp_cost_oracle import GTLookupOracle

    oracle = GTLookupOracle.load_for_kernel('atax', v_db='v21')

    # batch inference on EqSat candidates
    preds = oracle.predict_batch(eqsat_configs)

    # take top-K (perf ascending)
    ranked = sorted(zip(eqsat_configs, preds), key=lambda x: x[1].perf)
    topK = ranked[:10]

    # head-to-head best perf comparison with HARP top-10
    best_egraph_perf = topK[0][1].perf
    print(f"FORGE best perf: {best_egraph_perf}")
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Protocol

from .pragma_dsl import MerlinDesignConfig
from .ground_truth_db import GroundTruthDB, GTRecord


# ===========================================================================
# Prediction result dataclass
# ===========================================================================

@dataclass
class CostPrediction:
    """Cost oracle prediction result for a single design."""

    perf: float                                         # cycles, lower-is-better
    utils: Dict[str, float] = field(default_factory=dict)   # {'BRAM','DSP','LUT','FF'} → ratio (0-1)
    valid: bool = True                                  # True when within util budget
    source: str = "unknown"                             # 'gt_lookup' / 'harp_gnn' / ...
    canonical_key: str = ""                             # for joining tables in evaluate.py
    extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_known(self) -> bool:
        """Has a concrete value (not inf/NaN)."""
        return math.isfinite(self.perf)

    def __repr__(self) -> str:
        if not self.is_known:
            return (f"CostPrediction(perf=+inf, source={self.source}, "
                    f"key={self.canonical_key[:32]})")
        utils_str = ", ".join(f"{k}={v:.2f}" for k, v in self.utils.items())
        return (f"CostPrediction(perf={self.perf:.0f}, valid={self.valid}, "
                f"source={self.source}, utils=[{utils_str}])")


# ===========================================================================
# Oracle protocol
# ===========================================================================

class MerlinCostOracleProtocol(Protocol):
    """Minimal interface every Cost Oracle must implement."""

    def predict(self, config: MerlinDesignConfig) -> CostPrediction:
        ...

    def predict_batch(
        self, configs: List[MerlinDesignConfig]
    ) -> List[CostPrediction]:
        ...

    def name(self) -> str:
        ...


# ===========================================================================
# Oracle 1: GroundTruth Lookup (GT-lookup mode)
# ===========================================================================

class GTLookupOracle:
    """Look up real synthesis ground-truth results directly from the HARP v21 .db.

    Use cases:
      - baseline comparison with HARP top-K (HARP itself can only rely on GT truth)
      - Pareto / Hit@K / Regret@K evaluation (all need ground truth)
      - quick check whether FORGE's candidates are in GT

    Limitations:
      - configs not in GT: perf=+inf (excluded from top-K)
      - so 'top-K FORGE picks' is always 'top-K of (EqSat candidates ∩ GT)'

    Alternatives:
      - HARPGNNOracle predicts configs outside GT (GNN-inference mode)
      - HybridOracle combines both

    Usage::

        oracle = GTLookupOracle.load_for_kernel('atax')
        pred = oracle.predict(my_config)
        if pred.is_known:
            print(f"perf = {pred.perf}")
        else:
            print("config not in ground-truth DB")
    """

    def __init__(
        self,
        gt_db: GroundTruthDB,
        kernel_name: Optional[str] = None,
        util_budget: Optional[Dict[str, float]] = None,
    ):
        self.gt_db = gt_db
        self.kernel_name = kernel_name or gt_db.benchmark_name or "<unknown>"
        # default util budget: the customary HARP/AutoDSE threshold of 80%
        self.util_budget = util_budget or {
            "BRAM": 0.80, "DSP": 0.80, "LUT": 0.80, "FF": 0.80,
        }

    @classmethod
    def load_for_kernel(
        cls,
        kernel: str,
        v_db: str = "v21",
        harp_root: Optional[str] = None,
        util_budget: Optional[Dict[str, float]] = None,
    ) -> "GTLookupOracle":
        """Load this kernel's GT db via the HARP repo directory convention."""
        gt = GroundTruthDB.load_for_kernel(kernel, v_db=v_db, harp_root=harp_root)
        return cls(gt_db=gt, kernel_name=kernel, util_budget=util_budget)

    # -----------------------------------------------------------------
    # Predict interface
    # -----------------------------------------------------------------
    def predict(self, config: MerlinDesignConfig) -> CostPrediction:
        ck = config.to_canonical_key()
        rec = self.gt_db.lookup(ck)
        if rec is None:
            return CostPrediction(
                perf=float('inf'),
                utils={},
                valid=False,
                source="gt_lookup_miss",
                canonical_key=ck,
            )
        if not rec.is_synthesizable():
            # present in GT but HLS failed (perf=0 / valid=False)
            return CostPrediction(
                perf=float('inf'),
                utils={k: float(rec.res_util.get(f"util-{k}", 0.0))
                       for k in ("BRAM", "DSP", "LUT", "FF")},
                valid=False,
                source="gt_lookup_invalid",
                canonical_key=ck,
                extra={"ret_code": rec.ret_code, "level": rec.level},
            )
        # valid — check util budget
        utils = {
            k: float(rec.res_util.get(f"util-{k}", 0.0))
            for k in ("BRAM", "DSP", "LUT", "FF")
        }
        valid = all(
            utils.get(k, 0.0) <= self.util_budget.get(k, 1.0)
            for k in utils
        )
        return CostPrediction(
            perf=float(rec.perf),
            utils=utils,
            valid=valid,
            source="gt_lookup",
            canonical_key=ck,
            extra={"ret_code": rec.ret_code, "level": rec.level},
        )

    def predict_batch(
        self, configs: List[MerlinDesignConfig]
    ) -> List[CostPrediction]:
        return [self.predict(c) for c in configs]

    def name(self) -> str:
        return f"GTLookup({self.kernel_name})"

    # -----------------------------------------------------------------
    # debug statistics
    # -----------------------------------------------------------------
    def coverage_stats(
        self, configs: Iterable[MerlinDesignConfig]
    ) -> Dict[str, Any]:
        """GT hit-rate statistics for a batch of candidate configs."""
        configs = list(configs)
        n = len(configs)
        in_gt = 0
        valid_in_gt = 0
        for c in configs:
            rec = self.gt_db.lookup(c)
            if rec is not None:
                in_gt += 1
                if rec.is_synthesizable():
                    valid_in_gt += 1
        return {
            "total": n,
            "in_gt_db": in_gt,
            "valid_in_gt_db": valid_in_gt,
            "miss": n - in_gt,
            "hit_rate": (in_gt / n) if n else 0.0,
            "valid_rate": (valid_in_gt / n) if n else 0.0,
        }


# ===========================================================================
# Oracle 2: HARP-GNN Inference (GNN-inference mode — skeleton)
# ===========================================================================

class HARPGNNOracle:
    """HARP v21 GNN inference oracle (GNN-inference mode).

    Reuses HARP's trained v21 GNN model to predict *any* MerlinDesignConfig,
    including configs not in GT. This is the key difference from GTLookupOracle.

    Implementation path (see ``harp_inference_engine.HARPInferenceEngine``):
      1. inject ``HARP/src`` into sys.path
      2. inject a stub ``saver`` module to avoid logdir / tensorboardX side effects
      3. import config (get FLAGS), import Net + encode helpers
      4. load v21 .pth weights + encoder.klepto + pragma_dim.klepto
      5. predict(): MerlinDesignConfig.to_point() → encode → batch → forward → decode

    Cycles decoding (consistent with HARP training normalization):
        cycles = normalizer / 2^(2 * y_hat)        # normalizer = 1e7
        i.e. larger y_hat → fewer cycles → better design

    util threshold: default 80% (consistent with HARP/AutoDSE).
    """

    def __init__(
        self,
        kernel_name: str,
        harp_root: Optional[str] = None,
        v_db: str = "v21",
        util_budget: Optional[Dict[str, float]] = None,
        device: str = "cpu",
        batch_size: int = 32,
        lazy: bool = True,
    ):
        self.kernel_name = kernel_name
        self.harp_root = harp_root
        self.v_db = v_db
        self.util_budget = util_budget or {
            "BRAM": 0.80, "DSP": 0.80, "LUT": 0.80, "FF": 0.80,
        }
        self.device = device
        self.batch_size = batch_size
        self._engine = None
        if not lazy:
            self._initialize()

    def _initialize(self) -> None:
        if self._engine is not None:
            return
        # lazy import to avoid triggering HARP's sys.argv / FLAGS parsing at module load
        from .harp_inference_engine import HARPInferenceEngine
        self._engine = HARPInferenceEngine.get_instance(
            harp_root=self.harp_root,
            v_db=self.v_db,
            device=self.device,
        )

    # -----------------------------------------------------------------
    # Predict interface
    # -----------------------------------------------------------------
    def predict(self, config: MerlinDesignConfig) -> CostPrediction:
        return self.predict_batch([config])[0]

    def predict_batch(
        self, configs: List[MerlinDesignConfig]
    ) -> List[CostPrediction]:
        if self._engine is None:
            self._initialize()
        if not configs:
            return []

        points = [c.to_point() for c in configs]
        raw = self._engine.predict_for_kernel(  # type: ignore[union-attr]
            self.kernel_name,
            points,
            batch_size=self.batch_size,
            util_budget=self.util_budget,
        )

        out: List[CostPrediction] = []
        for cfg, r in zip(configs, raw):
            cycles = float(r.get("cycles", float("inf")))
            utils = dict(r.get("utils", {}))
            valid = bool(r.get("valid", False))
            if not math.isfinite(cycles) or cycles <= 0:
                # degenerate case: GNN produced a meaningless perf
                out.append(CostPrediction(
                    perf=float("inf"),
                    utils=utils,
                    valid=False,
                    source="harp_gnn_inf",
                    canonical_key=cfg.to_canonical_key(),
                    extra={"perf_raw": r.get("perf_raw")},
                ))
                continue
            out.append(CostPrediction(
                perf=cycles,
                utils=utils,
                valid=valid,
                source="harp_gnn",
                canonical_key=cfg.to_canonical_key(),
                extra={"perf_raw": r.get("perf_raw")},
            ))
        return out

    def name(self) -> str:
        return f"HARPGNN({self.kernel_name}, {self.v_db})"


# ===========================================================================
# Oracle 3: Hybrid (GT-lookup + GNN-inference)
# ===========================================================================

class HybridOracle:
    """GT-lookup first, fall back to GNN on miss.

    Requires HARPGNNOracle integration for the GNN fallback.
    In GT-lookup mode, ``predict_batch`` returns +inf for configs not in GT,
    effectively equivalent to GTLookupOracle.

    Options:
      - ``gnn_fallback=False``: equivalent to GTLookupOracle
      - ``gnn_fallback=True`` + GNN-inference integration complete: GNN fallback is called automatically
    """

    def __init__(
        self,
        gt_oracle: GTLookupOracle,
        gnn_oracle: Optional[HARPGNNOracle] = None,
        gnn_fallback: bool = False,
    ):
        self.gt = gt_oracle
        self.gnn = gnn_oracle
        self.gnn_fallback = gnn_fallback and (gnn_oracle is not None)

    def predict(self, config: MerlinDesignConfig) -> CostPrediction:
        pred = self.gt.predict(config)
        if pred.is_known or not self.gnn_fallback:
            return pred
        # GT miss → use GNN
        try:
            return self.gnn.predict(config)
        except NotImplementedError:
            # GNN-inference mode not ready yet — return the GT miss result (source 'gt_lookup_miss')
            return pred

    def predict_batch(
        self, configs: List[MerlinDesignConfig]
    ) -> List[CostPrediction]:
        gt_preds = self.gt.predict_batch(configs)
        if not self.gnn_fallback:
            return gt_preds
        # find the misses → GNN fallback
        out: List[CostPrediction] = []
        gnn_inputs: List[MerlinDesignConfig] = []
        gnn_indices: List[int] = []
        for i, p in enumerate(gt_preds):
            if p.is_known:
                out.append(p)
            else:
                out.append(p)
                gnn_inputs.append(configs[i])
                gnn_indices.append(i)
        if gnn_inputs:
            try:
                gnn_preds = self.gnn.predict_batch(gnn_inputs)
                for idx_in_out, gp in zip(gnn_indices, gnn_preds):
                    out[idx_in_out] = gp
            except NotImplementedError:
                pass
        return out

    def name(self) -> str:
        if self.gnn_fallback:
            return f"Hybrid(gt={self.gt.name()}, gnn={self.gnn.name()})"
        return f"Hybrid(gt-only, gt={self.gt.name()})"


# ===========================================================================
# Factory convenience function
# ===========================================================================

def make_oracle(
    kernel: str,
    mode: str = "gt_lookup",
    v_db: str = "v21",
    harp_root: Optional[str] = None,
    util_budget: Optional[Dict[str, float]] = None,
) -> MerlinCostOracleProtocol:
    """Convenience constructor for an Oracle.

    Args:
        kernel:  e.g. 'atax', 'nw'
        mode:    'gt_lookup' (GT-lookup mode, default) /
                 'harp_gnn'  (GNN-inference mode, to be integrated) /
                 'hybrid'    (gt first + gnn fallback)
        v_db:    HARP db version ('v21' default)
        harp_root:  HARP repo root
        util_budget:  override the default 80% limit

    Returns:
        Oracle instance
    """
    if mode == "gt_lookup":
        return GTLookupOracle.load_for_kernel(
            kernel, v_db=v_db, harp_root=harp_root, util_budget=util_budget,
        )
    if mode == "harp_gnn":
        return HARPGNNOracle(
            kernel_name=kernel, v_db=v_db, harp_root=harp_root,
            util_budget=util_budget,
        )
    if mode == "hybrid":
        gt = GTLookupOracle.load_for_kernel(
            kernel, v_db=v_db, harp_root=harp_root, util_budget=util_budget,
        )
        gnn = HARPGNNOracle(
            kernel_name=kernel, v_db=v_db, harp_root=harp_root,
            util_budget=util_budget, lazy=True,
        )
        return HybridOracle(gt, gnn, gnn_fallback=True)
    raise ValueError(
        f"Unknown oracle mode: {mode!r}. "
        f"Expected 'gt_lookup' / 'harp_gnn' / 'hybrid'."
    )
