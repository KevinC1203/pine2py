#!/usr/bin/env python3
"""Data-agreement check: for each strategy, the share of TV fill prices (entries and exits,
open trades excluded) that lie inside our bar's [low, high] (+-0.05 %) at that bar time, and the
share of TV trade times that our feed has a bar for.  Low agreement => data cause."""
import sys, os, csv, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tvdata as TD, tvexport as TX

ids = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
out = []
for s in TX.load_batches():
    if ids and s["id"] not in ids:
        continue
    row = s["row"]; ptf = TX.tf_to_pine(row["Timeframe"])
    tr = [t for t in s["trades"] if not t.get("open") and t.get("entry") and t["entry"]["time"]]
    if not tr:
        continue
    t0 = min(t["entry"]["time"] for t in tr); t1 = max(t["exit"]["time"] for t in tr)
    d = TD.fetch(row["Symbol"], ptf, t0 - 86400000, t1 + 86400000)
    if "error" in d:
        out.append((s["id"], row["Symbol"], ptf, "nodata", "", "")); continue
    bars = {}
    for x in csv.reader(open(d["path"])):
        if x[1].isdigit():
            bars[int(x[1])] = (float(x[4]), float(x[3]))
    have = inside = n = 0
    for t in tr:
        for leg in ("entry", "exit"):
            n += 1
            b = bars.get(t[leg]["time"])
            if b:
                have += 1
                if b[0] * 0.9995 <= t[leg]["price"] <= b[1] * 1.0005:
                    inside += 1
    out.append((s["id"], row["Symbol"], ptf, d["source"], round(have / n, 3), round(inside / max(have, 1), 3)))
for o in out:
    print(*o, sep="\t")
