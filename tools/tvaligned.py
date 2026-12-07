"""Loader for a local snapshot-aligned TradingView export (not shipped with this repo).

The directory (PINE2PY_TV_ALIGNED, or PINE2PY_TV_BATCH4 via use_batch4) holds
strategies.json, alignment_report.csv, and source/*.pine. A `combined/` subdirectory
is used when present. Each strategy dict has the load_batches() keys plus
  aligned=True, inputs=[{id,title,type,report_value,kind,options,...}], props={title: value},
  range=(backtest_from_ms, backtest_to_ms)."""
from __future__ import annotations

import json, os, pickle, hashlib

import tvexport as TX

ROOT = ""
COMBINED = ""
REPORT_CSV = ""

_MISSING = (
    "Set PINE2PY_TV_ALIGNED or PINE2PY_TV_BATCH4 to a local export directory. "
    "Do not commit that directory."
)


def configure(root):
    """Point the loader at a local export. Does not record the path in the repo."""
    global ROOT, COMBINED, REPORT_CSV
    if not root:
        raise SystemExit(_MISSING)
    combined = os.path.join(root, "combined")
    COMBINED = combined if os.path.isfile(os.path.join(combined, "strategies.json")) else root
    ROOT = root
    report = os.path.join(root, "alignment_report.csv")
    REPORT_CSV = report if os.path.isfile(report) else os.path.join(COMBINED, "alignment_report.csv")


def use_batch4():
    """Same snapshot-aligned format, read from PINE2PY_TV_BATCH4."""
    configure(os.environ.get("PINE2PY_TV_BATCH4", ""))


def _eng_keys(d):
    return {TX._eng(k): v for k, v in d.items()}


def load_aligned():
    if not COMBINED:
        configure(os.environ.get("PINE2PY_TV_ALIGNED", ""))
    files = [os.path.join(COMBINED, "strategies.json"), REPORT_CSV, __file__, TX.__file__]
    key = hashlib.sha1(repr([(f, os.path.getmtime(f)) for f in files]).encode()).hexdigest()[:16]
    cp = f"/tmp/tvaligned_{key}.pkl"
    if os.path.exists(cp):
        try:
            return pickle.load(open(cp, "rb"))
        except Exception:       # noqa: BLE001
            pass
    ok = {r["Strategy id"] for r in TX._rows(REPORT_CSV) if r["Result"] == "pass"}
    fixes = TX.symbol_fix()
    out = []
    for d in json.load(open(files[0], encoding="utf-8")):
        row = {k: ("" if v is None else str(v)) for k, v in _eng_keys(
            {k: v for k, v in d.items() if not isinstance(v, (list, dict))}).items()}
        sid = row["Strategy id"]
        if sid not in ok:
            continue
        if sid in fixes:          # optional local override when the exported symbol is wrong
            row["Symbol export"], row["Symbol"] = row["Symbol"], fixes[sid]
        trades = [{k: ("" if v is None else str(v)) for k, v in _eng_keys(t).items()} for t in d["trades"]]
        rng = ((d.get("report_settings") or {}).get("dateRange") or {}).get("backtest") or {}
        out.append({"id": sid, "batch": "a" + row["Batch"], "dir": COMBINED, "row": row, "aligned": True,
                    "src_path": os.path.join(COMBINED, "source", row["Source file name"]),
                    "trades": TX.pair_trades(trades), "inputs": d.get("inputs") or [],
                    "props": {i["title"]: i["report_value"] for i in d.get("inputs") or [] if i.get("kind") == "property"},
                    "range": (rng.get("from"), rng.get("to"))})
    tmp = cp + f".{os.getpid()}"
    pickle.dump(out, open(tmp, "wb"))
    os.replace(tmp, cp)
    return out


QTY = {"fixed": "fixed", "percent_of_equity": "percent_of_equity", "cash_per_order": "cash", "cash": "cash"}


