#!/usr/bin/env python3
"""Black-box venue check for BTC/ETH exports: for the first N closed TV trades, count entry
prices equal (within slippage + 1 tick) to a candidate venue's bar open or close at the TV
entry bar, on the report timeframe.   python tools/venue_probe.py [--batch4|--aligned] ID ..."""
import sys, os, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
B4 = "--batch4" in sys.argv
import tvexport as TX, tvaligned as TA, tvdata as TD   # noqa: E402
if B4:
    TA.use_batch4()
ids = [a for a in sys.argv[1:] if not a.startswith("--")]
S = {s["id"]: s for s in TA.load_aligned()}
N = 20
for sid in ids:
    s = S[sid]; row = s["row"]
    base = "BTC" if "BTC" in row["Symbol"] else "ETH"
    ptf = TX.tf_to_pine(row["Timeframe"])
    tr = [t for t in s["trades"] if not t.get("open") and t.get("entry")][:N]
    t0 = min(t["entry"]["time"] for t in tr) - 2 * TD.tf_ms(ptf); t1 = max(t["entry"]["time"] for t in tr) + 2 * TD.tf_ms(ptf)
    slip = float(s["props"].get("Backtesting slippage for market orders") or 0)
    cands = [f"BINANCE:{base}USDT", f"BINANCE:{base}USDT.P", f"BINANCE:{base}USDC", f"BINANCE:{base}USD.P",
             f"COINBASE:{base}USD", f"OKX:{base}USDT.P", f"OKX:{base}USDT", f"BITSTAMP:{base}USD"]
    out = []
    for c in cands:
        try:
            d = TD.fetch(c, ptf, t0, t1)
        except Exception as e:      # noqa: BLE001
            d = {"error": str(e)}
        if "error" in d:
            continue
        bars = {int(x["open_time_ms"]): x for x in csv.DictReader(open(d["path"]))}
        mt = 0.01 if base == "ETH" or "COINBASE" in c else 0.01
        hit = 0
        for t in tr:
            b = bars.get(t["entry"]["time"])
            if not b:
                continue
            p = t["entry"]["price"]
            tol = (slip + 1) * mt + 1e-9
            if any(abs(p - float(b[k])) <= tol for k in ("open", "close", "high", "low")):
                hit += 1
        out.append((hit, c))
    out.sort(reverse=True)
    print(sid, row["Symbol"], row["Timeframe"], f"slip={slip}", " ".join(f"{c}:{h}/{len(tr)}" for h, c in out))
