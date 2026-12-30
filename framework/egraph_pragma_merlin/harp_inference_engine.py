"""harp_inference_engine.py — Thin wrapper that reuses the HARP v21 GNN for inference.

Called by HARPGNNOracle. Not exposed to users; users only see harp_cost_oracle.

=== Design notes ===

HARP's src/dse.py / data.py / model.py have many import-time side effects:
  - ``FLAGS = parser.parse_args()`` at the end of config.py parses the current sys.argv,
    so our CLI arguments (--kernel atax --oracle harp_gnn) make argparse fail
  - ``saver = Saver()`` at the end of saver.py creates a logdir + uses tensorboardX
  - dse / data / model all do ``from saver import saver``, triggering the side effects above

Mitigation:
  1. Before importing any HARP module, reset sys.argv to ``[program_name]``
     (so argparse uses all default values)
  2. Inject a stub 'saver' module into sys.modules to take over ``from saver import saver``
     -- avoids the tensorboardX / logdir side effects
  3. The saver stub makes the GNNModel/Explorer ``shutil.copy`` calls a safe no-op

=== Interface ===

::

    eng = HARPInferenceEngine.get_instance(harp_root='/path/to/HARP', device='cpu')
    results = eng.predict_for_kernel('atax', design_points=[
        {'__PIPE__L0': 'flatten', '__PARA__L0': 32, '__TILE__L0': 1, ...},
        ...
    ])

    # results: List[dict] with keys:
    #   'point':     the original design point dict
    #   'perf_raw':  GNN output y (speedup-log2 space, higher=better)
    #   'cycles':    decoded cycle count (lower=better)
    #   'utils':     {'BRAM':0.12, 'DSP':0.34, 'LUT':0.18, 'FF':0.22}
    #   'valid':     bool (within the 80% util budget)

=== Cycles decoding ===

HARP trains with speedup-log2 normalization:
    y = (1/2) * log2(N / cycles)        N = FLAGS.normalizer = 1e7

Inverse:
    cycles = N / 2^(2y)

Note: larger y -> fewer cycles -> better design (consistent with HARP REF=min in update_best).
"""
from __future__ import annotations

import os
import sys
import threading
import types
from os.path import abspath, basename, dirname, isdir, isfile, join
from typing import Any, Dict, List, Optional


# ===========================================================================
# Global state (initialized once)
# ===========================================================================

_GLOBAL_LOCK = threading.Lock()
_INIT_DONE = False
_HARP_MOD: Dict[str, Any] = {}   # cache of imported HARP modules/objects


def _find_harp_root(start: Optional[str] = None) -> Optional[str]:
    """Walk up from the current file to find the HARP/ directory."""
    cur = start or dirname(abspath(__file__))
    for _ in range(10):
        cand = join(cur, "HARP")
        if isdir(cand) and isfile(join(cand, "src", "config.py")):
            return cand
        parent = dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _install_saver_stub(logdir: str) -> None:
    """Inject a stub 'saver' into sys.modules before importing HARP modules.

    Avoids the ``saver = Saver()`` side effect at the end of ``saver.py`` (logdir + tensorboardX).
    """
    if "saver" in sys.modules:
        # already injected or imported, do not repeat
        return
    os.makedirs(logdir, exist_ok=True)

    class _StubSaver:
        def __init__(self, logdir: str) -> None:
            self.logdir = logdir

        def info(self, *a, **kw): pass
        def error(self, *a, **kw): pass
        def warning(self, *a, **kw): pass
        def debug(self, *a, **kw): pass
        def log_info(self, *a, **kw): pass
        def log_model_architecture(self, *a, **kw): pass
        def log_list_of_lists_to_csv(self, *a, **kw): pass
        def get_log_dir(self): return self.logdir
        def close(self): pass

    stub_mod = types.ModuleType("saver")
    stub_mod.Saver = _StubSaver           # type: ignore[attr-defined]
    stub_mod.saver = _StubSaver(logdir)   # type: ignore[attr-defined]
    sys.modules["saver"] = stub_mod


