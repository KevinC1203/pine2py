#!/usr/bin/env python3
"""Black-box symbol identification for exports whose fill prices are not in the stated
symbol's bars: keep the Binance spot/USD-M, Coinbase pairs whose 1h [low, high] contains
every sampled TV fill price.   python tools/symbol_probe.py [--aligned] ID ..."""
import sys, os, json, time, random, urllib.request, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tvexport as TX, tvaligned as TA   # noqa: E402
H = {"User-Agent": "Mozilla/5.0"}


def get(u, tries=3):
    for k in range(tries):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=20).read())
        except Exception:
            if k == tries - 1:
                return None
            time.sleep(1 + k)


def candidates():
    out = []
    d = get("https://api.binance.com/api/v3/exchangeInfo") or {"symbols": []}
    out += [("BINANCE", s["symbol"], "spot") for s in d["symbols"] if s["quoteAsset"] in ("USDT", "USDC", "FDUSD", "BTC")]
    d = get("https://fapi.binance.com/fapi/v1/exchangeInfo") or {"symbols": []}
    out += [("BINANCE", s["symbol"], "fut") for s in d["symbols"]]
    d = get("https://api.exchange.coinbase.com/products") or []
    out += [("COINBASE", s["id"], "cb") for s in d if s.get("quote_currency") in ("USD", "USDC", "USDT")]
    return out


def lohi(c, t):
    ex, sym, k = c
    h0 = t - t % 3600000
    if k == "cb":
        s = h0 // 1000
        r = get(f"https://api.exchange.coinbase.com/products/{sym}/candles?granularity=3600&start={s}&end={s + 3600}")
        r = [x for x in (r or []) if x[0] * 1000 == h0]
        return (float(r[0][1]), float(r[0][2])) if r else None
    base = "https://api.binance.com/api/v3" if k == "spot" else "https://fapi.binance.com/fapi/v1"
    r = get(f"{base}/klines?symbol={sym}&interval=1h&startTime={h0}&limit=1")
    return (float(r[0][3]), float(r[0][2])) if r and r[0][0] == h0 else None


def main():
    ids = [a for a in sys.argv[1:] if not a.startswith("--")]
    S = {s["id"]: s for s in (TA.load_aligned() if "--aligned" in sys.argv else TX.load_batches())}
    cands = candidates()
    print(len(cands), "candidates", file=sys.stderr)
    for sid in ids:
        s = S[sid]
        fills = [(t[k]["time"], t[k]["price"]) for t in s["trades"] for k in ("entry", "exit")
                 if t.get(k) and t[k].get("time") and t[k].get("price") and not (k == "exit" and t.get("open"))]
        random.seed(1)
        samp = random.sample(fills, min(6, len(fills)))
        alive = cands
        for j, (tm, p) in enumerate(samp):
            def chk(c):
                r = lohi(c, tm)
                return c if r and r[0] * 0.999 <= p <= r[1] * 1.001 else None
            with cf.ThreadPoolExecutor(40 if j == 0 else 16) as ex:
                alive = [c for c in ex.map(chk, alive) if c]
            if len(alive) <= 1 and j >= 2:
                break
        print(sid, s["row"].get("Symbol"), s["row"].get("Timeframe"), "match:", alive[:8], flush=True)


if __name__ == "__main__":
    main()
