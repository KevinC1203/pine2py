"""Loader for the TradingView Strategy Tester exports (black-box ground truth).

Two batches, each: strategies.csv (one row per strategy, chart properties used for the
report), trades.csv (List of Trades: one Entry and one Exit row per trade), source/*.pine.
Headers are bilingual "中文 English"; we key on the English part."""
from __future__ import annotations

import csv, math, os, re
from datetime import datetime, timezone

BATCHES = [("b1", "/workspace/tv_export/z_fc7818b6/tradingview_strategies"),
           ("b2", "/workspace/tv_export/z_7dbe347b/tradingview_strategies_batch2"),
           ("b3", "/workspace/tv_export/z_cfcf8468/tradingview_strategies_batch3")]


def _eng(h):
    h = h.lstrip("\ufeff").strip()
    return h.split(" ", 1)[1] if " " in h and not h.isascii() else h


def _rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        r = csv.reader(f)
        hdr = [_eng(h) for h in next(r)]
        for row in r:
            yield dict(zip(hdr, row))


def parse_dt(s):
    """'2020-01-15 09:00:00 +0900' -> epoch ms."""
    s = s.strip()
    if not s:
        return None
    return int(datetime.strptime(s, "%Y-%m-%d %H:%M:%S %z").timestamp() * 1000)


def fnum(x):
    try:
        v = float(str(x).replace(",", ""))
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def _bool(x):
    x = str(x).strip().lower()
    return True if x in ("true", "1") else False if x in ("false", "0") else None


QTY_TYPES = {"fixed": "fixed", "percent_of_equity": "percent_of_equity", "cash_per_order": "cash", "cash": "cash"}
COMM_TYPES = {"percent": "percent", "cash_per_contract": "cash_per_contract", "cash_per_order": "cash_per_order"}


def chart_overrides(s):
    """Broker settings the chart used for the report, as BrokerConfig overrides.

    Values prefixed 'strategy.' were copied from the script's strategy() declaration by the
    collector (the snapshot did not expose its properties) -> no override, the script's own
    declaration applies."""
    ov = {}
    qt = s.get("Qty type", "")
    if qt in QTY_TYPES:
        ov["default_qty_type"] = QTY_TYPES[qt]
        if fnum(s.get("Qty value")) is not None:
            ov["default_qty_value"] = fnum(s["Qty value"])
    ct = s.get("Commission type", "")
    if ct in COMM_TYPES:
        ov["commission_type"] = COMM_TYPES[ct]
        if fnum(s.get("Commission value")) is not None:
            ov["commission_value"] = fnum(s["Commission value"])
    elif ct == "0":
        ov["commission_value"] = 0.0
    if not qt.startswith("strategy.") and qt not in ("", "False"):
        if fnum(s.get("Initial capital")) is not None:
            ov["initial_capital"] = fnum(s["Initial capital"])
        if fnum(s.get("Slippage (ticks)")) is not None:
            ov["slippage"] = int(fnum(s["Slippage (ticks)"]))
        p = fnum(s.get("Pyramiding"))
        if p is not None:
            ov["pyramiding"] = int(p)
        poc = _bool(s.get("Process orders on close"))
        if poc is not None:
            ov["process_orders_on_close"] = poc
    return ov


# Export rows whose "Symbol" disagrees with the traded prices (the chart symbol was changed
# after the report was captured).  Evidence noted per entry.
SYMBOL_FIX = {
    # TV fills 190.15 on 2025-01-01 11:00 UTC = DELTAIN SOLUSD.P 30m open (BTC traded ~94k)
    "1tMfiPij": "DELTAIN:SOLUSD.P",
    # TV fills 76036 / 78315.5 on 2025-04-07 13:30/13:45 UTC = DELTAIN BTCUSD.P 15m closes
    # (0.5 tick; Bitstamp closes 75963 / 78315).  Script title says "Delta Ready".
    "3oRCg8s3": "DELTAIN:BTCUSD.P",
    # Exported as COINBASE:BTCUSDC.P but TV fills are 54.409 (2023-11-22 04:00 UTC) .. ~60:
    # of 3391 Binance/Coinbase pairs probed only SOL books contain 6 sampled fill prices.
    "BjLwxoH4": "COINBASE:SOLUSDC.P",
    # Probe of 3391 Binance/Coinbase pairs (6 sampled TV fill prices each, black-box):
    "Y41VPgEV": "COINBASE:DOGEUSD",      # exported COINBASE:BTCUSD; fills 0.1981.. = DOGE
    "5f6Y0HS9": "BINANCE:TRXUSDT",       # exported COINBASE:BTCUSD; fills 0.1 / 0.11 = TRX
    "6I0p6rPM": "BINANCE:ZECUSDT.P",     # exported BINANCE:ETHUSDT.P; fills = ZEC
    # exported BINANCE:SOLUSDT; fills sit on the perp (09:40 open 85.14 - 1 tick = 85.13, spot 85.18)
    "97S8QHLT": "BINANCE:SOLUSDT.P",
    # batch 4: exported BINANCE:ETHUSDT 1H; 20/20 entry prices = COINBASE ETH-USD bar opens (3835.68 at 2022-01-03 12:00 UTC)
    "aVzNdTMg": "COINBASE:ETHUSD",
    "2EEuy0st": "BINANCE:AXSUSDT",       # exported BINANCE:VETUSDT.P; trade 1 exact on AXS spot (7.577 -> 7.354)
    "AR2MUnwH": "BINANCE:PAXGUSDT.P",    # exported BINANCE:1000PEPEUSDT.P; fills = PAXG
    # (1BJZkv2N, exported as BINANCE:RIVERUSDT.P, trades gold ~4689; Binance XAUUSDT.P is
    # the only probed pair in range but its 5m opens are ~3 off TV's fills: not the feed.)
}


