"""
pragma_dsl.py — Merlin Compiler pragma domain-specific language (DSL)

Base data-structure layer of LoopTailor (internal codename FORGE) for the Merlin pragma system.
Counterpart of ../egraph_pragma_vitis/pragma_dsl.py (Vitis HLS version).

=== Merlin pragma system ===

The Merlin Compiler (UCLA / Falcon Computing) HLS directive system, adopted by
HLSyn (NeurIPS'23) / AutoDSE (TODAES'22) / GNN-DSE (DAC'22) /
HARP (TCASAI'24) / AI4DSE / MPM-LLM4DSE and related works.

Merlin has 3 pragma directives:

  1. PIPELINE   — controls loop pipelining
        #pragma ACCEL PIPELINE auto{__PIPE__L0}
        options: 'off', '', 'flatten'
                  └─ '': enable (no flatten)
                  └─ 'flatten': enable + flatten

  2. PARALLEL   — controls loop unrolling (Vitis unroll factor)
        #pragma ACCEL PARALLEL FACTOR=auto{__PARA__L0}
        options: powers of 2 ∪ {loop bound}
                 e.g. [1,2,4,8,16,29,32,116] (atax)

  3. TILE       — controls loop tiling
        #pragma ACCEL TILE FACTOR=auto{__TILE__L0}
        options: factors of loop bound

Note: the Merlin Compiler derives array partition / reshape automatically, so this DSL
**does not need** the Vitis-side concepts ArrayPragma / PartitionStyle etc.

=== Placeholder convention in HARP / HLSyn ===

HARP encodes every knob as a placeholder in ds_config.json and kernel.c:

  __PIPE__<loop_label>      e.g. __PIPE__L0, __PIPE__L1
  __PARA__<loop_label>      e.g. __PARA__L0, __PARA__L0_0, __PARA__L0_1
  __TILE__<loop_label>      e.g. __TILE__L0

Suffixes _0, _1, _2 denote different sub-loops under the same outer loop.

=== Differences from the Vitis version ===

| Aspect      | Vitis (egraph_pragma_vitis)              | Merlin (this module)              |
|-------------|------------------------------------------|-----------------------------------|
| Loop pragma | LoopPragma(pipeline_ii, unroll_factor)   | MerlinPragmaSlot (PIPE/PARA/TILE) |
| Array pragma| ArrayPragma(partition, reshape)          | (automatic in Merlin)             |
| Identifier  | loop_id (semantic) + Array name          | __PIPE__L0 (placeholder, maps directly to .c) |
| Constraints | partition factor must divide array dim   | expression constraints like x*__TILE__L0<=N |

=== Key: canonical_key compatibility ===

``MerlinDesignConfig.to_canonical_key()`` in this DSL must match the key format of HARP's
ground truth db (``<kernel>_result_updated-0.db``) **exactly**:

  '__PARA__L0-1.__PARA__L0_0-124.__PARA__L0_1-124.__PIPE__L0-off.__TILE__L0-1'

i.e. ``<slot_name>-<value>`` joined in alphabetical order with ``.``, and ``''`` encoded as ``NA``.
This format was verified on atax in ../HARP/harp_postprocess.py to match the v21 db 100%.
"""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple


# ===========================================================================
# Enum types
# ===========================================================================

class MerlinPragmaType(Enum):
    """Merlin pragma ds_type (aligned with the ds_config.json field)."""
    PIPELINE = "PIPELINE"
    PARALLEL = "PARALLEL"
    TILING   = "TILING"   # ds_config.json writes TILING (not TILE)


class PipelineMode(Enum):
    """Merlin PIPELINE values."""
    OFF     = "off"        # no pipeline
    ENABLE  = ""           # pipeline without flatten (Merlin's empty-string convention)
    FLATTEN = "flatten"    # pipeline + flatten

    @classmethod
    def from_value(cls, v: Any) -> "PipelineMode":
        if isinstance(v, cls):
            return v
        if v == "off":
            return cls.OFF
        if v == "" or v is None:
            return cls.ENABLE
        if v == "flatten":
            return cls.FLATTEN
        raise ValueError(f"Unknown PIPELINE value: {v!r}")


# ===========================================================================
# Single pragma placeholder (slot)
# ===========================================================================

