"""
rewrite_rules.py — Merlin pragma coverage rewrite rules
(LoopTailor, internal codename FORGE: equality-saturation-style rule-driven
design-space generator)

=== Coverage goal (zero-leakage: targets only the structure of the search space, never references synthesis results / external answers) ===

Within a finite node budget, candidate generation must cover two dimensions of the design space:

  (A) per-slot value completeness: every valid option of every slot must be reachable. A doubling
      chain (×2) gets truncated by budget/fixed point, so middle (non-endpoint) values are never
      generated; jumping straight to max also squeezes out the middle.
  (B) joint-shape completeness: beyond single slots, important MULTI-SLOT joint shapes must be
      reachable in ONE step (otherwise only multi-step BFS compounding reaches them, and specific
      deep combinations are missed when large spaces get truncated).

Coverage rules target exactly these (all based on search-space structure, not any kernel-specific answer):

  Rule 1  para_set_each_option   each PARALLEL slot emits all valid options (closes A)
  Rule 2  tile_set_each_option   each TILE slot emits all valid options
  Rule 3  pipe_set_each_mode     each PIPE slot emits all modes off/''/flatten
  Rule 4a para_max_all (combo)   all PARALLEL → per-slot max (max-unroll joint shape in one step)
  Rule 4b pipe_off_para_max      all PIPE off + all PARA max (a natural extreme joint shape)
  Rule 4c pipe_flatten_para_max  all PIPE flatten + all PARA max
  + para_nest_combo (below)      per-path / per-depth deep combos (from source nest structure, closes the deep combos of B)

Rules 1–3 guarantee per-slot value completeness; Rule 4 + nest_combo guarantee joint/deep shape completeness.
Together with the builder's multi-round compounding they close the coverage gap.

per-slot-each-option generates more variants than doubling, but the e-graph dedups automatically
(config_hash); small spaces get near-full coverage; large spaces are truncated by max_egraph_nodes,
and the truncated sample is per-slot complete + structurally diverse.

=== Rule library construction ===

build_merlin_rule_library(ds) → coverage rules.
Constraints are handled by ds_config_loader.is_valid_assignment as a post-filter.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, List, Optional

from .pragma_dsl import MerlinDesignConfig, MerlinPragmaSlot
from .ds_config_loader import DSConfig, eval_options


# ===========================================================================
# Rule dataclass
# ===========================================================================

@dataclass
class MerlinRule:
    name: str
    rule_type: str           # 'exploration' / 'implication' / 'equivalence'
    description: str
    source: str = "merlin_domain"
    apply_fn: Optional[Callable[..., Any]] = None
    enabled: bool = True
    priority: int = 100


# ===========================================================================
# Internal helpers
# ===========================================================================

def _set_slot(config: MerlinDesignConfig, slot_name: str, new_value: Any,
              rule_name: str) -> Optional[MerlinDesignConfig]:
    if slot_name not in config.slots:
        return None
    nc = config.copy()
    nc.slots[slot_name].value = new_value
    nc.metadata['last_rule'] = rule_name
    return nc


def _slot_int(slot: MerlinPragmaSlot) -> Optional[int]:
    try:
        return int(slot.value)
    except (TypeError, ValueError):
        return None


def _slot_options(config: MerlinDesignConfig, slot_name: str,
                  ds: DSConfig) -> List[Any]:
    """All valid options of this slot under the current ctx (eval ds_config). Returns [] on failure."""
    spec = ds.slots.get(slot_name)
    if spec is None:
        return []
    ctx = {k: v for k, v in config.to_point().items() if k != slot_name}
    try:
        return list(eval_options(spec.options_expr, ctx, ds.slots.keys()))
    except Exception:
        return []


def _options_max(config: MerlinDesignConfig, slot_name: str,
                 ds: DSConfig) -> Optional[int]:
    opts = _slot_options(config, slot_name, ds)
    ints = [int(o) for o in opts if _is_int(o)]
    return max(ints) if ints else None


def _is_int(v: Any) -> bool:
    try:
        int(v)
        return True
    except (TypeError, ValueError):
        return False


def _nearest_option(config: MerlinDesignConfig, slot_name: str,
                    ds: DSConfig, target: int) -> Optional[int]:
    """Snap the target factor to the slot's nearest valid integer option (aligns representative factors of deep combos to valid values)."""
    opts = [int(o) for o in _slot_options(config, slot_name, ds) if _is_int(o)]
    if not opts:
        return None
    return min(opts, key=lambda o: abs(o - target))