def load_batches():
    """-> list of strategy dicts with keys: id, batch, dir, row, trades (list of dict), src_path.
    Parsed once and cached (pickle keyed by the export files' mtimes and this module's)."""
    import pickle, hashlib
    files = [os.path.join(d, f) for _, d in BATCHES for f in ("trades.csv", "strategies.csv")] + [__file__]
    key = hashlib.sha1(repr([(f, os.path.getmtime(f)) for f in files if os.path.exists(f)]).encode()).hexdigest()[:16]
    cp = f"/tmp/tvexport_{key}.pkl"
    if os.path.exists(cp):
        try:
            return pickle.load(open(cp, "rb"))
        except Exception:       # noqa: BLE001
            pass
    out = _load_batches()
    tmp = cp + f".{os.getpid()}"
    pickle.dump(out, open(tmp, "wb"))
    os.replace(tmp, cp)
    return out


def _load_batches():
    out = []
    for b, d in BATCHES:
        trades = {}
        for r in _rows(os.path.join(d, "trades.csv")):
            trades.setdefault(r["Strategy id"], []).append(r)
        for s in _rows(os.path.join(d, "strategies.csv")):
            sid = s["Strategy id"]
            if sid in SYMBOL_FIX:
                s["Symbol export"] = s["Symbol"]
                s["Symbol"] = SYMBOL_FIX[sid]
            out.append({"id": sid, "batch": b, "dir": d, "row": s,
                        "src_path": os.path.join(d, "source", s["Source file name"]),
                        "trades": pair_trades(trades.get(sid, []))})
    return out


def pair_trades(rows):
    """List-of-Trades rows -> one dict per trade (sorted by trade #); open trades flagged."""
    t = {}
    for r in rows:
        n = int(r["Trade #"])
        d = t.setdefault(n, {"no": n})
        side = 1 if r["Type"].endswith("long") else -1
        rec = {"time": parse_dt(r["Date/Time"]), "price": fnum(r["Price"]), "signal": r["Signal"]}
        if r["Entry or exit"] == "Entry":
            d.update(dir=side, entry=rec, qty=fnum(r["Position size"]))
        else:
            d.update(exit=rec, pnl=fnum(r["Net P&L"]), runup=fnum(r["Run-up"]), dd=fnum(r["Drawdown"]))
            d["open"] = r["Signal"].strip() == ""     # still-open trade: exit row = snapshot time
    return [t[k] for k in sorted(t)]


def tf_to_pine(tf):
    """Export timeframe ('15m', '4H', '1D', '1W', '1M', '5S') -> Pine timeframe string."""
    m = re.fullmatch(r"(\d+)([sSmHDWM])", tf.strip())
    if not m:
        raise ValueError(tf)
    n, u = int(m.group(1)), m.group(2)
    return {"s": f"{n}S", "S": f"{n}S", "m": str(n), "H": str(n * 60), "D": "D" if n == 1 else f"{n}D",
            "W": "W" if n == 1 else f"{n}W", "M": "M" if n == 1 else f"{n}M"}[u]


def tf_ms(ptf):
    if ptf.endswith("S"):
        return int(ptf[:-1]) * 1000
    if ptf.isdigit():
        return int(ptf) * 60_000
    n = int(ptf[:-1] or 1)
    return n * {"D": 86_400_000, "W": 7 * 86_400_000, "M": 30 * 86_400_000}[ptf[-1]]


def decimals(x):
    s = repr(float(x))
    if "e" in s:
        return 10
    return len(s.split(".")[1].rstrip("0")) if "." in s else 0


def instrument_from_trades(strats, symbol):
    """Black-box instrument precision for a symbol: decimals of position sizes and prices
    observed across every exported trade on that symbol."""
    qd = pd_ = 0
    for s in strats:
        if s["row"]["Symbol"] != symbol:
            continue
        for t in s["trades"]:
            if t.get("qty") is not None:
                qd = max(qd, decimals(t["qty"]))
            for k in ("entry", "exit"):
                if k in t and t[k]["price"] is not None and not t.get("open"):
                    pd_ = max(pd_, decimals(t[k]["price"]))
    return qd, pd_
