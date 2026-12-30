#!/usr/bin/env python3
"""cognn_worker.py — resident prediction worker running inside the cognn conda environment.

## Why a separate process

CoGNN's environment (numpy 1.19.5 + old PyG + old langchain) and the GNN-DSE environment
used by LoopTailor (FORGE) for candidate construction (new torch + HARP GNN) are
**mutually incompatible** — upgrading numpy to 2.0 previously broke PyG and sklearn
outright. So both sides cannot be imported in one process.

This worker runs in the cognn env and accepts prediction requests over a JSON-line
protocol on stdin/stdout; `cognn_oracle.py` runs on the FORGE side and only spawns the
process and exchanges messages. Zero shared dependencies.

## Protocol (one JSON per line)

  request   {"kernel": "atax", "points": [{"__PARA__L0": 4, ...}, ...]}
  response  {"ok": true, "results": [{"cycles": 1234.5, "utils": {...}, "valid": true}, ...]}
  error     {"ok": false, "error": "..."}
  quit      {"cmd": "quit"}

## Units (verified against the code; do not assume)

CoGNN's perf output is in speedup-log2 space: `programl_data.py:327,335`
    y = log2(NORMALIZER / latency),  NORMALIZER = 1e7   (config.py:104)
Note it does NOT have HARP's 0.5 coefficient (HARP is 0.5*log2(...) → decode with 2^(2y)).
So here we decode `cycles = 1e7 / 2**y`. Getting this wrong would mis-rank all of Arm B.
"""
from __future__ import annotations

import json
import math
import os
import sys
import traceback
from pathlib import Path

NORMALIZER = 1e7                      # CoGNN config.py:104

# ---------------------------------------------------------------------------
# Rescue stdout. CoGNN's code (and the autodse/langchain it pulls in) prints logs
#   like "[0m] INFO: Loading configurations" to **stdout**, which would wreck the
#   JSON-line protocol (json.loads on the other side blows up). Approach: dup the real
#   stdout for exclusive protocol use, then redirect fd 1 to stderr — afterwards both
#   python print and C-level stdout writes become log output and cannot pollute the
#   protocol. This block must run before importing CoGNN.
# ---------------------------------------------------------------------------
_PROTO = os.fdopen(os.dup(1), "w")    # protocol-only output
os.dup2(2, 1)                         # fd1 → stderr
sys.stdout = sys.stderr               # redirect at the python level too

REPO = Path(os.environ.get(
    "COGNN_REPO",
    str(Path(__file__).resolve().parents[2] / "CoGNNs_LLMMH")))


def _reply(obj: dict) -> None:
    _PROTO.write(json.dumps(obj) + "\n")
    _PROTO.flush()

# dse_database also has a utils.py that would shadow src/utils.py (src/saver.py does
# `from utils import get_ts`). Hence dse_database must come last.
for _p in (str(REPO / "dse_database"), str(REPO / "src"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_EXPLORERS: dict = {}                 # kernel → Explorer (reused; construction is expensive)


def _get_explorer(kernel: str):
    if kernel in _EXPLORERS:
        return _EXPLORERS[kernel]
    from LLM_MH.dse import Explorer                       # noqa: E402
    last = None
    for sub in ("poly", "machsuite"):
        cfg_dir = REPO / "dse_database" / sub / "config"
        gph_dir = REPO / "dse_database" / "programl" / sub / "processed"
        if not (cfg_dir / ("%s_ds_config.json" % kernel)).is_file():
            continue
        try:
            ex = Explorer(str(cfg_dir), kernel, str(gph_dir), run_dse=False)
            _EXPLORERS[kernel] = ex
            return ex
        except Exception as e:                            # noqa: BLE001
            last = "%s(%s): %s" % (sub, type(e).__name__, str(e)[:200])
    raise RuntimeError("cannot build Explorer for kernel '%s': %s" % (kernel, last))


def _predict(kernel: str, points: list, util_budget: dict, batch_size: int) -> list:
    from torch_geometric.loader import DataLoader          # noqa: E402
    ex = _get_explorer(kernel)

    # Convert points to graphs one by one. A design-space mismatch (a pragma key FORGE
    # explored that is absent from CoGNN's ds_config) must not crash the whole batch —
    # mark it unknown; the FORGE side treats it as +inf.
    data_list, idx_ok = [], []
    for i, pt in enumerate(points):
        try:
            data_list.append(ex.apply_design_point(ex.graph, pt))
            idx_ok.append(i)
        except Exception:                                  # noqa: BLE001
            pass

    out = [None] * len(points)
    if data_list:
        loader = DataLoader(data_list, batch_size=max(1, int(batch_size)))
        res = ex.GNNmodel.test(loader, ex.config["evaluate"], mode="regression")
        for i, r in zip(idx_ok, res):
            y = float(getattr(r, "perf", float("nan")))
            if math.isfinite(y):
                try:
                    cycles = NORMALIZER / (2.0 ** y)
                except OverflowError:
                    cycles = float("inf")
            else:
                cycles = float("inf")
            ru = dict(getattr(r, "res_util", {}) or {})
            # CoGNN keys are 'util-DSP' etc.; the FORGE side uses 'DSP'
            utils = {k.replace("util-", ""): float(v) for k, v in ru.items()
                     if k.startswith("util-")}
            valid = all(utils.get(k, 0.0) <= b for k, b in util_budget.items())
            out[i] = {"cycles": cycles if cycles > 0 else float("inf"),
                      "utils": utils, "valid": bool(valid), "perf_raw": y}

    for i in range(len(out)):
        if out[i] is None:
            out[i] = {"cycles": float("inf"), "utils": {},
                      "valid": False, "perf_raw": None}
    return out


def main() -> int:
    sys.stderr.write("[cognn_worker] ready (repo=%s)\n" % REPO)
    sys.stderr.flush()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as e:                             # noqa: BLE001
            _reply({"ok": False, "error": "bad json: %s" % e})
            continue
        if req.get("cmd") == "quit":
            return 0
        try:
            res = _predict(req["kernel"], req["points"],
                           req.get("util_budget") or {"BRAM": .8, "DSP": .8,
                                                      "LUT": .8, "FF": .8},
                           req.get("batch_size", 64))
            # inf is not valid JSON → send null; the other side restores +inf
            for r in res:
                if not math.isfinite(r["cycles"]):
                    r["cycles"] = None
            _reply({"ok": True, "results": res})
        except Exception:                                  # noqa: BLE001
            _reply({"ok": False, "error": traceback.format_exc()[-1500:]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
