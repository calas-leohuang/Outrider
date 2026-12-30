#!/usr/bin/env python3
"""run_llmmh_dse.py — run the DSE of the **CoGNNs_LLMMH** arm (upstream code with the reproduction patch
applied; explorer = LMACOExplorer, the paper's headline LLMACO).

What the reproduction patch (cognns_llmmh_upstream.patch) changes versus the released upstream code:
  * code tree = repo/ (released code + the [FORGE-repro FIXED] patches, see README)
      #1 perf_as_quality direction fix (larger speed score = faster)
      #2 transfer_res_to_config calls the authors' own validate_point() at the end (cross-parameter constraint snapping)
      #3 LMACO.run gets the 1h wall-clock limit (paper §5.4 protocol; LMEA/LMSA already had it)
    plus [FORGE-repro INFRA] robustness guards (malformed LLM lines skipped, API retry) and JSON persistence of the
    explored designs (output only, search unchanged)
  * explorer = LMACOExplorer (the paper's headline LLMACO (deepseek-r1)); the released default is LMEA (= LLMGA)
  * output = repo/best_result/LLMACO/deepseek-reasoner/<kernel>_{designs,explored}.json

Usage (cognn env + login shell so DEEPSEEK_API_KEY is set; PY_COGNN = python of the cognn env):
    bash -lc 'cd <repo>/baselines/cognns_llmmh && \
      PYTHONPATH="$PWD/repo:$PWD/repo/src:$PWD/repo/dse_database" \
      ${PY_COGNN:-python} -u run_llmmh_dse.py [--kernels a,b]'
"""
from __future__ import annotations

import argparse
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE / "repo"

KERNELS = ["spmv-crs", "spmv-ellpack", "doitgen", "gesummv", "gemm-blocked",
           "jacobi-1d", "bicg", "atax", "stencil", "gemm-ncubed",
           "seidel-2d", "heat-3d", "gemm-p", "mvt", "fdtd-2d",
           "jacobi-2d", "2mm", "adi", "gemver", "3mm"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernels", default=None, help="comma-separated; default = all 20")
    a = ap.parse_args()
    todo = [k.strip() for k in a.kernels.split(",")] if a.kernels else KERNELS

    sys.argv = [sys.argv[0]]
    import LLM_MH.dse as _dse_mod                  # noqa: E402
    assert "repo" in _dse_mod.__file__, "must import from repo: " + _dse_mod.__file__
    from LLM_MH.dse import LMACOExplorer           # noqa: E402  (their code + 3 marked patches)

    # side-channel recorder (zero behavioural impact on the search):
    # records every point the GNN evaluated during the DSE
    _EXPLORED: list = []
    _orig_get_results = _dse_mod.Explorer.get_results

    def _recording_get_results(self, population):
        results = _orig_get_results(self, population)
        for r in results:
            try:
                pt = {}
                for _k, _v in r.point.items():
                    if hasattr(_v, "item"):
                        _v = int(_v.item())
                    pt[_k] = _v
                _EXPLORED.append({
                    "point": pt,
                    "quality": float(getattr(r, "quality", 0.0) or 0.0),
                    "pred_perf": float(getattr(r, "perf", 0.0) or 0.0),
                    "valid": bool(getattr(r, "valid", False)),
                })
            except Exception:                                        # noqa: BLE001
                pass
        return results

    _dse_mod.Explorer.get_results = _recording_get_results

    out_dir = REPO / "best_result" / "LLMACO" / "deepseek-reasoner"
    out_dir.mkdir(parents=True, exist_ok=True)
    done, failed = [], []
    t0 = time.time()
    for i, kernel in enumerate(todo, 1):
        if (out_dir / ("%s_designs.json" % kernel)).is_file() \
                and (out_dir / ("%s_explored.json" % kernel)).is_file():
            print("[%2d/%d] %-14s ↻ output exists, skipped" % (i, len(todo), kernel), flush=True)
            done.append(kernel)
            continue
        sub = None
        for s in ("poly", "machsuite"):
            if (REPO / "dse_database" / s / "config" / ("%s_ds_config.json" % kernel)).is_file():
                sub = s
                break
        if sub is None:
            print("[%2d/%d] %-14s ds_config not found" % (i, len(todo), kernel), flush=True)
            failed.append(kernel)
            continue
        cfg_dir = str(REPO / "dse_database" / sub / "config")
        gph_dir = str(REPO / "dse_database" / "programl" / sub / "processed")
        print("[%2d/%d] %-14s LLMACO DSE started (%s, 1h cap)" % (i, len(todo), kernel, sub),
              flush=True)
        t1 = time.time()
        try:
            _EXPLORED.clear()
            LMACOExplorer(cfg_dir, kernel, gph_dir, run_dse=True)
            import json as _json
            (out_dir / ("%s_explored.json" % kernel)).write_text(_json.dumps(_EXPLORED))
            ok = (out_dir / ("%s_designs.json" % kernel)).is_file()
            print("[%2d/%d] %-14s %s  %.1f min  (evaluated pool %d points)" %
                  (i, len(todo), kernel, "✓" if ok else "finished but no output",
                   (time.time() - t1) / 60, len(_EXPLORED)),
                  flush=True)
            (done if ok else failed).append(kernel)
        except Exception:                                            # noqa: BLE001
            print("[%2d/%d] %-14s exception:\n%s" %
                  (i, len(todo), kernel, traceback.format_exc()[-800:]), flush=True)
            failed.append(kernel)

    print("\n" + "=" * 60, flush=True)
    print("done %d / failed %d | total %.1f h" %
          (len(done), len(failed), (time.time() - t0) / 3600), flush=True)
    if failed:
        print("failed kernels: %s" % ", ".join(failed), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