def broker_overrides(s):
    """Strategy properties of the report snapshot -> Engine/BrokerConfig overrides.
    Properties missing from the snapshot are left to the script's strategy() declaration."""
    p, ov = s["props"], {}

    def num(k):
        v = p.get(k)
        return None if v in (None, "") else float(v)
    if num("Initial Capital") is not None:
        ov["initial_capital"] = num("Initial Capital")
    if p.get("Default entry/order Qty Type") in QTY:
        ov["default_qty_type"] = QTY[p["Default entry/order Qty Type"]]
    if num("Default entry/order Qty Value") is not None:
        ov["default_qty_value"] = num("Default entry/order Qty Value")
    if p.get("Commission Type") in TX.COMM_TYPES:
        ov["commission_type"] = TX.COMM_TYPES[p["Commission Type"]]
    if num("Commission Value") is not None:
        ov["commission_value"] = num("Commission Value")
    if num("Backtesting slippage for market orders") is not None:
        ov["slippage"] = int(num("Backtesting slippage for market orders"))
    if num("pyramiding") is not None:
        ov["pyramiding"] = int(num("pyramiding"))
    if isinstance(p.get("Process orders on bar Close"), bool):
        ov["process_orders_on_close"] = p["Process orders on bar Close"]
    if p.get("Close entries rule") in ("FIFO", "ANY"):
        ov["close_entries_rule"] = p["Close entries rule"]
    for k, a in (("Margin Long", "margin_long"), ("Margin Short", "margin_short")):
        if num(k) is not None:
            ov[a] = num(k)
    return ov


def engine_flags(s):
    p = s["props"]
    f = {}
    if isinstance(p.get("Calculate Strategy on Order's Fill(s)"), bool):
        f["calc_on_order_fills"] = p["Calculate Strategy on Order's Fill(s)"]
    return f


def account_currency(s):
    v = s["props"].get("Base Currency")
    return None if v in (None, "", "NONE") else v


_SRC = {"open", "high", "low", "close", "volume", "hl2", "hlc3", "ohlc4", "hlcc4", "time"}


def _convert(i, kind, options=None):
    """Report value -> runtime override value; None when it cannot be represented."""
    v, t = i.get("report_value"), i.get("type")
    if kind == "enum":
        return (options or {}).get(str(v))
    if t == "source" or kind == "source":
        v = str(v)
        return v if v in _SRC else None
    if t == "bool":
        return bool(v)
    if t == "integer":
        return int(v)
    if t == "float":
        return float(v)
    if t == "time":
        return int(v)
    return v      # text / session / symbol / resolution / color: strings


def _norm(t):
    """TV shows input titles whitespace-normalised (leading spaces dropped; U+00A0 becomes a space)."""
    return " ".join(str(t).replace("\xa0", " ").split()) if t is not None else None


# snapshot entries of kind 'user' that are Strategy-tab settings, not script inputs
_NOT_SCRIPT = {"Risk free rate", "Calculate Strategy on every History Tick(s)"}


def unmatched_source_ids(s):
    """in_N ids the collector could not match to the current published source (script
    updated after the report): their report values cannot be applied."""
    return {i["id"] for i in s["inputs"] if "no matching input title" in (i.get("notes") or "")}


def map_inputs(s, script_inputs):
    """TV snapshot user inputs -> {our input index: value}.  Match by title (in order, so
    duplicate titles pair up positionally), then by in_N ordinal among user inputs.
    Returns (overrides, unmapped list of 'in_N title')."""
    user = [i for i in s["inputs"] if i.get("kind") == "user" and _norm(i.get("title")) not in _NOT_SCRIPT]
    ours = list(script_inputs)
    used, ov, unmapped = set(), {}, []
    by_title = {}
    for o in ours:
        if o.get("title") is not None:
            by_title.setdefault(_norm(o["title"]), []).append(o["index"])
    pend = []
    for k, i in enumerate(user):
        cand = [x for x in by_title.get(_norm(i.get("title")), []) if x not in used]
        if cand:
            used.add(cand[0])
            pend.append((cand[0], i))
        else:
            pend.append((None, i, k))
    # fallback: in_N ordinal -> our k-th input, when that input is untitled/unmatched
    for e in pend:
        if e[0] is not None:
            continue
        _, i, k = e
        if k < len(ours) and ours[k]["index"] not in used and _norm(ours[k].get("title")) in (None, "", _norm(i.get("title"))):
            used.add(ours[k]["index"])
            pend[pend.index(e)] = (ours[k]["index"], i)
    kinds = {o["index"]: o.get("kind") for o in ours}
    opts = {o["index"]: o.get("options") for o in ours}
    for e in pend:
        if e[0] is None:
            unmapped.append(f"{e[1]['id']} {e[1].get('title')!r}")
            continue
        idx, i = e[0], e[1]
        try:
            v = _convert(i, kinds.get(idx), opts.get(idx))
        except (TypeError, ValueError):
            v = None
        if v is None:
            unmapped.append(f"{i['id']} {i.get('title')!r} (value {i.get('report_value')!r})")
            continue
        if kinds.get(idx) == "int" and isinstance(v, float) and v.is_integer():
            v = int(v)
        ov[idx] = v
    return ov, unmapped