@dataclass
class MerlinPragmaSlot:
    """One Merlin pragma placeholder + its current value.

    Corresponds to one entry under design-space.definition in ds_config.json.

    Attributes:
        slot_name: HARP placeholder name, e.g. ``__PIPE__L0``, ``__PARA__L0_0``
        ptype: pragma type (PIPELINE / PARALLEL / TILING)
        value: current value
            - PIPELINE: str ('off' / '' / 'flatten')
            - PARALLEL / TILING: int (factor)
    """
    slot_name: str
    ptype: MerlinPragmaType
    value: Any

    @property
    def is_pipeline(self) -> bool:
        return self.ptype == MerlinPragmaType.PIPELINE

    @property
    def is_parallel(self) -> bool:
        return self.ptype == MerlinPragmaType.PARALLEL

    @property
    def is_tiling(self) -> bool:
        return self.ptype == MerlinPragmaType.TILING

    def value_for_key(self) -> str:
        """Canonical stringification, used for ground-truth DB key matching.

        Pipeline ENABLE value ``''`` → ``'NA'`` (consistent with the HARP db).
        Parallel/Tiling int → str(int).
        """
        if isinstance(self.value, str):
            return "NA" if self.value == "" else self.value
        if hasattr(self.value, "item"):  # torch tensor / numpy scalar
            try:
                return str(int(self.value.item()))
            except Exception:
                pass
        if isinstance(self.value, float):
            return str(int(self.value))
        return str(self.value)

    def to_pragma_string(self) -> Optional[str]:
        """Generate the corresponding ``#pragma ACCEL ...`` (to fill .c placeholders with real pragmas).

        e.g. PARALLEL FACTOR=8.  Returns None for PIPELINE off
        (Merlin encodes 'off' as no pragma or an explicit OFF, depending on ds_config default behavior).
        """
        if self.is_pipeline:
            mode = PipelineMode.from_value(self.value)
            if mode == PipelineMode.OFF:
                return "#pragma ACCEL PIPELINE OFF"
            if mode == PipelineMode.FLATTEN:
                return "#pragma ACCEL PIPELINE FLATTEN"
            return "#pragma ACCEL PIPELINE"
        if self.is_parallel:
            return f"#pragma ACCEL PARALLEL FACTOR={int(self.value)}"
        if self.is_tiling:
            return f"#pragma ACCEL TILE FACTOR={int(self.value)}"
        return None

    def summary(self) -> str:
        return f"{self.slot_name}={self.value_for_key()}"


# ===========================================================================
# Complete design config (core data structure)
# ===========================================================================