def _setup_harp_imports(
    harp_root: str,
    device: str = "cpu",
    cuda_to_cpu: bool = True,
) -> None:
    """Idempotent global initialization. Afterwards _HARP_MOD holds all needed references."""
    global _INIT_DONE

    if _INIT_DONE:
        return

    src_dir = join(harp_root, "src")
    if not isdir(src_dir):
        raise FileNotFoundError(f"HARP src not found: {src_dir}")
    # Note: HARP/dse_database/ also has a utils.py of the same name, which shadows HARP/src/utils.py.
    # So first make sure HARP/src has top priority (insert(0)), and evict same-named modules
    # already cached in sys.modules that may come from dse_database/, so the import does not
    # resolve to the wrong version.
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    elif sys.path[0] != src_dir:
        # already on the path but not first -- move it to the front
        sys.path.remove(src_dir)
        sys.path.insert(0, src_dir)

    # Defensive evict: if 'utils' / 'config' are already cached from a same-named module under
    # another path, force our import to re-resolve from src_dir
    for mod_name in ("utils", "config", "model", "data", "result"):
        if mod_name in sys.modules:
            mod = sys.modules[mod_name]
            mod_file = getattr(mod, "__file__", "") or ""
            if mod_file and not mod_file.startswith(src_dir):
                sys.modules.pop(mod_name, None)

    log_dir = join(harp_root, "src", "logs", "_pragma_graph_oracle")
    _install_saver_stub(log_dir)

    saved_argv = sys.argv[:]
    sys.argv = [saved_argv[0] if saved_argv else "harp_oracle"]
    try:
        if cuda_to_cpu and device == "cpu":
            try:
                import torch.serialization as _ts
                _orig_dr = _ts.default_restore_location

                def _force_cpu(storage, loc):
                    if isinstance(loc, str) and loc.startswith("cuda"):
                        return _orig_dr(storage, "cpu")
                    return _orig_dr(storage, loc)

                _ts.default_restore_location = _force_cpu
            except Exception:
                pass

        import config as _cfg                               # type: ignore
        from config import FLAGS as _flags                  # type: ignore
        _flags.device = device
        _HARP_MOD["config"] = _cfg
        _HARP_MOD["FLAGS"] = _flags

        from utils import load as _utils_load               # type: ignore
        _HARP_MOD["load"] = _utils_load

        from data import (                                  # type: ignore
            _encode_X_dict, _encode_X_torch,
            _encode_edge_dict, _encode_edge_torch,
            create_edge_index as _create_edge_index,
        )
        _HARP_MOD["_encode_X_dict"] = _encode_X_dict
        _HARP_MOD["_encode_X_torch"] = _encode_X_torch
        _HARP_MOD["_encode_edge_dict"] = _encode_edge_dict
        _HARP_MOD["_encode_edge_torch"] = _encode_edge_torch
        _HARP_MOD["create_edge_index"] = _create_edge_index

        from model import Net                               # type: ignore
        _HARP_MOD["Net"] = Net

    finally:
        sys.argv = saved_argv

    _INIT_DONE = True


# ===========================================================================
# Inference engine
# ===========================================================================

