#!/usr/bin/env python3
"""Parse logs/harp_dse_topN_logs/<kernel>.log -> designs_harp_cognn20_topN.json
(CoGNN-20-kernel adaptation of synthesis_loop/harp_baseline/parse_harp_topN.py, 2026-08-23)

Differences from the original:
(1) kernel set = the CoGNN-line 20 kernels;
(2) canonical_key uses [sorted slot order] (isomorphic to canonical_key_from_point) -- identical to the keys
   of the cognns_forge/llmdse/llmmh DBs (the original used log appearance order);
(3) removed the top-30 determinism check (different kernel set, no reference).
Usage: python parse_harp_topN.py 50
"""
import re, json, sqlite3, sys
from pathlib import Path
N = int(sys.argv[1]) if len(sys.argv) > 1 else 50
HB = Path(__file__).resolve().parent
LOGD = HB / "logs" / ("harp_dse_top%d_logs" % N)
OUTF = HB / ("designs_harp_cognn20_top%d.json" % N)

KERNELS = ['2mm', '3mm', 'adi', 'atax', 'bicg', 'doitgen', 'fdtd-2d', 'gemm-blocked',
           'gemm-ncubed', 'gemm-p', 'gemver', 'gesummv', 'heat-3d', 'jacobi-1d',
           'jacobi-2d', 'mvt', 'seidel-2d', 'spmv-crs', 'spmv-ellpack', 'stencil']


def parse_point(s):
    d = {}
    for m in re.finditer(r"'(__(?:PARA|PIPE|TILE)__L[\w]*)':\s*(?:tensor\(\[(\d+)\]|'([^']*)')", s):
        k = m.group(1)
        if m.group(2) is not None:
            d[k] = int(m.group(2))
        else:
            v = m.group(3)
            d[k] = v if v != '' else 'NA'
    return d


def canonical_key(d):
    return '.'.join("%s-%s" % (k, d[k]) for k in sorted(d))     # sorted slot order, isomorphic across the four DBs


def parse_log(kern):
    f = LOGD / ("%s.log" % kern)
    if not f.is_file():
        return []
    txt = f.read_text(errors="ignore")
    out = []
    for m in re.finditer(r"Design (\d+)\s*\n.*?point:\s*(\{.*?\}),\s*ret_code", txt, re.S):
        rank = int(m.group(1))
        d = parse_point(m.group(2))
        if not d:
            continue
        perf = None
        pm = re.search(r"actual_perf:\s*([\d.]+)", txt[m.end():m.end() + 400])
        if pm:
            perf = float(pm.group(1))
        out.append(dict(kernel=kern, canonical_key=canonical_key(d), pragma_dict=dict(d),
                        source='harp_cognn20_top%d' % N, harp_rank=rank, harp_pred_perf=perf))
    seen = {}
    for r in out:
        k = r['canonical_key']
        if k not in seen or r['harp_rank'] < seen[k]['harp_rank']:
            seen[k] = r
    return sorted(seen.values(), key=lambda r: r['harp_rank'])[:N]


all_designs, per_kernel = [], {}
for kern in KERNELS:
    ds = parse_log(kern)
    per_kernel[kern] = ds
    all_designs.extend(ds)
json.dump(all_designs, open(OUTF, "w"), indent=1)

print("=== (1) top-%d designs per kernel (all 20 kernels listed, no hidden filter) ===" % N)
for kern in KERNELS:
    n = len(per_kernel[kern])
    print("  %-16s %3d%s" % (kern, n, ("   WARNING: fewer than %d" % N) if n < N else ""))
print("  ─────────────── total %d  (nominal %d)" % (len(all_designs), N * len(KERNELS)))