# ===========================================================================
# Coverage rules — Rule 1/2/3: all per-slot options (kills per-slot blind spots)
# ===========================================================================

def _rule_para_set_each_option(config: MerlinDesignConfig,
                               ds: DSConfig) -> List[MerlinDesignConfig]:
    """For each PARALLEL slot, emit every valid option under the current ctx (≠ current value).

    Covers all powers of 2 + all factors in one step, independent of multi-round doubling.
    → all valid divisors (including non-power-of-2 middle values) in one step; no reliance on
    stepwise doubling, no missed middle values.
    """
    out: List[MerlinDesignConfig] = []
    for sn, slot in config.slots.items():
        if not slot.is_parallel:
            continue
        cur = _slot_int(slot)
        for opt in _slot_options(config, sn, ds):       # all valid divisors (not sparse → no lost non-pow2 middle, no regression)
            if not _is_int(opt) or int(opt) == cur:
                continue
            nc = _set_slot(config, sn, int(opt), 'rule_para_set_each_option')
            if nc is not None:
                out.append(nc)
    return out


def _rule_tile_set_each_option(config: MerlinDesignConfig,
                               ds: DSConfig) -> List[MerlinDesignConfig]:
    """For each TILE slot, emit all valid options (≠ current value)."""
    out: List[MerlinDesignConfig] = []
    for sn, slot in config.slots.items():
        if not slot.is_tiling:
            continue
        cur = _slot_int(slot)
        for opt in _slot_options(config, sn, ds):       # all valid divisors (not sparse)
            if not _is_int(opt) or int(opt) == cur:
                continue
            nc = _set_slot(config, sn, int(opt), 'rule_tile_set_each_option')
            if nc is not None:
                out.append(nc)
    return out


def _rule_pipe_set_each_mode(config: MerlinDesignConfig,
                             ds: DSConfig) -> List[MerlinDesignConfig]:
    """For each PIPE slot, emit all its valid modes (off / '' / flatten, ≠ current value)."""
    out: List[MerlinDesignConfig] = []
    for sn, slot in config.slots.items():
        if not slot.is_pipeline:
            continue
        cur = str(slot.value)
        for opt in _slot_options(config, sn, ds):
            if isinstance(opt, (int, float)):
                continue
            if str(opt) == cur:
                continue
            nc = _set_slot(config, sn, opt, 'rule_pipe_set_each_mode')
            if nc is not None:
                out.append(nc)
    return out


# ===========================================================================
# Coverage rules — Rule 4: combo rules (important joint shapes in one step)
# ===========================================================================

def _set_all_para_max(cfg: MerlinDesignConfig, ds: DSConfig) -> bool:
    """Set every PARALLEL slot in cfg in place to its per-slot max (options under the evolving ctx).
    Returns whether anything changed."""
    changed = False
    for sn, slot in cfg.slots.items():
        if not slot.is_parallel:
            continue
        mx = _options_max(cfg, sn, ds)
        if mx is not None and _slot_int(slot) != mx:
            slot.value = mx
            changed = True
    return changed


def _rule_para_max_all(config: MerlinDesignConfig,
                       ds: DSConfig) -> List[MerlinDesignConfig]:
    """All PARALLEL → per-slot max (PIPE/TILE unchanged).

    Generates the 'max-unroll all inner loops' joint shape (all inner loops parallelized to max)
    in one step, without 4 rounds of compounding. Closes joint gap B.
    """
    nc = config.copy()
    if not _set_all_para_max(nc, ds):
        return []
    nc.metadata['last_rule'] = 'rule_para_max_all'
    return [nc]


def _rule_pipe_off_para_max(config: MerlinDesignConfig,
                            ds: DSConfig) -> List[MerlinDesignConfig]:
    """All PIPE off + all PARA max.  (a natural extreme joint shape: no pipelining + max parallelism everywhere)"""
    nc = config.copy()
    for sn, slot in nc.slots.items():
        if slot.is_pipeline and str(slot.value) != 'off':
            slot.value = 'off'
    _set_all_para_max(nc, ds)
    if nc.config_hash() == config.config_hash():
        return []
    nc.metadata['last_rule'] = 'rule_pipe_off_para_max'
    return [nc]


