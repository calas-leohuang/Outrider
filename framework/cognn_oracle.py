#!/usr/bin/env python3
"""cognn_oracle.py — use CoGNN as FORGE's predictor (controlled experiment, Arm B).

## What it replaces

FORGE originally constructs `HARPGNNOracle(kernel_name=..., device=..., batch_size=...)` in
`build_designs_round0.py:388` and `loop/build_round.py:106`. This class provides
**exactly the same constructor signature and predict/predict_batch/name interface**, so swapping the
predictor = swapping one import, with FORGE's search logic untouched — which is exactly what the
controlled experiment needs (fix the search, swap only the predictor; conversely, fix the predictor and
swap only the search to get Arm A vs Arm B).

## Why cross-process

CoGNN's conda environment (numpy 1.19.5 + an old PyG) is incompatible with the GNN-DSE environment FORGE
uses to build candidates. This module bridges via a `cognn_worker.py` subprocess with zero shared
dependencies. The worker stays resident and caches an Explorer per kernel (building one is expensive), so
a whole round uses a single process.

## Consistency with the HARP oracle

* util budget defaults to 80% (same as `HARPGNNOracle`, and the HARP/AutoDSE convention)
* `perf` is uniformly **cycles, lower is better**; `+inf` when unpredictable
* decoding `cycles = 1e7 / 2^y` — CoGNN has no HARP-style 0.5 coefficient, see the header of `cognn_worker.py`

The worker interpreter is taken from the COGNN_PY environment variable (default "python"); point it at
the CoGNN conda environment's python.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

_HERE = Path(__file__).resolve().parent
# Order matters: this copy's directory must come FIRST. FORGE/ also has an egraph_pragma_merlin
#   (used by the original HARP line); if it came first, Arm B would silently import the original code —
#   the locate_ds_config change here would have no effect, and nothing in the output would reveal it.
#   (insert(0) puts later inserts first, hence the reversed order.)
for _p in (str(_HERE.parent.parent), str(_HERE)):
    if _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)
assert Path(sys.path[0]) == _HERE, "sys.path order is wrong; would import the original egraph package"

from egraph_pragma_merlin.harp_cost_oracle import CostPrediction    # noqa: E402
from egraph_pragma_merlin.pragma_dsl import MerlinDesignConfig      # noqa: E402

COGNN_PY = os.environ.get("COGNN_PY", "python")
WORKER = _HERE / "cognn_worker.py"


class CoGNNOracle:
    """CoGNN prediction oracle — interface equivalent to `HARPGNNOracle`."""

    def __init__(
        self,
        kernel_name: str,
        util_budget: Optional[Dict[str, float]] = None,
        device: str = "cpu",            # kept for call-site compatibility; the device is decided by the worker-side FLAGS
        batch_size: int = 64,
        lazy: bool = True,
        **_ignored,                     # absorbs HARP-specific harp_root / v_db so this is a drop-in replacement
    ):
        self.kernel_name = kernel_name
        self.util_budget = util_budget or {
            "BRAM": 0.80, "DSP": 0.80, "LUT": 0.80, "FF": 0.80,
        }
        self.device = device
        self.batch_size = batch_size
        self._proc: Optional[subprocess.Popen] = None
        if not lazy:
            self._start()

    # ------------------------------------------------------------------
    def _start(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        self._proc = subprocess.Popen(
            [COGNN_PY, str(WORKER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=None,                # worker logs pass straight through to the terminal for debugging
            text=True, env=env,
        )

    def _rpc(self, req: dict) -> dict:
        self._start()
        assert self._proc and self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(json.dumps(req) + "\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            raise RuntimeError("cognn_worker exited unexpectedly (returncode=%s)" % self._proc.poll())
        return json.loads(line)

    def close(self) -> None:
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")   # type: ignore[union-attr]
                self._proc.stdin.flush()                                     # type: ignore[union-attr]
                self._proc.wait(timeout=20)
            except Exception:                                                # noqa: BLE001
                self._proc.kill()
        self._proc = None

    def __del__(self):
        try:
            self.close()
        except Exception:                                                    # noqa: BLE001
            pass

    # ------------------------------------------------------------------
    # Predict interface (same signature as HARPGNNOracle)
    # ------------------------------------------------------------------
    def predict(self, config: MerlinDesignConfig) -> CostPrediction:
        return self.predict_batch([config])[0]

    def predict_batch(self, configs: List[MerlinDesignConfig]) -> List[CostPrediction]:
        if not configs:
            return []
        points = [c.to_point() for c in configs]
        rep = self._rpc({"kernel": self.kernel_name, "points": points,
                         "util_budget": self.util_budget,
                         "batch_size": self.batch_size})
        if not rep.get("ok"):
            raise RuntimeError("cognn_worker error:\n%s" % rep.get("error"))

        out: List[CostPrediction] = []
        for cfg, r in zip(configs, rep["results"]):
            cyc = r.get("cycles")
            cycles = float("inf") if cyc is None else float(cyc)
            utils = {k: float(v) for k, v in (r.get("utils") or {}).items()}
            if not math.isfinite(cycles) or cycles <= 0:
                out.append(CostPrediction(
                    perf=float("inf"), utils=utils, valid=False,
                    source="cognn_inf", canonical_key=cfg.to_canonical_key(),
                    extra={"perf_raw": r.get("perf_raw")}))
                continue
            out.append(CostPrediction(
                perf=cycles, utils=utils, valid=bool(r.get("valid")),
                source="cognn", canonical_key=cfg.to_canonical_key(),
                extra={"perf_raw": r.get("perf_raw")}))
        return out

    def name(self) -> str:
        return "CoGNN(%s)" % self.kernel_name


# ===========================================================================
def _selftest(kernel: str = "atax", n: int = 8) -> int:
    """Smoke test along the exact chain FORGE uses: ds_config → enumerate designs → CoGNN predict."""
    import itertools
    from egraph_pragma_merlin.egraph_builder import locate_ds_config       # noqa: E402
    from egraph_pragma_merlin.ds_config_loader import (                    # noqa: E402
        load_ds_config, enumerate_configs)

    path = locate_ds_config(kernel)
    print("kernel      : %s" % kernel)
    print("ds_config   : %s" % path)
    if "CoGNN" not in path:
        print("  warning: this is not CoGNN's design space. The controlled experiment must set FORGE_DS_ROOT "
              "to CoGNNs_LLMMH — the two ds_configs do differ on 5 kernels.")
    ds = load_ds_config(path, benchmark_name=kernel)
    print("design-space slots : %d" % len(ds.slot_types()))

    cfgs = list(itertools.islice(enumerate_configs(ds), n))
    if not cfgs:
        print("no design points enumerated for this kernel")
        return 1
    orc = CoGNNOracle(kernel_name=kernel, lazy=False)
    print("oracle      : %s\n" % orc.name())
    preds = orc.predict_batch(cfgs)
    n_ok = sum(1 for p in preds if math.isfinite(p.perf))
    for c, p in zip(cfgs, preds):
        print("  %-50s" % c.to_canonical_key()[:50])
        print("      %s" % p)
    orc.close()
    print("\npredictable %d/%d" % (n_ok, len(preds)))
    if n_ok == 0:
        print("nothing predictable — most likely the design space does not match CoGNN's graphs; check the worker's stderr")
        return 1
    print("chain OK")
    return 0


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", default="atax")
    ap.add_argument("-n", type=int, default=8)
    a = ap.parse_args()
    sys.exit(_selftest(a.kernel, a.n))
