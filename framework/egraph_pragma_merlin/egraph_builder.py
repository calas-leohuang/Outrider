"""
egraph_builder.py — E-Graph construction + EqSat saturation for the Merlin pragma system
(LoopTailor, internal codename FORGE: equality-saturation-style rule-driven
design-space generator)

Counterpart of ../egraph_pragma_vitis/egraph_builder.py (Vitis HLS version).

=== Relationship to the Vitis version ===

The E-Graph algorithm (e-class dedup + rule-based saturation) is independent of
the pragma system and could in principle reuse the vitis version. But the vitis
helpers (_describe_merge_diff / _compact_pragma_str etc.) read LoopPragma/ArrayPragma
fields directly and are tightly coupled to the Vitis system, so cross-module reuse
breaks easily. This file therefore provides an **independent** compact
EGraph + EqSat engine that depends only on:

  - MerlinDesignConfig.config_hash()    (dedup)
  - MerlinDesignConfig.copy()           (rule rewrite)
  - DSConfig + is_valid_assignment()    (cross-knob constraint validation)
  - MerlinRuleLibrary interface         (implemented in rewrite_rules.py)

=== Key differences (vs vitis) ===

| Aspect        | Vitis version                             | Merlin version (this module)              |
|---------------|-------------------------------------------|-------------------------------------------|
| Initial e-class | default DesignConfig parsed from C file | default value combination of ds_config.json |
| Parse input   | C source + Vitis pragma comments + AST    | ds_config.json (no AST needed)            |
| Node payload  | DesignConfig (loop+array+func pragma)     | MerlinDesignConfig (PIPE+PARA+TILE slots) |
| Constraint check | rule_library.check_constraints (semantic) | is_valid_assignment (ds_config eval)   |
| Saturation    | 16 rules, Step1-5 loop                    | ~10 rules, Step1-5 loop                   |

=== Position in the system ===

  ds_config.json
        ↓
  load_ds_config (ds_config_loader.py)
        ↓
  this module: MerlinEqSatEngine.run(initial=ds.default_config(), rules=...)
        ↓
  EqSat saturation loop:
        Exploration → Implication → Add (with ds_config validation)
        → Equivalence → next iter
        ↓
  list[MerlinDesignConfig]
        ↓
  harp_cost_oracle.py (HARP-GNN inference → QoR prediction)

=== Saturation termination conditions (any one stops) ===

  - max_iterations         default 8 rounds
  - max_egraph_nodes       default 5000 designs
  - time_budget_sec        default 60s wall-clock
  - no-new-class           e-graph fixed point (no new hash added this round)

=== Design choice: why not reuse the vitis EGraph class ===

The vitis EGraph is only ~80 lines; rather than importing it via sys.path hacks
(which pollutes package boundaries, and the HARP submodule paths are already messy),
it is simpler to replicate it. Advantages:
  1. the egraph_pragma_merlin package is **fully self-contained**, no vitis dependency
  2. if the two pragma systems' EGraphs evolve differently, they will not break each other
  3. test isolation — Merlin unit tests do not need the vitis dependencies installed
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol, Set, Tuple

from .pragma_dsl import MerlinDesignConfig
from .ds_config_loader import (
    DSConfig,
    load_ds_config,
    is_valid_assignment,
)


logger = logging.getLogger(__name__)


# ===========================================================================
# Rule Library interface (duck-typing) — concrete implementation in rewrite_rules.py
# ===========================================================================

class MerlinRuleLibraryProtocol(Protocol):
    """Minimal interface the E-Graph engine requires from a rule library.

    Concrete implementation lives in rewrite_rules.py (MerlinRuleLibrary class).
    This protocol keeps the engine decoupled from a specific rule set, easing unit tests/mocks.
    """

    def apply_explorations(
        self,
        config: MerlinDesignConfig,
        max_variants: int = 200,
    ) -> List[MerlinDesignConfig]:
        ...

    def apply_implications(
        self,
        config: MerlinDesignConfig,
    ) -> List[MerlinDesignConfig]:
        ...

    def apply_equivalences(
        self,
        config: MerlinDesignConfig,
    ) -> MerlinDesignConfig:
        ...

    def rule_summary(self) -> str:
        ...


# ===========================================================================
# E-Graph data structure (hash-based, payload = MerlinDesignConfig)
# ===========================================================================

class MerlinEGraph:
    """E-Graph container: hash dedup + equivalence-class pointers.

    Each e-node's payload is a complete ``MerlinDesignConfig``.
    e-classes use a simplified union-find (a single dict pointer suffices), because
    config-level equivalence merges are rare in the Merlin system (unlike term
    rewriting systems with many equivalences).

    Difference from traditional term-level e-saturation:
      - traditional: e-node = expression subterm, e-class = set of semantically equivalent subterms
      - here: e-node = complete design config, e-class mainly serves dedup;
              equivalence rules (rule_pipe_off_eq_para_1 etc.) are still useful,
              just triggered less often
    """

    def __init__(self) -> None:
        # canonical_hash → MerlinDesignConfig
        self._configs: Dict[str, MerlinDesignConfig] = {}
        # canonical_hash → representative_hash (simplified union-find, single-level pointer)
        self._eclass: Dict[str, str] = {}

    @property
    def size(self) -> int:
        return len(self._configs)

    # --- add / remove / contains ---

    def add(self, config: MerlinDesignConfig) -> bool:
        """Add a config. Returns False if already present (same hash), True if newly added."""
        h = config.config_hash()
        if h in self._configs:
            return False
        self._configs[h] = config
        self._eclass[h] = h
        return True

    def contains(self, config: MerlinDesignConfig) -> bool:
        return config.config_hash() in self._configs

    def remove(self, config: MerlinDesignConfig) -> bool:
        h = config.config_hash()
        if h not in self._configs:
            return False
        del self._configs[h]
        self._eclass.pop(h, None)
        return True

    # --- merge (equivalence-class merge) ---

    def merge(
        self,
        original: MerlinDesignConfig,
        normalized: MerlinDesignConfig,
    ) -> bool:
        """Mark ``original`` as equivalent to ``normalized`` (e-class merge).

        Strategy: keep ``normalized`` (the canonical form), remove ``original``,
        but keep the original hash → normalized hash mapping in the e-class table
        (for lookup tracing).

        Returns:
            True if a merge actually happened (hashes differ and original is in the graph).
        """
        ho = original.config_hash()
        hn = normalized.config_hash()
        if ho == hn:
            return False
        if ho not in self._configs:
            return False
        # ensure normalized is in the graph
        if hn not in self._configs:
            self._configs[hn] = normalized
            self._eclass[hn] = hn
        # original no longer exists independently; point it to normalized
        del self._configs[ho]
        self._eclass[ho] = hn
        return True

    def find(self, h: str) -> str:
        """Union-find: follow pointers to the representative hash, with path compression."""
        # single-level pointer suffices (chains are usually ≤ 2 in the Merlin system)
        nxt = self._eclass.get(h, h)
        if nxt == h:
            return h
        root = self.find(nxt)
        self._eclass[h] = root
        return root

    # --- retrieval ---

    def get_all_configs(self) -> List[MerlinDesignConfig]:
        return list(self._configs.values())

    def get_config_hashes(self) -> Set[str]:
        return set(self._configs.keys())

    def lookup(self, h: str) -> Optional[MerlinDesignConfig]:
        return self._configs.get(self.find(h))

    def clear(self) -> None:
        self._configs.clear()
        self._eclass.clear()


# ===========================================================================
# Saturation config + statistics
# ===========================================================================

@dataclass
class MerlinSaturationConfig:
    """E-Graph EqSat run parameters."""

    max_iterations: int = 8
    max_egraph_nodes: int = 5000
    max_variants_per_rule: int = 200
    time_budget_sec: float = 60.0

    enable_explorations: bool = True
    enable_implications: bool = True
    enable_equivalences: bool = True

    # debug/logging
    verbose: bool = False
    progress_every: int = 500   # print progress every N nodes added
    record_merges: bool = False  # record details of every equivalence merge


@dataclass
class MergeRecord:
    """Details of one equivalence merge, for reviewing e-graph behavior."""
    iteration: int = 0
    rule_name: str = ""
    original_key: str = ""
    normalized_key: str = ""

    def __str__(self) -> str:
        return (f"[merge@iter{self.iteration}] {self.rule_name}: "
                f"{self.original_key[:60]} → {self.normalized_key[:60]}")


@dataclass
class MerlinEGraphStats:
    """Saturation statistics."""

    iterations: int = 0
    total_nodes_added: int = 0       # cumulative successful adds (including those later merged)
    total_nodes_pruned: int = 0      # rejected by ds_config constraints
    total_merges: int = 0
    total_rule_apply_attempts: int = 0
    total_rule_apply_success: int = 0

    elapsed_seconds: float = 0.0
    final_node_count: int = 0
    early_stop_reason: str = ""

    rule_apply_counts: Dict[str, int] = field(default_factory=dict)
    merge_records: List[MergeRecord] = field(default_factory=list, repr=False)

    def summary(self) -> str:
        lines = [
            f"=== MerlinEGraphStats ===",
            f"  iterations:            {self.iterations}",
            f"  final_node_count:      {self.final_node_count}",
            f"  total_nodes_added:     {self.total_nodes_added}",
            f"  total_nodes_pruned:    {self.total_nodes_pruned}",
            f"  total_merges:          {self.total_merges}",
            f"  rule_apply_attempts:   {self.total_rule_apply_attempts}",
            f"  rule_apply_success:    {self.total_rule_apply_success}",
            f"  elapsed:               {self.elapsed_seconds:.2f}s",
            f"  early_stop:            {self.early_stop_reason}",
        ]
        if self.rule_apply_counts:
            top = sorted(self.rule_apply_counts.items(),
                         key=lambda kv: -kv[1])[:8]
            lines.append(f"  top rules: {top}")
        return "\n".join(lines)


# ===========================================================================
# EqSat main engine
# ===========================================================================

class MerlinEqSatEngine:
    """Main EqSat loop of the Merlin pragma E-Graph.

    Core differences from the Vitis version:
      - constraint checking uses ``ds_config_loader.is_valid_assignment``
        (evaluates the options expressions in ds_config.json) instead of hand-written rule.check
      - no AST/CSourceParser needed
      - initial design is ``DSConfig.default_config()`` (Merlin default: all 1 / 'off')

    One saturation round = 5 steps (mirrors the vitis structure for cross-validation):
      Step 1  Exploration:    rule_library.apply_explorations(cfg)
      Step 2  Implication:    rule_library.apply_implications(cfg)
      Step 3  Add:            add all new configs to the e-graph (with ds_config validation)
      Step 4  Equivalence:    normalize each e-class, merge configs with different hash but equivalent
      Step 5  (Constraint):   already done in Step 3 (ds_config validation needs no post-pruning)

    Usage::

        ds = load_ds_config('atax_ds_config.json')
        rules = build_merlin_rule_library(ds)
        engine = MerlinEqSatEngine(ds, rule_library=rules)
        configs = engine.run()
        print(engine.stats.summary())
    """

    def __init__(
        self,
        ds: DSConfig,
        rule_library: Optional[MerlinRuleLibraryProtocol] = None,
    ) -> None:
        self.ds = ds
        self.rule_library = rule_library
        self.egraph = MerlinEGraph()
        self.stats = MerlinEGraphStats()

    # ------------------------------------------------------------------
    # main entry
    # ------------------------------------------------------------------
    def run(
        self,
        initial_config: Optional[MerlinDesignConfig] = None,
        sat_cfg: Optional[MerlinSaturationConfig] = None,
    ) -> List[MerlinDesignConfig]:
        """Run saturation; return all valid, deduplicated ``MerlinDesignConfig``."""

        if initial_config is None:
            initial_config = self.ds.default_config()
        if sat_cfg is None:
            sat_cfg = MerlinSaturationConfig()

        if self.rule_library is None:
            raise RuntimeError(
                "MerlinEqSatEngine.run(): rule_library not set. "
                "Pass it to the constructor or set the attribute. "
                "(concrete RuleLibrary implementation: egraph_pragma_merlin.rewrite_rules)"
            )

        # reset state
        self.egraph.clear()
        self.stats = MerlinEGraphStats()
        start = time.time()

        # verify the initial config is inside ds_config (Merlin default is always valid; defensive check)
        ok, reason = is_valid_assignment(self.ds, initial_config.to_point())
        if not ok:
            raise RuntimeError(
                f"initial_config not valid under ds_config: {reason}\n"
                f"  config = {initial_config.summary()}"
            )
        self.egraph.add(initial_config)
        self.stats.total_nodes_added = 1

        if sat_cfg.verbose:
            logger.info(
                f"[saturation] start kernel={self.ds.benchmark_name} "
                f"max_iter={sat_cfg.max_iterations} "
                f"max_nodes={sat_cfg.max_egraph_nodes} "
                f"time_budget={sat_cfg.time_budget_sec}s"
            )

        # ============================================================
        # Worklist BFS (replaces a per-round re-scan that had a false fixed point)
        # ------------------------------------------------------------
        # Problem with a per-round re-scan: each round `current_configs = get_all_configs()` took all configs,
        #   and the capacity-break always truncated at the same early batch in
        #   insertion order, so deep configs never got expanded, and the early
        #   region kept churning out duplicates, triggering a "false fixed point"
        #   (get_config_hashes()==prev_hashes) and premature convergence —
        #   reachable good designs (e.g. adi/covariance winners) were missed.
        # Solution: use a worklist. Each config is dequeued and expanded exactly once;
        #   newly generated valid configs are enqueued; only a naturally drained
        #   queue is a "true fixed point" (rule-closure fully expanded).
        #   capacity / time triggers are honest early-stops, never misreported as fixed points.
        # ============================================================
        from collections import deque
        worklist: deque = deque(self.egraph.get_all_configs())
        expansions = 0

        while worklist:
            if self._time_up(start, sat_cfg):
                self.stats.early_stop_reason = (
                    f"time_budget ({sat_cfg.time_budget_sec}s)")
                break
            if self.egraph.size >= sat_cfg.max_egraph_nodes:
                self.stats.early_stop_reason = "max_egraph_nodes"
                break

            cfg = worklist.popleft()
            expansions += 1

            # Step 1 + 2: exploration + implication → candidate variants
            variants: List[MerlinDesignConfig] = []
            if sat_cfg.enable_explorations:
                self.stats.total_rule_apply_attempts += 1
                v = self.rule_library.apply_explorations(
                    cfg, max_variants=sat_cfg.max_variants_per_rule)
                if v:
                    self.stats.total_rule_apply_success += 1
                    variants.extend(v)
            if sat_cfg.enable_implications:
                variants.extend(self.rule_library.apply_implications(cfg) or [])

            # Step 3: ds_config validation + dedup + enqueue new configs
            hit_cap = False
            for nc in variants:
                if self.egraph.size >= sat_cfg.max_egraph_nodes:
                    self.stats.early_stop_reason = "max_egraph_nodes"
                    hit_cap = True
                    break
                ok, _ = is_valid_assignment(self.ds, nc.to_point())
                if not ok:
                    self.stats.total_nodes_pruned += 1
                    continue
                if self.egraph.add(nc):
                    self.stats.total_nodes_added += 1
                    self._note_rule_apply(nc)
                    worklist.append(nc)
                    if (sat_cfg.verbose and sat_cfg.progress_every > 0
                            and self.egraph.size % sat_cfg.progress_every == 0):
                        logger.info(
                            f"  [progress] e-graph size = {self.egraph.size}")
            if hit_cap:
                break
        else:
            # while-else: queue drained naturally → true fixed point (rule-closure fully expanded)
            self.stats.early_stop_reason = "fixed_point (worklist drained)"

        self.stats.iterations = expansions

        # ---- Step 4: Equivalence (post-pass; the equivalence set is currently empty,
        #      hook reserved for P1 cost-aware congruence) ----
        if sat_cfg.enable_equivalences:
            for cfg in self.egraph.get_all_configs():
                norm = self.rule_library.apply_equivalences(cfg)
                if norm.config_hash() == cfg.config_hash():
                    continue
                ok, _ = is_valid_assignment(self.ds, norm.to_point())
                if ok and self.egraph.merge(cfg, norm):
                    self.stats.total_merges += 1

        self.stats.elapsed_seconds = time.time() - start
        self.stats.final_node_count = self.egraph.size

        if sat_cfg.verbose:
            logger.info(self.stats.summary())

        return self.egraph.get_all_configs()

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------
    def _capacity_full(
        self,
        sat_cfg: MerlinSaturationConfig,
        pending: int = 0,
    ) -> bool:
        return self.egraph.size + pending >= sat_cfg.max_egraph_nodes

    def _time_up(self, start: float, sat_cfg: MerlinSaturationConfig) -> bool:
        return (time.time() - start) >= sat_cfg.time_budget_sec

    def _note_rule_apply(self, config: MerlinDesignConfig) -> None:
        """Accumulate rule hit counts from config.metadata['last_rule'] (set by
        rewrite_rules when generating a new config).
        """
        rname = config.metadata.get('last_rule')
        if rname:
            self.stats.rule_apply_counts[rname] = (
                self.stats.rule_apply_counts.get(rname, 0) + 1
            )


# ===========================================================================
# Convenience API: run one kernel end-to-end
# ===========================================================================

def run_merlin_egraph_dse(
    kernel: str,
    ds_config_path: Optional[str] = None,
    sat_cfg: Optional[MerlinSaturationConfig] = None,
    rule_library: Optional[MerlinRuleLibraryProtocol] = None,
    harp_root: Optional[str] = None,
) -> Tuple[DSConfig, List[MerlinDesignConfig], MerlinEGraphStats]:
    """End-to-end: load ds_config → run EqSat → return (DSConfig, configs, stats).

    Args:
        kernel:           e.g. 'atax', 'mvt', 'gemver', ...
        ds_config_path:   explicit path; None → locate via the HARP repo directory convention
        sat_cfg:          MerlinSaturationConfig
        rule_library:     if None, build the default rule set via build_merlin_rule_library(ds)
        harp_root:        HARP repo root; None → scan upward to find it

    Returns:
        (ds, configs, stats)
    """
    if ds_config_path is None:
        ds_config_path = locate_ds_config(kernel, harp_root=harp_root)
    ds = load_ds_config(ds_config_path, benchmark_name=kernel)

    if rule_library is None:
        # lazy import: rewrite_rules.py is implemented in Step 2.2; avoid failing
        # at module load. If rules are not implemented yet, a clear error is raised at run time.
        from .rewrite_rules import build_merlin_rule_library  # type: ignore
        rule_library = build_merlin_rule_library(ds)

    engine = MerlinEqSatEngine(ds, rule_library=rule_library)
    configs = engine.run(initial_config=ds.default_config(), sat_cfg=sat_cfg)
    return ds, configs, engine.stats


# ===========================================================================
# Adaptive search — full enumeration when feasible (guaranteed coverage), otherwise EqSat saturation
# ===========================================================================

def adaptive_merlin_dse(
    kernel: str,
    ds_config_path: Optional[str] = None,
    rule_library: Optional[MerlinRuleLibraryProtocol] = None,
    harp_root: Optional[str] = None,
    enumerate_threshold: int = 2_000_000,
    sat_cfg: Optional[MerlinSaturationConfig] = None,
) -> Tuple[DSConfig, List[MerlinDesignConfig], str, MerlinEGraphStats]:
    """Adaptive candidate generation:

      valid space ≤ ``enumerate_threshold``  → full enumeration of ds_config (guaranteed to contain the optimum)
      valid space >  ``enumerate_threshold``  → EqSat saturation (coverage rules)

    Motivation (measured on an earlier development iteration): in enumerable spaces, blind saturation misses winners
    that enumeration covers easily (gemm-p 410k space: saturation missed, full
    enumeration hit in 6.4s). So a bounded probe decides the strategy first.

    Probe cost is bounded by ``enumerate_threshold``: enumeration stops at threshold+1;
    if not exceeded, this batch of configs is reused directly (no re-enumeration),
    otherwise it is discarded and saturation is used.

    Enumeration uses FORGE's own ds_config (public problem definition); saturation uses
    coverage rules; neither touches HARP results — the isolation boundary is only
    'rule learning sees only FORGE's own synthesis + oracle uses harp_gnn, not gt_lookup'.

    Returns:
        (ds, configs, mode, stats)   mode ∈ {'enumerate', 'saturate'}
    """
    from .ds_config_loader import enumerate_configs

    if ds_config_path is None:
        ds_config_path = locate_ds_config(kernel, harp_root=harp_root)
    ds = load_ds_config(ds_config_path, benchmark_name=kernel)

    # ---- bounded probe: enumerate up to threshold+1 ----
    probe: List[MerlinDesignConfig] = []
    overflow = False
    for cfg in enumerate_configs(ds, max_designs=enumerate_threshold + 1):
        probe.append(cfg)
        if len(probe) > enumerate_threshold:
            overflow = True
            break

    if not overflow:
        # enumerable → use the full enumeration directly (guaranteed coverage, reuse probe output, no re-enumeration)
        st = MerlinEGraphStats()
        st.iterations = 1
        st.total_nodes_added = len(probe)
        st.final_node_count = len(probe)
        st.early_stop_reason = "full_enumeration"
        return ds, probe, "enumerate", st

    # ---- too large → EqSat saturation (coverage rules) ----
    if rule_library is None:
        from .rewrite_rules import build_merlin_rule_library  # type: ignore
        rule_library = build_merlin_rule_library(ds, mode='coverage')
    engine = MerlinEqSatEngine(ds, rule_library=rule_library)
    configs = engine.run(initial_config=ds.default_config(), sat_cfg=sat_cfg)
    return ds, configs, "saturate", engine.stats


# ===========================================================================
# Cost-guided best-first saturation (HARP-GNN scores drive frontier expansion)
# ===========================================================================

def cost_guided_saturate(
    ds: DSConfig,
    rule_library: MerlinRuleLibraryProtocol,
    cost_oracle: Any,
    sat_cfg: Optional[MerlinSaturationConfig] = None,
    initial_config: Optional[MerlinDesignConfig] = None,
) -> Tuple[List[MerlinDesignConfig], MerlinEGraphStats]:
    """#3: cost-guided best-first saturation.

    Difference from the FIFO worklist: ``cost_oracle`` scores every new candidate and a
    **priority queue** (predicted cycles ascending) expands "promising" points first
    instead of blind breadth. Benefits:
      1. reaches deeper good designs within the same budget (e.g. the adi winner with selective full inner unroll);
      2. candidates carry prediction scores (metadata['pred_perf']) → top-K produced directly, less ranking pressure.

    cost_oracle: implements predict / predict_batch → CostPrediction (HARP-GNN).
    Isolation: the oracle is a shared surrogate; it does not touch HARP ground-truth results and is not used in rule learning.
    """
    import heapq
    import math as _math

    if sat_cfg is None:
        sat_cfg = MerlinSaturationConfig()
    if initial_config is None:
        initial_config = ds.default_config()

    eg = MerlinEGraph()
    stats = MerlinEGraphStats()
    start = time.time()

    ok, reason = is_valid_assignment(ds, initial_config.to_point())
    if not ok:
        raise RuntimeError(f"initial_config invalid under ds_config: {reason}")
    eg.add(initial_config)
    seed_pred = cost_oracle.predict(initial_config)
    initial_config.metadata['pred_perf'] = seed_pred.perf
    initial_config.metadata['pred_valid'] = seed_pred.valid
    stats.total_nodes_added = 1

    def _prio(p: float) -> float:
        # finite predicted cycles ascending first; inf/NaN sink to the bottom (expanded last)
        return p if _math.isfinite(p) else 1e30

    counter = 0
    heap = [(_prio(seed_pred.perf), counter, initial_config)]
    counter += 1
    expansions = 0

    while heap:
        if (time.time() - start) >= sat_cfg.time_budget_sec:
            stats.early_stop_reason = f"time_budget ({sat_cfg.time_budget_sec}s)"
            break
        if eg.size >= sat_cfg.max_egraph_nodes:
            stats.early_stop_reason = "max_egraph_nodes"
            break

        _, _, cfg = heapq.heappop(heap)
        expansions += 1

        # expand: exploration + implication
        variants: List[MerlinDesignConfig] = []
        if sat_cfg.enable_explorations:
            variants.extend(rule_library.apply_explorations(
                cfg, max_variants=sat_cfg.max_variants_per_rule) or [])
        if sat_cfg.enable_implications:
            variants.extend(rule_library.apply_implications(cfg) or [])

        # ds_config validation + dedup
        fresh: List[MerlinDesignConfig] = []
        for nc in variants:
            if eg.size >= sat_cfg.max_egraph_nodes:
                break
            okv, _ = is_valid_assignment(ds, nc.to_point())
            if not okv:
                stats.total_nodes_pruned += 1
                continue
            if eg.add(nc):
                fresh.append(nc)

        # batch scoring + push into the priority queue by predicted cycles
        if fresh:
            preds = cost_oracle.predict_batch(fresh)
            for nc, p in zip(fresh, preds):
                nc.metadata['pred_perf'] = p.perf
                nc.metadata['pred_valid'] = p.valid
                heapq.heappush(heap, (_prio(p.perf), counter, nc))
                counter += 1
                stats.total_nodes_added += 1
    else:
        stats.early_stop_reason = "heap_drained (fixed_point)"

    stats.iterations = expansions
    stats.elapsed_seconds = time.time() - start
    stats.final_node_count = eg.size
    return eg.get_all_configs(), stats


def locate_ds_config(
    kernel: str,
    harp_root: Optional[str] = None,
) -> str:
    """Locate ``<kernel>_ds_config.json`` via the HARP repo directory convention.

    Search path: ``<harp_root>/dse_database/{poly,machsuite}/config/<kernel>_ds_config.json``

    [FORGE-CoGNN] The controlled experiment requires that both arms search the SAME
    design space. Measured: the HARP and CoGNN ds_configs are **not identical**
    (5 of 20 kernels differ substantively, verified 2026-08-08):

        atax/mvt/gesummv/gemm-ncubed — the HARP version adds a total-parallelism upper-bound
            constraint (`x*__PARA__L0<=512` / `<=1024` / `x*__PARA__L1<1024`); the CoGNN version does not
        seidel-2d — the CoGNN version has one extra option 118 ([1,2,4,8,16,32,118] vs [1,2,4,8,16,32])

    So on these 5 kernels **CoGNN's space is larger**, and the extra region is exactly the
    deep-parallel combination area (FORGE's strength). Running Arm B on HARP's space would
    make the two arms search different things and invalidate the comparison.
    Hence ``FORGE_DS_ROOT`` points to the PARENT directory of CoGNN's dse_database and is tried first.
    """
    # Design spaces come from the released ECoGNNs-LLMMHs code, cloned as CoGNNs_LLMMH/ next to this
    #   repository (the same spaces for every method). FORGE_DS_ROOT overrides it.
    _DEFAULT_DS_ROOT = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))), "CoGNNs_LLMMH")
    ds_root = os.environ.get("FORGE_DS_ROOT") or os.path.normpath(_DEFAULT_DS_ROOT)
    if ds_root:
        for sub in ("poly", "machsuite"):
            cand = os.path.join(ds_root, "dse_database", sub, "config",
                                f"{kernel}_ds_config.json")
            if os.path.isfile(cand):
                return cand
        raise FileNotFoundError(
            f"{kernel}_ds_config.json not found under FORGE_DS_ROOT={ds_root}. "
            f"(When this variable is set there is no fallback to HARP — a silent fallback would make the two arms search different spaces)")
    if harp_root is None:
        harp_root = _guess_harp_root()
    for sub in ("poly", "machsuite"):
        cand = os.path.join(
            harp_root, "dse_database", sub, "config",
            f"{kernel}_ds_config.json",
        )
        if os.path.isfile(cand):
            return cand
    raise FileNotFoundError(
        f"ds_config.json not found for kernel={kernel}. "
        f"Searched: {harp_root}/dse_database/{{poly,machsuite}}/config/"
        f"{kernel}_ds_config.json"
    )


def _guess_harp_root() -> str:
    """Scan upward from this file's location for a directory containing ``HARP/``."""
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(8):
        cand = os.path.join(cur, "HARP")
        if os.path.isdir(cand):
            return cand
        cur = os.path.dirname(cur)
    return os.path.abspath(os.path.join(os.getcwd(), "HARP"))