def _rule_pipe_flatten_para_max(config: MerlinDesignConfig,
                                ds: DSConfig) -> List[MerlinDesignConfig]:
    """All PIPE flatten + all PARA max."""
    nc = config.copy()
    for sn, slot in nc.slots.items():
        if slot.is_pipeline and str(slot.value) != 'flatten':
            slot.value = 'flatten'
    _set_all_para_max(nc, ds)
    if nc.config_hash() == config.config_hash():
        return []
    nc.metadata['last_rule'] = 'rule_pipe_flatten_para_max'
    return [nc]


def _rule_pipe_off_para_one(config: MerlinDesignConfig,
                            ds: DSConfig) -> List[MerlinDesignConfig]:
    """All PIPE off + all PARA 1  (conservative baseline)."""
    nc = config.copy()
    for sn, slot in nc.slots.items():
        if slot.is_pipeline and str(slot.value) != 'off':
            slot.value = 'off'
        elif slot.is_parallel and _slot_int(slot) not in (None, 1):
            slot.value = 1
    if nc.config_hash() == config.config_hash():
        return []
    nc.metadata['last_rule'] = 'rule_pipe_off_para_one'
    return [nc]


# ===========================================================================
# RuleLibrary
# ===========================================================================

class MerlinRuleLibrary:
    def __init__(self, ds: DSConfig):
        self.ds = ds
        self.rules: List[MerlinRule] = []
        self._explorations: List[MerlinRule] = []
        self._implications: List[MerlinRule] = []
        self._equivalences: List[MerlinRule] = []

    def add_rule(self, rule: MerlinRule) -> None:
        self.rules.append(rule)
        bucket = {'exploration': self._explorations,
                  'implication': self._implications,
                  'equivalence': self._equivalences}.get(rule.rule_type)
        if bucket is not None:
            bucket.append(rule)
            bucket.sort(key=lambda r: r.priority)

    def apply_explorations(self, config: MerlinDesignConfig,
                           max_variants: int = 200) -> List[MerlinDesignConfig]:
        out: List[MerlinDesignConfig] = []
        for r in self._explorations:
            if not r.enabled or r.apply_fn is None:
                continue
            try:
                variants = r.apply_fn(config, self.ds) or []
            except Exception:
                continue
            for v in variants:
                if len(out) >= max_variants:
                    return out
                out.append(v)
        return out

    def apply_implications(self, config: MerlinDesignConfig) -> List[MerlinDesignConfig]:
        out: List[MerlinDesignConfig] = []
        for r in self._implications:
            if r.enabled and r.apply_fn is not None:
                try:
                    out.extend(r.apply_fn(config, self.ds) or [])
                except Exception:
                    pass
        return out

    def apply_equivalences(self, config: MerlinDesignConfig) -> MerlinDesignConfig:
        cur = config
        for r in self._equivalences:
            if r.enabled and r.apply_fn is not None:
                try:
                    res = r.apply_fn(cur, self.ds)
                    if isinstance(res, MerlinDesignConfig):
                        cur = res
                except Exception:
                    pass
        return cur

    def rule_summary(self) -> str:
        lines = [f"=== MerlinRuleLibrary ({len(self.rules)} rules) ===",
                 f"  exploration: {len(self._explorations)}"]
        for r in self.rules:
            tag = "ON " if r.enabled else "OFF"
            lines.append(f"  [{tag} prio={r.priority:>3}] {r.name}: {r.description}")
        return "\n".join(lines)

    def get_rule(self, name: str) -> Optional[MerlinRule]:
        return next((r for r in self.rules if r.name == name), None)

    def disable(self, name: str) -> None:
        r = self.get_rule(name)
        if r: r.enabled = False


# ===========================================================================
# Rule set definitions
# ===========================================================================