@dataclass
class MerlinDesignConfig:
    """A complete Merlin pragma design config = values of all placeholders in a kernel.

    Each e-node in the E-Graph corresponds to one ``MerlinDesignConfig``.
    The HARP-GNN cost oracle takes a config and outputs a QoR prediction.
    The ground-truth DB is queried via ``to_canonical_key()`` for real synthesis results.
    """

    benchmark_name: str = ""
    slots: Dict[str, MerlinPragmaSlot] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    # -------------------------------------------------------------------
    # construction helpers
    # -------------------------------------------------------------------
    @classmethod
    def from_assignment(
        cls,
        benchmark_name: str,
        slot_specs: Dict[str, MerlinPragmaType],
        assignment: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> "MerlinDesignConfig":
        """Construct from a ``{slot_name: type}`` spec + ``{slot_name: value}`` assignment dict.

        Args:
            slot_specs:  pragma type of each slot (from ds_config.json)
            assignment:  actual value of each slot
        """
        cfg = cls(benchmark_name=benchmark_name)
        for slot_name, ptype in slot_specs.items():
            if slot_name not in assignment:
                raise KeyError(
                    f"slot '{slot_name}' has spec but no assigned value"
                )
            cfg.slots[slot_name] = MerlinPragmaSlot(
                slot_name=slot_name, ptype=ptype, value=assignment[slot_name]
            )
        if metadata:
            cfg.metadata.update(metadata)
        return cfg

    # -------------------------------------------------------------------
    # deep copy
    # -------------------------------------------------------------------
    def copy(self) -> "MerlinDesignConfig":
        return deepcopy(self)

    # -------------------------------------------------------------------
    # Canonical key (100% compatible with the HARP ground-truth DB)
    # -------------------------------------------------------------------
    def to_canonical_key(self) -> str:
        """Generate a key identical to HARP's ``<kernel>_result_updated-0.db``.

        Format: ``<slot1>-<v1>.<slot2>-<v2>....`` (alphabetical by slot_name).
        Pipeline ``''`` is encoded as ``NA``.

        e.g.  ``__PARA__L0-1.__PARA__L0_0-124.__PIPE__L0-off.__TILE__L0-1``
        """
        items = []
        for slot_name in sorted(self.slots.keys()):
            slot = self.slots[slot_name]
            items.append(f"{slot_name}-{slot.value_for_key()}")
        return ".".join(items)

    def config_hash(self) -> str:
        """MD5 of canonical key — for E-Graph dedup."""
        return hashlib.md5(self.to_canonical_key().encode()).hexdigest()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MerlinDesignConfig):
            return False
        return self.to_canonical_key() == other.to_canonical_key()

    def __hash__(self) -> int:
        return hash(self.to_canonical_key())

    # -------------------------------------------------------------------
    # convert to a HARP-style point dict (input for HARP-GNN)
    # -------------------------------------------------------------------
    def to_point(self) -> Dict[str, Any]:
        """Return a ``{slot_name: value}`` dict, isomorphic to HARP's internal ``result.point``.

        HARP-GNN inference needs this point dict to build graph features.
        """
        out: Dict[str, Any] = {}
        for slot_name, slot in self.slots.items():
            v = slot.value
            if hasattr(v, "item"):
                try:
                    v = int(v.item())
                except Exception:
                    pass
            out[slot_name] = v
        return out

    # -------------------------------------------------------------------
    # serialization
    # -------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        return {
            "benchmark_name": self.benchmark_name,
            "slots": {
                name: {
                    "slot_name": s.slot_name,
                    "ptype": s.ptype.value,
                    "value": s.value,
                }
                for name, s in self.slots.items()
            },
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "MerlinDesignConfig":
        cfg = cls(benchmark_name=d.get("benchmark_name", ""))
        for name, sd in d.get("slots", {}).items():
            cfg.slots[name] = MerlinPragmaSlot(
                slot_name=sd["slot_name"],
                ptype=MerlinPragmaType(sd["ptype"]),
                value=sd["value"],
            )
        cfg.metadata = dict(d.get("metadata", {}))
        return cfg

    def save_json(self, filepath: str) -> None:
        with open(filepath, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load_json(cls, filepath: str) -> "MerlinDesignConfig":
        with open(filepath, "r") as f:
            return cls.from_dict(json.load(f))

    # -------------------------------------------------------------------
    # human-readable output
    # -------------------------------------------------------------------
    def summary(self) -> str:
        lines = [f"=== MerlinDesignConfig: {self.benchmark_name} ==="]
        lines.append(f"  Hash: {self.config_hash()[:12]}...")
        lines.append(f"  Key:  {self.to_canonical_key()}")
        lines.append(f"  Slots ({len(self.slots)}):")
        # display grouped by type
        for ptype in (MerlinPragmaType.PIPELINE,
                      MerlinPragmaType.PARALLEL,
                      MerlinPragmaType.TILING):
            ss = [s for s in self.slots.values() if s.ptype == ptype]
            if not ss:
                continue
            lines.append(f"    [{ptype.value}]")
            for s in sorted(ss, key=lambda x: x.slot_name):
                lines.append(f"      {s.summary()}")
        if self.metadata:
            lines.append(f"  Metadata: {self.metadata}")
        return "\n".join(lines)

    def __repr__(self) -> str:
        n = len(self.slots)
        return (f"MerlinDesignConfig(benchmark='{self.benchmark_name}', "
                f"slots={n}, hash={self.config_hash()[:8]})")


# ===========================================================================
# Slot type parsing helper (from the ds_config.json ds_type string)
# ===========================================================================

def parse_slot_type(name: str, ds_type: str) -> MerlinPragmaType:
    """Map the ds_config.json ``ds_type`` string to the enum.

    ds_config.json writes ``"ds_type": "PARALLEL"`` etc. Some older versions may
    write TILE as TILING/TILE; both are accepted here.
    """
    s = ds_type.strip().upper()
    if s in ("PIPELINE", "PIPE"):
        return MerlinPragmaType.PIPELINE
    if s in ("PARALLEL", "PARA"):
        return MerlinPragmaType.PARALLEL
    if s in ("TILING", "TILE"):
        return MerlinPragmaType.TILING
    raise ValueError(f"Unknown ds_type {ds_type!r} for slot {name!r}")


# ===========================================================================
# Convenience: build a MerlinDesignConfig back from a HARP ground-truth point dict
# ===========================================================================

def merlin_config_from_point(
    benchmark_name: str,
    point: Dict[str, Any],
    slot_specs: Dict[str, MerlinPragmaType],
) -> MerlinDesignConfig:
    """Build a config from a HARP ``result.point`` (e.g. read from a .pickle or the GT db).

    Useful for converting HARP DSE outputs into FORGE's data model.
    """
    return MerlinDesignConfig.from_assignment(
        benchmark_name=benchmark_name,
        slot_specs=slot_specs,
        assignment=point,
        metadata={"source": "from_point"},
    )