class HARPInferenceEngine:
    """Inference-only wrapper around the HARP v21 Net. Process-level singleton.

    Usage::

        eng = HARPInferenceEngine.get_instance(harp_root='/path/to/HARP')
        results = eng.predict_for_kernel('atax', [
            {'__PIPE__L0': 'flatten', '__PARA__L0': 32, ...},
        ])
    """

    _instance: Optional["HARPInferenceEngine"] = None

    @classmethod
    def get_instance(
        cls,
        harp_root: Optional[str] = None,
        v_db: str = "v21",
        device: str = "cpu",
    ) -> "HARPInferenceEngine":
        if cls._instance is not None:
            return cls._instance
        with _GLOBAL_LOCK:
            if cls._instance is None:
                root = harp_root or _find_harp_root() or os.environ.get("HARP_ROOT", "")
                if not root or not isdir(root):
                    raise FileNotFoundError(
                        f"HARP root not found (tried {root!r}); pass harp_root="
                        f" or set HARP_ROOT env var"
                    )
                cls._instance = cls(harp_root=root, v_db=v_db, device=device)
        return cls._instance

    def __init__(
        self,
        harp_root: str,
        v_db: str = "v21",
        device: str = "cpu",
    ) -> None:
        if not isdir(harp_root):
            raise FileNotFoundError(f"HARP root invalid: {harp_root!r}")
        self.harp_root = harp_root
        self.v_db = v_db
        self.device = device

        _setup_harp_imports(harp_root, device=device)
        self._FLAGS = _HARP_MOD["FLAGS"]

        load = _HARP_MOD["load"]
        Net = _HARP_MOD["Net"]

        encoder_path = self._FLAGS.encoder_path
        self.encoder = load(encoder_path, print_msg=False)
        self._enc = {
            k: self.encoder[k]
            for k in (
                "enc_ntype", "enc_ptype", "enc_itype",
                "enc_ftype", "enc_btype",
                "enc_ftype_edge", "enc_ptype_edge",
            )
        }

        pragma_dim_path = join(dirname(encoder_path), f"{v_db}_pragma_dim")
        try:
            self.pragma_dim = load(pragma_dim_path, print_msg=False)
        except Exception:
            self.pragma_dim = None

        import torch  # noqa
        model_path = self._FLAGS.model_path
        if isinstance(model_path, list):
            model_path = model_path[0]
        self.model_path = model_path

        net = Net(
            in_channels=self._FLAGS.num_features,
            edge_dim=self._FLAGS.edge_dim,
            init_pragma_dict=self.pragma_dim,
            task="regression",
            num_layers=self._FLAGS.num_layers,
            D=self._FLAGS.D,
            target=self._FLAGS.target,
        ).to(device)
        sd = torch.load(model_path, map_location="cpu")
        net.load_state_dict(sd)
        net.eval()
        self.net = net

        self._graph_cache: Dict[str, Any] = {}
        self._edge_cache: Dict[str, Any] = {}

    # -----------------------------------------------------------------
    # Graph cache
    # -----------------------------------------------------------------
    # Some kernels' GEXF files use alias names (same naming as in HARP's ds_config).
    # E.g. 'stencil' (machsuite) corresponds to 'stencil_stencil2d_processed_result.gexf'.
    _GEXF_ALIASES: Dict[str, List[str]] = {
        "stencil": ["stencil_stencil2d", "stencil"],
    }

    def _gexf_path_for_kernel(self, kernel: str) -> str:
        sub_for = "extended-pseudo-block-connected-hierarchy"
        # candidate names: itself + aliases
        candidates = [kernel] + [
            n for n in self._GEXF_ALIASES.get(kernel, []) if n != kernel
        ]
        tried: List[str] = []
        for sub in ("poly", "machsuite"):
            d = join(self.harp_root, "dse_database", "generated_graphs",
                     sub, "processed", sub_for)
            for name in candidates:
                cand = join(d, f"{name}_processed_result.gexf")
                tried.append(cand)
                if isfile(cand):
                    return cand
        raise FileNotFoundError(
            f"GEXF for kernel {kernel!r} not found. Tried:\n  "
            + "\n  ".join(tried)
        )

    def _load_kernel_graph(self, kernel: str):
        if kernel in self._graph_cache:
            return self._graph_cache[kernel]
        import networkx as nx
        gpath = self._gexf_path_for_kernel(kernel)
        g = nx.read_gexf(gpath)
        self._graph_cache[kernel] = g
        return g

    def _get_edge_features(self, kernel: str, g) -> Dict[str, Any]:
        if kernel in self._edge_cache:
            return self._edge_cache[kernel]
        _encode_edge_dict = _HARP_MOD["_encode_edge_dict"]
        _encode_edge_torch = _HARP_MOD["_encode_edge_torch"]
        create_edge_index = _HARP_MOD["create_edge_index"]
        edge_dict = _encode_edge_dict(g)
        edge_attr = _encode_edge_torch(
            edge_dict,
            self._enc["enc_ftype_edge"],
            self._enc["enc_ptype_edge"],
        )
        edge_index = create_edge_index(g)
        self._edge_cache[kernel] = {
            "edge_index": edge_index,
            "edge_attr": edge_attr,
        }
        return self._edge_cache[kernel]

    # -----------------------------------------------------------------
    # Pragma int encoding (aligned with HARP/src/dse.py:Explorer.get_pragmas)
    # -----------------------------------------------------------------
    @staticmethod
    def _get_pragmas_for_point(point: Dict[str, Any]) -> List[int]:
        pragmas: List[int] = []
        for _, value in sorted(point.items()):
            if isinstance(value, str):
                lv = value.lower()
                if lv == "flatten":
                    value = 100
                elif lv == "off":
                    value = 1
                elif lv == "":
                    value = 50
                else:
                    raise ValueError(f"unknown pragma str: {value!r}")
            elif isinstance(value, bool):
                value = int(value)
            elif isinstance(value, int):
                pass
            elif hasattr(value, "item"):
                value = int(value.item())
            elif isinstance(value, float):
                value = int(value)
            else:
                raise ValueError(
                    f"unknown pragma value type: {type(value).__name__}"
                )
            pragmas.append(value)
        return pragmas

    # -----------------------------------------------------------------
    # Single point -> torch_geometric Data
    # -----------------------------------------------------------------
    def _build_data(self, kernel: str, point: Dict[str, Any]):
        import numpy as np
        import torch
        from torch_geometric.data import Data
        _encode_X_dict = _HARP_MOD["_encode_X_dict"]
        _encode_X_torch = _HARP_MOD["_encode_X_torch"]

        g = self._load_kernel_graph(kernel)
        node_dict = _encode_X_dict(g, point=point)
        X = _encode_X_torch(
            node_dict,
            self._enc["enc_ntype"], self._enc["enc_ptype"],
            self._enc["enc_itype"], self._enc["enc_ftype"],
            self._enc["enc_btype"],
        )
        ef = self._get_edge_features(kernel, g)
        edge_index = ef["edge_index"]
        edge_attr = ef["edge_attr"]

        pragmas = self._get_pragmas_for_point(point)
        if getattr(self._FLAGS, "separate_T", False) and self.pragma_dim is not None:
            max_len = None
            for _gname, lp in self.pragma_dim.items():
                try:
                    max_len = lp[1]
                    break
                except Exception:
                    continue
            if max_len is not None and len(pragmas) < max_len:
                pragmas = list(pragmas) + [0] * (max_len - len(pragmas))
        pragmas_t = torch.FloatTensor(np.array([pragmas]))

        data = Data(
            x=X,
            edge_index=edge_index,
            edge_attr=edge_attr,
            point=point,
            X_contextnids=node_dict["X_contextnids"],
            X_pragmanids=node_dict["X_pragmanids"],
            X_pragmascopenids=node_dict["X_pragmascopenids"],
            X_pseudonids=node_dict["X_pseudonids"],
            X_icmpnids=node_dict["X_icmpnids"],
            X_pragma_per_node=node_dict["X_pragma_per_node"],
            pragmas=pragmas_t,
            perf=0.0, actual_perf=0.0, quality=0.0,
            util_BRAM=0.0, util_DSP=0.0, util_LUT=0.0, util_FF=0.0,
            total_BRAM=0.0, total_DSP=0.0, total_LUT=0.0, total_FF=0.0,
        )
        return data

    # -----------------------------------------------------------------
    # Batch inference
    # -----------------------------------------------------------------
    def predict_for_kernel(
        self,
        kernel: str,
        points: List[Dict[str, Any]],
        batch_size: int = 32,
        util_budget: Optional[Dict[str, float]] = None,
    ) -> List[Dict[str, Any]]:
        """Run GNN inference on multiple design points of one kernel.

        Args:
            kernel:    e.g. 'atax', 'nw'
            points:    list of HARP-style DesignPoint dict
            batch_size:  GNN batch size
            util_budget: resource utilization cap (default 80%); used for the valid flag

        Returns:
            list of dict with keys:
              - point:     the original input dict (echoed)
              - perf_raw:  GNN output perf (speedup-log2 space)
              - cycles:    decoded cycle count (lower=better), inf if perf=0
              - utils:     {'BRAM','DSP','LUT','FF': float ratio}
              - valid:     all utils within budget
        """
        if not points:
            return []

        import torch
        from torch_geometric.data import DataLoader

        if util_budget is None:
            util_budget = {"BRAM": 0.80, "DSP": 0.80, "LUT": 0.80, "FF": 0.80}

        data_list = [self._build_data(kernel, p) for p in points]
        loader = DataLoader(data_list, batch_size=batch_size)

        target_list = self._FLAGS.target
        if not isinstance(target_list, list):
            target_list = [target_list]
        normalizer = float(getattr(self._FLAGS, "normalizer", 1e7))

        results: List[Dict[str, Any]] = []
        with torch.no_grad():
            for batch in loader:
                batch = batch.to(self.device)
                out_dict, _, _, _ = self.net(batch)
                bsz = out_dict["perf"].size(0)
                for i in range(bsz):
                    point_i = batch[i].point if hasattr(batch[i], "point") else None
                    rec: Dict[str, Any] = {
                        "point": dict(point_i) if isinstance(point_i, dict) else point_i,
                    }
                    utils: Dict[str, float] = {}
                    for tname in target_list:
                        v = float(out_dict[tname][i].item())
                        if tname == "perf":
                            rec["perf_raw"] = v
                            try:
                                rec["cycles"] = normalizer / (2.0 ** (2.0 * v))
                            except (OverflowError, ZeroDivisionError):
                                rec["cycles"] = float("inf")
                        elif tname.startswith("util-"):
                            utils[tname[len("util-"):]] = v
                    rec["utils"] = utils
                    rec["valid"] = all(
                        utils.get(k, 0.0) < util_budget.get(k, 1.0)
                        for k in util_budget
                    )
                    results.append(rec)
        return results

    # -----------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------
    def info(self) -> Dict[str, Any]:
        return {
            "harp_root": self.harp_root,
            "v_db": self.v_db,
            "device": self.device,
            "model_path": self.model_path,
            "encoder_path": self._FLAGS.encoder_path,
            "num_features": self._FLAGS.num_features,
            "edge_dim": self._FLAGS.edge_dim,
            "num_layers": self._FLAGS.num_layers,
            "D": self._FLAGS.D,
            "target": self._FLAGS.target,
            "norm_method": getattr(self._FLAGS, "norm_method", "?"),
            "normalizer": getattr(self._FLAGS, "normalizer", "?"),
            "graphs_cached": list(self._graph_cache.keys()),
        }