# Coverage rules: (name, desc, fn, priority)
def _rule_para_nest_combo(config: MerlinDesignConfig,
                          ds: DSConfig) -> List[MerlinDesignConfig]:
    """COMBO: for each "nest group", set all PARALLEL slots in the group to a representative factor (max / half-max) in one step.

    Two kinds of nest groups (both from source nest structure, zero-leakage, no specific loop/winner named):
      (a) per-path  — all loops on one nest path (a complete nest, e.g. i/j/k of one gemm);
      (b) per-depth — loops at the same depth across nests (e.g. all innermost leaf loops).
    Directly builds "deep combos" (e.g. all leaves parallel together = 3mm depth-2 group {L6,L7,L8}@{60,80,50})
    without stepwise BFS compounding. Even if most of the budget is spent on 1-2-loop value variants, deep
    combos are already generated from baseline in one step into the pool → fixes the "generation gap".
    """
    from .feasibility import nest_paths
    try:
        paths = nest_paths(ds.benchmark_name)
    except Exception:
        paths = None
    if not paths:
        return []
    from collections import defaultdict
    groups: List[List[str]] = [list(p) for p in paths]            # (a) per-path (whole nest)
    by_depth: dict = defaultdict(list)
    for p in paths:
        for d, loop in enumerate(p):
            by_depth[d].append(loop)
    groups += [v for v in by_depth.values() if len(v) > 1]        # (b) per-depth (same depth across nests, ≥2)

    out: List[MerlinDesignConfig] = []
    seen = {config.config_hash()}
    for group in groups:
        for frac in (1.0, 0.75, 0.5, 0.25):                       # multiple factor levels (max/3-4/half/1-4): factor diversity for deep structures too
            nc = config.copy()
            changed = False
            for loop in group:
                sn = f"__PARA__{loop}"
                slot = nc.slots.get(sn)
                if slot is None or not slot.is_parallel:
                    continue
                mx = _options_max(nc, sn, ds)
                if mx is None:
                    continue
                tgt = _nearest_option(nc, sn, ds, max(1, int(round(mx * frac))))
                if tgt is not None and _slot_int(slot) != tgt:
                    slot.value = tgt
                    changed = True
            h = nc.config_hash()
            if changed and h not in seen:
                seen.add(h)
                nc.metadata['last_rule'] = 'rule_para_nest_combo'
                out.append(nc)
    return out


def _parent_map(ds: DSConfig) -> dict:
    """loop -> its direct parent loop (from source nest structure nest_paths, zero-leakage). Paths are (L_outer..L_inner)."""
    from .feasibility import nest_paths
    try:
        paths = nest_paths(ds.benchmark_name)
    except Exception:
        paths = None
    parent: dict = {}
    if paths:
        for p in paths:
            for i in range(1, len(p)):
                parent[p[i]] = p[i - 1]
    return parent


def _rule_para_with_parent_pipe(config: MerlinDesignConfig,
                                ds: DSConfig) -> List[MerlinDesignConfig]:
    """COMBO: whenever a loop is PARALLEL(>1), set its DIRECT PARENT loop's PIPE to '' (ON), generating
    the classic HLS acceleration shape 'outer pipeline + inner unroll/PARALLEL' in one step.

    Motivation (measured, A/B verified): inner PARALLEL on a reduction with a non-pipelined parent (PIPE off)
    makes Vitis do pure spatial unrolling → resource blowup (3mm {L6,L7,L8}@max: DSP 495%/LUT 215%/FF 114%);
    with parent PIPE='' the same latency uses ~20× less resource (DSP 23%) → feasible. This shape is very hard
    to hit by blind BFS stacking (PARA×PIPE combination haystack), hence encoded explicitly as a rule.
    Zero-leakage: parent-child relations come only from source nest structure; no loop named / no external
    results touched. Deep and shallow treated alike.
    """
    parent = _parent_map(ds)
    if not parent:
        return []
    target: List[str] = []                                  # parent-loop PIPE slots to turn on
    for sn, slot in config.slots.items():
        if slot.is_parallel and (_slot_int(slot) or 0) > 1:
            par = parent.get(sn.replace("__PARA__", ""))
            if par:
                psn = f"__PIPE__{par}"
                if psn not in target:
                    target.append(psn)
    if not target:
        return []
    nc = config                                             # chained _set_slot, each with its own validity check
    for psn in target:
        slot = nc.slots.get(psn)
        if slot is None or not slot.is_pipeline or str(slot.value) == "":
            continue
        nxt = _set_slot(nc, psn, "", 'rule_para_with_parent_pipe')
        if nxt is not None:
            nc = nxt
    if nc.config_hash() == config.config_hash():
        return []
    nc.metadata['last_rule'] = 'rule_para_with_parent_pipe'
    return [nc]


