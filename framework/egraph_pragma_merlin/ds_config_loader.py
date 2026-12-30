"""
ds_config_loader.py — parse the HARP / HLSyn ``<kernel>_ds_config.json``

Module specific to the Merlin pragma system; no Vitis counterpart (Vitis parses pragmas dynamically from .c).

=== ds_config.json structure ===

Each kernel (e.g. atax) has a ``<kernel>_ds_config.json`` defining:
  - the design-space knobs (Merlin placeholders): ``__PIPE__L0``, ``__PARA__L0``, ...
  - each knob's ``options`` (Python expression string, with constraints)
  - each knob's ``default``
  - explorer settings such as util / timeout

Example (excerpt of atax_ds_config.json):
::

  "__PARA__L0": {
      "default": 1,
      "ds_type": "PARALLEL",
      "options": "[x for x in [1,2,4,8,16,29,32,116] if x*__TILE__L0<=116]"
  }

=== Key challenge: inter-knob constraints ===

``options`` is a Python expression that references other knobs!
e.g. the value of ``__PARA__L0`` depends on the current value of ``__TILE__L0``.

→ knobs must be enumerated one by one in topological order to expand the real design space.

This file provides:
  - ``DSConfig``                — parsed ds_config object
  - ``PragmaSlotSpec``          — single knob definition
  - ``load_ds_config(path)``    — file loading
  - ``enumerate_design_space()``— strictly HARP's Cartesian product + constraints
  - ``eval_options(...)``       — safe expression eval
  - ``resource_budget(...)``    — get BRAM/DSP/LUT/FF max-util

=== Equivalence with HARP exhaustive enumerate ===

HARP uses its own ``ExhaustiveExplorer`` to enumerate; ours is an independent implementation
that must guarantee: the set of design point keys enumerated for atax is **identical** to the
``lv1+lv2`` key set in the HARP v21 db (difference ≤ boundary points caused by HARP's different
max-part-num strategies). This equivalence is verified by ``test_dse_space_validation.py``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Set, Tuple

from .pragma_dsl import (
    MerlinDesignConfig,
    MerlinPragmaSlot,
    MerlinPragmaType,
    parse_slot_type,
)


# ===========================================================================
# Slot spec / DSConfig dataclass
# ===========================================================================

@dataclass
class PragmaSlotSpec:
    """Complete definition of one knob."""
    name: str
    ptype: MerlinPragmaType
    default: Any
    options_expr: str           # raw Python expression string
    order_expr: Optional[str]   # for ordering candidate values (smaller = higher priority), optional

    def referenced_slots(self, all_slot_names: Iterable[str]) -> Set[str]:
        """Extract which other slots ``options_expr`` references.

        Straightforward: check which ``__XXX__YYY`` placeholders appear in the expression.
        """
        refs: Set[str] = set()
        for s in all_slot_names:
            if s == self.name:
                continue
            # word boundaries, so __PARA__L0 does not falsely match __PARA__L0_0
            if re.search(r"(?<![A-Za-z0-9_])" + re.escape(s) + r"(?![A-Za-z0-9_])",
                         self.options_expr):
                refs.add(s)
        return refs


@dataclass
class DSConfig:
    """Parsed ``<kernel>_ds_config.json``."""

    benchmark_name: str
    slots: Dict[str, PragmaSlotSpec] = field(default_factory=dict)

    # explorer / evaluator settings (copied directly from ds_config.json)
    max_part_num: int = 4
    util_budget: Dict[str, float] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)

    def slot_types(self) -> Dict[str, MerlinPragmaType]:
        return {n: s.ptype for n, s in self.slots.items()}

    def default_assignment(self) -> Dict[str, Any]:
        return {n: s.default for n, s in self.slots.items()}

    def default_config(self) -> MerlinDesignConfig:
        return MerlinDesignConfig.from_assignment(
            benchmark_name=self.benchmark_name,
            slot_specs=self.slot_types(),
            assignment=self.default_assignment(),
            metadata={"source": "default"},
        )

    def summary(self) -> str:
        lines = [f"=== DSConfig: {self.benchmark_name} ==="]
        lines.append(f"  slots: {len(self.slots)}")
        for n, s in sorted(self.slots.items()):
            lines.append(f"    {n}  type={s.ptype.value}  default={s.default!r}  "
                         f"opts={s.options_expr}")
        lines.append(f"  max-part-num: {self.max_part_num}")
        lines.append(f"  util budget : {self.util_budget}")
        return "\n".join(lines)


# ===========================================================================
# Load ds_config.json
# ===========================================================================

def load_ds_config(path: str, benchmark_name: Optional[str] = None) -> DSConfig:
    """Load ``<kernel>_ds_config.json`` → ``DSConfig``."""
    with open(path, "r") as f:
        raw = json.load(f)

    if benchmark_name is None:
        # infer from filename: atax_ds_config.json → atax
        import os
        base = os.path.basename(path)
        benchmark_name = base.replace("_ds_config.json", "")

    ds_def = raw.get("design-space.definition", {})
    slots: Dict[str, PragmaSlotSpec] = {}
    for slot_name, spec in ds_def.items():
        slots[slot_name] = PragmaSlotSpec(
            name=slot_name,
            ptype=parse_slot_type(slot_name, spec.get("ds_type", "")),
            default=spec.get("default"),
            options_expr=spec.get("options", "[]"),
            order_expr=spec.get("order"),
        )

    cfg = DSConfig(
        benchmark_name=benchmark_name,
        slots=slots,
        max_part_num=int(raw.get("design-space.max-part-num", 4)),
        util_budget={
            "BRAM": float(raw.get("evaluate.max-util.BRAM", 0.8)),
            "DSP":  float(raw.get("evaluate.max-util.DSP",  0.8)),
            "LUT":  float(raw.get("evaluate.max-util.LUT",  0.8)),
            "FF":   float(raw.get("evaluate.max-util.FF",   0.8)),
        },
        raw=raw,
    )
    return cfg


# ===========================================================================
# Safe eval: handle options/order expressions in ds_config.json
# ===========================================================================

# allowed safe builtins — HARP options expressions use only basic arithmetic + list comprehensions
_SAFE_BUILTINS = {
    "x": None,         # placeholder, bound by the list comprehension itself at eval time
    "True": True, "False": False, "None": None,
    "abs": abs, "min": min, "max": max, "len": len,
    "range": range, "sum": sum, "round": round,
    "int": int, "float": float, "str": str, "bool": bool,
}


def _substitute_slot_refs(expr: str, assignment: Dict[str, Any],
                          all_slot_names: Iterable[str]) -> str:
    """Replace every ``__XXX__YYY`` placeholder reference in expr with the literal repr.

    The replacement must not break **prefix overlaps** like ``__PARA__L0`` vs ``__PARA__L0_0``:
    → replace in descending order of slot_name length.
    """
    sorted_names = sorted(all_slot_names, key=len, reverse=True)
    for name in sorted_names:
        if name not in expr:
            continue
        if name not in assignment:
            # slot not fixed yet → leave it (eval will raise NameError, signalling a wrong topological order)
            continue
        v = assignment[name]
        # use a regex that respects word boundaries (we treat _ and alnum as part of identifier)
        pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])")
        expr = pat.sub(repr(v), expr)
    return expr


def eval_options(expr: str, assignment: Dict[str, Any],
                 all_slot_names: Iterable[str]) -> List[Any]:
    """Safely eval an ``options`` expression and return the candidate value list.

    Args:
        expr:  raw options expression (e.g. ``"[x for x in [1,2,4] if x*__TILE__L0<=8]"``)
        assignment:  other slots already fixed → their values
        all_slot_names: all valid slot names (used to recognize references)

    Returns:
        list of candidate values
    """
    sub = _substitute_slot_refs(expr, assignment, all_slot_names)
    try:
        # dict-form globals to restrict builtins (note: x in the list comprehension is bound by the comprehension itself, no pre-binding needed)
        result = eval(sub, {"__builtins__": _SAFE_BUILTINS}, {})
    except Exception as e:
        raise RuntimeError(
            f"eval_options failed.\n  raw expr: {expr}\n  substituted: {sub}\n  err: {e}"
        ) from e
    if not isinstance(result, list):
        result = list(result)
    return result


def eval_order_key(order_expr: Optional[str], value: Any) -> Any:
    """eval an ``order`` expression (e.g. ``'0 if x&(x-1)==0 else 1'``).

    Returns the sort key (smaller = higher priority, per HARP convention).
    """
    if not order_expr:
        return 0
    try:
        return eval(order_expr, {"__builtins__": _SAFE_BUILTINS}, {"x": value})
    except Exception:
        return 0


# ===========================================================================
# Topological sort: derive the enumerate order from inter-knob references
# ===========================================================================

def topo_sort_slots(ds: DSConfig) -> List[str]:
    """Return the enumerate order: referenced slots first, referencing slots after.

    Tie-break (no dependency): lower cardinality first (PIPELINE < TILING < PARALLEL).
    This way DFS enumeration spans multiple PIPELINE values early instead of being locked
    in one PIPE branch by PARA's 16 candidates — significantly speeds up early-stop GT hits.

    On circular references (never happens in HARP, but for robustness) fall back to cardinality + alphabetical order.
    """
    # cardinality priority: smaller = earlier
    _CARD_PRIO = {
        MerlinPragmaType.PIPELINE: 0,
        MerlinPragmaType.TILING:   1,
        MerlinPragmaType.PARALLEL: 2,
    }

    def slot_prio(name: str) -> Tuple[int, str]:
        return (_CARD_PRIO.get(ds.slots[name].ptype, 3), name)

    deps: Dict[str, Set[str]] = {}
    all_names = list(ds.slots.keys())
    for name, spec in ds.slots.items():
        deps[name] = spec.referenced_slots(all_names)

    visited: Set[str] = set()
    order: List[str] = []
    temp: Set[str] = set()

    def dfs(n: str) -> bool:
        if n in visited:
            return True
        if n in temp:
            return False  # cycle
        temp.add(n)
        for dep in sorted(deps[n], key=slot_prio):
            if not dfs(dep):
                return False
        temp.discard(n)
        visited.add(n)
        order.append(n)
        return True

    # outer iteration order: cardinality ascending, so PIPE finishes dfs and enters order first
    for n in sorted(all_names, key=slot_prio):
        if not dfs(n):
            return sorted(all_names, key=slot_prio)
    return order


# ===========================================================================
# Cartesian product + constrained enumeration
# ===========================================================================

def enumerate_design_space(
    ds: DSConfig,
    max_designs: Optional[int] = None,
    progress_cb: Optional[Callable[[int], None]] = None,
) -> Iterator[Dict[str, Any]]:
    """Generate all valid design point assignments (ds_config.json Cartesian product + constraints).

    Yields:
        ``{slot_name: value}`` dict, one dict per design point.

    Equivalent to HARP ``ExhaustiveExplorer.gen_options`` (confirmed by the validation script).
    """
    order = topo_sort_slots(ds)
    n_slots = len(order)

    count = 0
    assignment: Dict[str, Any] = {}

    def dfs(idx: int) -> Iterator[Dict[str, Any]]:
        nonlocal count
        if max_designs is not None and count >= max_designs:
            return
        if idx == n_slots:
            count += 1
            if progress_cb and count % 1000 == 0:
                progress_cb(count)
            yield dict(assignment)
            return
        slot_name = order[idx]
        spec = ds.slots[slot_name]
        try:
            opts = eval_options(spec.options_expr, assignment, ds.slots.keys())
        except RuntimeError:
            return
        # do not reorder opts: keep the original options list order, consistent with
        # HARP ExhaustiveExplorer.gen_options (e.g. PIPELINE order 'off' → '' → 'flatten').
        # spec.order_expr is only a priority hint for HARP's gradient explorer and is
        # unrelated to enumerate order.
        for v in opts:
            assignment[slot_name] = v
            yield from dfs(idx + 1)
            assignment.pop(slot_name, None)
            if max_designs is not None and count >= max_designs:
                return

    yield from dfs(0)


def enumerate_configs(
    ds: DSConfig,
    max_designs: Optional[int] = None,
) -> Iterator[MerlinDesignConfig]:
    """Same as ``enumerate_design_space``, but yields ``MerlinDesignConfig`` objects."""
    slot_types = ds.slot_types()
    for assign in enumerate_design_space(ds, max_designs=max_designs):
        yield MerlinDesignConfig.from_assignment(
            benchmark_name=ds.benchmark_name,
            slot_specs=slot_types,
            assignment=assign,
        )


def design_space_size(ds: DSConfig, hard_cap: Optional[int] = None) -> int:
    """Enumerate once and return the count.  (atax ≈ 1956)."""
    n = 0
    for _ in enumerate_design_space(ds, max_designs=hard_cap):
        n += 1
    return n


# ===========================================================================
# Reverse check: verify a given assignment satisfies all ds_config constraints
# ===========================================================================

def is_valid_assignment(ds: DSConfig, assignment: Dict[str, Any]) -> Tuple[bool, str]:
    """Check whether ``assignment`` lies inside the design space defined by ds_config.

    For each slot, eval its ``options`` (substituting the other values of assignment) and check
    assignment[slot] ∈ options.  Valid if all pass.

    Main use: reverse check — given a design point from the HARP GT db, check whether our
    enumerate algorithm **would enumerate it** (without actually enumerating everything). O(slot_count) time.

    Returns:
        (is_valid, reason).  ``reason`` names the first failing slot when invalid.
    """
    # every slot must have a value
    for name in ds.slots:
        if name not in assignment:
            return False, f"missing slot '{name}'"

    # for each slot, substitute the other slots' values into the options expression
    for name, spec in ds.slots.items():
        # temporarily remove the current slot to prevent self-reference during options eval (never happens, but for robustness)
        ctx = {k: v for k, v in assignment.items() if k != name}
        try:
            opts = eval_options(spec.options_expr, ctx, ds.slots.keys())
        except RuntimeError as e:
            return False, f"slot '{name}': options eval failed: {e}"
        v = assignment[name]
        if v not in opts:
            return False, (f"slot '{name}': value {v!r} not in valid options "
                           f"{opts} (under ctx {ctx})")
    return True, "OK"
