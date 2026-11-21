"""Loader for local TradingView Strategy Tester exports (not shipped with this repo).

Each directory in PINE2PY_TV_EXPORT (os.pathsep-separated) contains strategies.csv
(one row per script, chart properties used for the report), trades.csv (List of Trades:
one Entry and one Exit row per trade), and source/*.pine. Headers may be bilingual
"中文 English"; we key on the English part.

Optional PINE2PY_SYMBOL_FIX is a local JSON object of export id -> symbol. It is not
committed."""
from __future__ import annotations

import csv, json, math, os, re
from datetime import datetime, timezone


def batches():
    """Local export directories. Empty when PINE2PY_TV_EXPORT is unset."""
    raw = os.environ.get("PINE2PY_TV_EXPORT", "")
    return [(f"b{i + 1}", p) for i, p in enumerate(p for p in raw.split(os.pathsep) if p)]


def symbol_fix():
    """Optional local id -> symbol map. Empty when PINE2PY_SYMBOL_FIX is unset."""
    path = os.environ.get("PINE2PY_SYMBOL_FIX", "")
    if not path:
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("PINE2PY_SYMBOL_FIX must be a JSON object of id -> symbol")
    return {str(k): str(v) for k, v in data.items()}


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


def load_batches():
    """-> list of strategy dicts with keys: id, batch, dir, row, trades (list of dict), src_path.
    Parsed once and cached (pickle keyed by the export files' mtimes and this module's)."""
    import pickle, hashlib
    dirs = batches()
    fixes = symbol_fix()
    files = [os.path.join(d, f) for _, d in dirs for f in ("trades.csv", "strategies.csv")] + [__file__]
    fix_path = os.environ.get("PINE2PY_SYMBOL_FIX", "")
    if fix_path:
        files.append(fix_path)
    key = hashlib.sha1(repr([(f, os.path.getmtime(f)) for f in files if os.path.exists(f)]).encode()).hexdigest()[:16]
    cp = f"/tmp/tvexport_{key}.pkl"
    if os.path.exists(cp):
        try:
            return pickle.load(open(cp, "rb"))
        except Exception:       # noqa: BLE001
            pass
    out = _load_batches(dirs, fixes)
    tmp = cp + f".{os.getpid()}"
    pickle.dump(out, open(tmp, "wb"))
    os.replace(tmp, cp)
    return out


def _load_batches(dirs, fixes):
    out = []
    for b, d in dirs:
        trades = {}
        for r in _rows(os.path.join(d, "trades.csv")):
            trades.setdefault(r["Strategy id"], []).append(r)
        for s in _rows(os.path.join(d, "strategies.csv")):
            sid = s["Strategy id"]
            if sid in fixes:
                s["Symbol export"] = s["Symbol"]
                s["Symbol"] = fixes[sid]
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