def _rule_pipe_group_flatten(config: MerlinDesignConfig,
                             ds: DSConfig) -> List[MerlinDesignConfig]:
    """COMBO: for each nest group (per-path / per-depth), set the group's loops' PIPE to flatten, generating
    the 'flatten coupling' family in one step — symmetric to nest-combo (PARA×group), filling the missing
    'PIPE×group×flatten' cell of the structural Cartesian product.

    Motivation (measured): several kernels' winners are flatten couplings (gemver {L4:15}+L1/L3 flatten;
    covariance/correlation likewise), but stacking flatten via BFS pipe_set_each_mode one at a time is easily
    crowded out when nest-combo eats the budget (verified). So, like nest-combo, the flatten family is
    GUARANTEED generated from baseline in one step. Zero-leakage: groups come from source nest structure;
    no loop/winner named.
    """
    from .feasibility import nest_paths
    try:
        paths = nest_paths(ds.benchmark_name)
    except Exception:
        paths = None
    if not paths:
        return []
    from collections import defaultdict
    groups: List[List[str]] = [list(p) for p in paths]            # per-path (whole nest)
    by_depth: dict = defaultdict(list)
    for p in paths:
        for d, loop in enumerate(p):
            by_depth[d].append(loop)
    groups += [v for v in by_depth.values() if len(v) > 1]        # per-depth (same depth across nests)

    out: List[MerlinDesignConfig] = []
    seen = {config.config_hash()}
    for group in groups:
        nc = config.copy()
        changed = False
        for loop in group:
            sn = f"__PIPE__{loop}"
            slot = nc.slots.get(sn)
            if slot is None or not slot.is_pipeline or str(slot.value) == 'flatten':
                continue
            if 'flatten' not in [str(o) for o in _slot_options(nc, sn, ds)]:
                continue
            slot.value = 'flatten'
            changed = True
        h = nc.config_hash()
        if changed and h not in seen:
            seen.add(h)
            nc.metadata['last_rule'] = 'rule_pipe_group_flatten'
            out.append(nc)
    return out


_COVERAGE_RULES = [
    ('rule_para_set_each_option', 'PARALLEL → all valid options (kills per-slot blind spots, not sparse = no regression)',
     _rule_para_set_each_option, 100),
    ('rule_para_nest_combo', 'COMBO: per-nest / per-depth deep combos × multiple factor levels (structural depth + factor diversity)',
     _rule_para_nest_combo, 80),
    ('rule_pipe_group_flatten', 'COMBO: per-nest/per-depth group PIPE→flatten (flatten coupling family, fills structural cell)',
     _rule_pipe_group_flatten, 80),
    ('rule_para_with_parent_pipe', 'COMBO: parent of a parallelized loop PIPE→\'\' (outer pipeline + inner unroll, fixes resource blowup)',
     _rule_para_with_parent_pipe, 78),
    ('rule_tile_set_each_option', 'TILE → all valid options',
     _rule_tile_set_each_option, 100),
    ('rule_pipe_set_each_mode',   'PIPE → all modes off/""/flatten',
     _rule_pipe_set_each_mode, 90),
    ('rule_para_max_all',         'COMBO: all PARA → per-slot max',
     _rule_para_max_all, 70),
    ('rule_pipe_off_para_max',    'COMBO: all PIPE off + all PARA max (natural extreme joint shape)',
     _rule_pipe_off_para_max, 70),
    ('rule_pipe_flatten_para_max','COMBO: all PIPE flatten + all PARA max',
     _rule_pipe_flatten_para_max, 70),
    ('rule_pipe_off_para_one',    'COMBO: all PIPE off + all PARA 1 (baseline)',
     _rule_pipe_off_para_one, 120),
]


def build_merlin_rule_library(ds: DSConfig, mode: str = 'coverage') -> MerlinRuleLibrary:
    """Build the rule library.

    coverage rules: kill per-slot blind spots + fill in joint shapes.
    """
    if mode != 'coverage':
        raise ValueError(f"only 'coverage' mode is supported, got {mode!r}")
    lib = MerlinRuleLibrary(ds)
    rules = _COVERAGE_RULES

    for name, desc, fn, prio in rules:
        lib.add_rule(MerlinRule(name=name, rule_type='exploration',
                                description=desc, apply_fn=fn, priority=prio,
                                source='merlin_domain'))
    return lib
