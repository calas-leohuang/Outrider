"""
ground_truth_db.py — Read the HARP real-synthesis database and provide ground-truth Pareto computation

Counterpart of ../egraph_pragma_vitis/golden_matcher.py (the Vitis version reads the Chariot golden CSV).

=== Data source ===

HARP used AutoDSE + Merlin Compiler + Vitis HLS real synthesis to obtain ~10k design points/kernel,
stored in klepto-serialized .db files (persisted Python dicts, *not* SQLite):

  HARP/dse_database/poly/databases/v21/atax_result_updated-0.db
  HARP/dse_database/machsuite/databases/v21/md_result_updated-0.db

Each record is an ``autodse.result.MerlinResult`` object containing:
  - ``point``    {slot_name: value} dict = the design's ds_config values
  - ``perf``     real cycles (lower-is-better)
  - ``valid``    whether synthesis succeeded
  - ``ret_code``  error code
  - ``res_util`` {'util-BRAM', 'util-DSP', 'util-LUT', 'util-FF', ...}
  - level prefix:
        ``lv1:`` — static constraint / resource prune (no HLS synthesis)
        ``lv2:`` — real HLS synthesis result

=== Uses ===

1. Provide the "Realized" mode for evaluate.py:
   - take the top-K config_hash produced by the rule-driven DSE -> look up the db -> real QoR
   - compute ADRS / Regret@K (both pred and realized)
2. Ground-truth Pareto for plotting / IGD
3. Verify the HARP exhaustive baseline (a HARP run should match the db)

=== Relation to ../HARP/harp_postprocess.py ===

This module wraps the ``load_gt_db`` / canonical key logic from ``../HARP/harp_postprocess.py``
(already verified at 100% hit rate on atax) into a reusable ``GroundTruthDB`` class.
"""

from __future__ import annotations

import glob
import os
import pickle
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, Iterator, List, Optional, Set, Tuple

from .pragma_dsl import MerlinDesignConfig


# ===========================================================================
# Single ground truth record
# ===========================================================================

@dataclass
class GTRecord:
    """One real-synthesis result (deserialized from .db)."""
    canonical_key: str
    point: Dict[str, Any]
    perf: float
    valid: bool
    ret_code: str = ""
    res_util: Dict[str, float] = field(default_factory=dict)
    level: str = "lv2"   # 'lv1' / 'lv2'

    def is_synthesizable(self) -> bool:
        return self.valid and self.perf > 0


# ===========================================================================
# Ground truth DB loading helpers (canonical key must match pragma_dsl)
# ===========================================================================

def _to_int_safe(v: Any) -> Any:
    """Tensor / numpy / float -> int (others unchanged)."""
    if hasattr(v, "item"):
        try:
            return int(v.item())
        except Exception:
            return v
    if isinstance(v, float):
        return int(v)
    return v


def canonical_key_from_point(point: Dict[str, Any]) -> str:
    """Generate a key isomorphic to ``MerlinDesignConfig.to_canonical_key()``.

    Used to hash a HARP ``result.point`` dict directly, without wrapping it into a config first.
    Format: ``<slot1>-<v1>.<slot2>-<v2>...`` (slot names in alphabetical order), ``''`` -> ``NA``.
    """
    items: List[str] = []
    for k in sorted(point.keys()):
        v = point[k]
        v = _to_int_safe(v) if not isinstance(v, str) else v
        if isinstance(v, str) and v == "":
            v_str = "NA"
        else:
            v_str = str(v)
        items.append(f"{k}-{v_str}")
    return ".".join(items)


# ===========================================================================
# Main class: GroundTruthDB
# ===========================================================================

class GroundTruthDB:
    """In-memory index of the HARP real-synthesis database.

    Usage::

        db = GroundTruthDB.load_for_kernel('atax', v_db='v21')
        rec = db.lookup(my_config)        # MerlinDesignConfig -> Optional[GTRecord]
        oracle = db.oracle_perf()         # best perf in the whole db
        topK = db.topk_designs(K=10)      # true GT top-K
    """

    def __init__(self,
                 records: Dict[str, GTRecord],
                 source_path: Optional[str] = None,
                 benchmark_name: Optional[str] = None):
        self.records: Dict[str, GTRecord] = records   # canonical_key -> record
        self.source_path = source_path
        self.benchmark_name = benchmark_name

        # caches
        self._sorted_valid: Optional[List[GTRecord]] = None

    # ------------------------------------------------------------------
    # Loading entry points
    # ------------------------------------------------------------------
    @classmethod
    def load(cls, db_path: str, benchmark_name: Optional[str] = None) -> "GroundTruthDB":
        """Load directly from a .db path."""
        # autodse.result.* classes must be importable to unpickle
        cls._ensure_harp_path_on_sys_path()

        with open(db_path, "rb") as f:
            raw = pickle.load(f)

        records: Dict[str, GTRecord] = {}
        for k_b, v_raw in raw.items():
            try:
                k_str = k_b.decode() if isinstance(k_b, bytes) else k_b
            except Exception:
                continue
            if not (k_str.startswith("lv1:") or k_str.startswith("lv2:")):
                continue
            try:
                v = pickle.loads(v_raw)
            except Exception:
                continue
            if isinstance(v, dict):
                continue   # metadata
            if not hasattr(v, "point"):
                continue

            point = dict(getattr(v, "point", {}) or {})
            ck = canonical_key_from_point(point)
            is_lv2 = k_str.startswith("lv2:")
            rec = GTRecord(
                canonical_key=ck,
                point=point,
                perf=float(getattr(v, "perf", 0.0) or 0.0),
                valid=bool(getattr(v, "valid", False)),
                ret_code=str(getattr(v, "ret_code", "")),
                res_util=dict(getattr(v, "res_util", {}) or {}),
                level="lv2" if is_lv2 else "lv1",
            )
            # prefer lv2 over lv1
            if ck not in records or (is_lv2 and records[ck].level == "lv1"):
                records[ck] = rec

        if benchmark_name is None:
            base = os.path.basename(db_path)
            benchmark_name = base.replace("_result_updated-0.db", "")

        return cls(records=records, source_path=db_path, benchmark_name=benchmark_name)

    @classmethod
    def load_for_kernel(cls, kernel: str, v_db: str = "v21",
                        harp_root: Optional[str] = None) -> "GroundTruthDB":
        """Locate the .db automatically following the HARP repo layout. poly first, then machsuite."""
        if harp_root is None:
            harp_root = cls._guess_harp_root()
        for sub in ("poly", "machsuite"):
            cand = os.path.join(harp_root, "dse_database", sub, "databases",
                                v_db, f"{kernel}_result_updated-0.db")
            if os.path.isfile(cand):
                return cls.load(cand, benchmark_name=kernel)
        raise FileNotFoundError(
            f"GT db not found for kernel={kernel}, v_db={v_db}. "
            f"Looked under {harp_root}/dse_database/{{poly,machsuite}}/databases/{v_db}/"
        )

    # ------------------------------------------------------------------
    # Query interface
    # ------------------------------------------------------------------
    def __len__(self) -> int:
        return len(self.records)

    def __contains__(self, key: Any) -> bool:
        if isinstance(key, str):
            return key in self.records
        if isinstance(key, MerlinDesignConfig):
            return key.to_canonical_key() in self.records
        return False

    def lookup(self, key: Any) -> Optional[GTRecord]:
        """Look up a record by ``MerlinDesignConfig`` / canonical key str / point dict."""
        if isinstance(key, MerlinDesignConfig):
            ck = key.to_canonical_key()
        elif isinstance(key, str):
            ck = key
        elif isinstance(key, dict):
            ck = canonical_key_from_point(key)
        else:
            raise TypeError(f"lookup: unsupported key type {type(key)!r}")
        return self.records.get(ck)

    def all_keys(self) -> Set[str]:
        return set(self.records.keys())

    def valid_records(self) -> List[GTRecord]:
        return [r for r in self.records.values() if r.is_synthesizable()]

    def sorted_valid(self) -> List[GTRecord]:
        """Cached sort by perf ASC (best first, lower-is-better)."""
        if self._sorted_valid is None:
            self._sorted_valid = sorted(
                self.valid_records(), key=lambda r: r.perf
            )
        return self._sorted_valid

    def oracle_perf(self) -> Optional[float]:
        sv = self.sorted_valid()
        return sv[0].perf if sv else None

    def topk_designs(self, k: int = 10) -> List[GTRecord]:
        return self.sorted_valid()[:k]

    def default_perf(self) -> Optional[float]:
        """Probe the real perf of the 'all-default' design (used as the speedup baseline).

        Merlin defaults: PIPELINE=off, PARALLEL=1, TILE=1.
        """
        candidates: List[str] = []
        for sep in ("off", "NA"):  # empty-pipe encodings of different versions
            point: Dict[str, Any] = {}
            slot_names = self._sample_slot_names()
            for n in slot_names:
                if n.startswith("__PIPE__"):
                    point[n] = sep
                else:
                    point[n] = 1
            candidates.append(canonical_key_from_point(point))
        for ck in candidates:
            r = self.records.get(ck)
            if r is not None and r.is_synthesizable():
                return r.perf
        return None

    def _sample_slot_names(self) -> List[str]:
        """Infer the set of slot names from one record."""
        if not self.records:
            return []
        any_rec = next(iter(self.records.values()))
        return list(any_rec.point.keys())

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def stats(self) -> Dict[str, Any]:
        sv = self.sorted_valid()
        return {
            "total_entries": len(self.records),
            "valid_count": len(sv),
            "invalid_count": len(self.records) - len(sv),
            "oracle_perf": sv[0].perf if sv else None,
            "median_perf": sv[len(sv) // 2].perf if sv else None,
            "worst_valid_perf": sv[-1].perf if sv else None,
            "default_perf": self.default_perf(),
        }

    def coverage_for_keys(self, keys: Iterable[str]) -> Dict[str, Any]:
        """Given an iterable of canonical keys, report how many hit GT."""
        keys = list(keys)
        in_db = sum(1 for k in keys if k in self.records)
        valid = sum(1 for k in keys
                    if k in self.records and self.records[k].is_synthesizable())
        return {
            "queried": len(keys),
            "in_gt_db": in_db,
            "valid_in_gt_db": valid,
            "miss": len(keys) - in_db,
        }

    # ------------------------------------------------------------------
    # Internal: make pickle.loads able to resolve autodse.result.MerlinResult
    # ------------------------------------------------------------------
    @staticmethod
    def _guess_harp_root() -> str:
        """Walk up from this file's location to find the directory containing ``HARP/``."""
        cur = os.path.dirname(os.path.abspath(__file__))
        for _ in range(8):
            cand = os.path.join(cur, "HARP")
            if os.path.isdir(cand):
                return cand
            cur = os.path.dirname(cur)
        # last resort: assume CWD
        return os.path.abspath(os.path.join(os.getcwd(), "HARP"))

    @staticmethod
    def _ensure_harp_path_on_sys_path() -> None:
        """Append HARP/dse_database to the end of sys.path.

        Note: HARP/src and HARP/dse_database each have their own utils.py with different
        contents; inserting dse_database at the front would shadow HARP/src/utils.py. Hence:
          - dse_database is only .append-ed (tail), used to deserialize autodse.result
          - HARP/src is managed by harp_inference_engine itself via insert(0, ...) when needed
        """
        harp_root = GroundTruthDB._guess_harp_root()
        p = os.path.join(harp_root, "dse_database")
        if os.path.isdir(p) and p not in sys.path:
            sys.path.append(p)


# ===========================================================================
# Convenience functions
# ===========================================================================

def load_gt(kernel: str, v_db: str = "v21") -> GroundTruthDB:
    """Shortcut: ``load_gt('atax')`` -> ``GroundTruthDB``."""
    return GroundTruthDB.load_for_kernel(kernel, v_db=v_db)
