#!/usr/bin/env python3
"""Trade-by-trade validation of pine2py against TradingView Strategy Tester exports.

usage: python tools/tv_validate.py [--ids a,b] [--tier exact|approx] [--jobs N] [--warmup BARS]
                                   [--no-fetch] [--report-only]

For each exported strategy: transpile the untouched source, fetch OHLCV for the chart's
symbol/timeframe/date range (tools/tvdata.py), run with the chart's Strategy properties
from the export (tools/tvexport.py: chart_overrides), and compare closed trades with the
List of Trades.  Results: tests/tv_validation/results/<id>.json, results.csv, REPORT.md."""
from __future__ import annotations
import datetime

import argparse, csv, json, math, multiprocessing as mp, os, sys, time, traceback
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tvexport as TX   # noqa: E402
import tvdata as TD     # noqa: E402
import tvaligned as TA  # noqa: E402

# --aligned: Kevin's v2 dataset (inputs + properties from the report snapshot)
ALIGNED = "--aligned" in sys.argv or "--batch4" in sys.argv
# --batch4: Kevin's batch 4 (same aligned format; tests/tv_validation/batch4, REPORT_batch4.md)
BATCH4 = "--batch4" in sys.argv
if BATCH4:
    TA.use_batch4()
OUT = os.environ.get("TV_OUT") or os.path.join(ROOT, "tests", "tv_validation",
                                               *(["batch4"] if BATCH4 else ["aligned"] if ALIGNED else []))
RES = os.path.join(OUT, "results")
os.makedirs(RES, exist_ok=True)


def _q90(vals):
    vals = sorted(vals)
    return vals[int(0.9 * (len(vals) - 1))] if vals else None


def _version(s):
    import re
    try:
        m = re.search(r"//\s*@version\s*=\s*(\d+)", open(s["src_path"], encoding="utf-8").read())
    except OSError:
        return None
    return int(m.group(1)) if m else 1


def strat_price_dec(s):
    return _q90([TX.decimals(t[k]["price"]) for t in s["trades"] if not t.get("open")
                 for k in ("entry", "exit") if t.get(k) and t[k]["price"] is not None])


def strat_qty_dec(s):
    return _q90([TX.decimals(t["qty"]) for t in s["trades"] if t.get("qty")])


def instrument(strats):
    """Black-box instrument metadata per symbol from the exports:
    {symbol: (mincontract decimals or None, mintick decimals)}.
    mintick: the most common 90th-percentile price precision over the symbol's strategies;
    mincontract: the largest 90th-percentile quantity precision over its v6 strategies
    (v6 floors quantities to syminfo.mincontract)."""
    by = {}
    for s in strats:
        by.setdefault(s["row"]["Symbol"], []).append(s)
    out = {}
    for sym, ss in by.items():
        pd_ = [d for d in (strat_price_dec(s) for s in ss) if d is not None]
        qd = [strat_qty_dec(s) for s in ss]
        qd = [d for d in qd if d is not None and 0 < d < 9]
        # mintick: the most common per-strategy precision (one strategy whose fills happen to
        # be whole numbers -- ZmAd0aMi on COINBASE:BTCUSD -- must not coarsen the whole symbol)
        from collections import Counter
        pc = Counter(pd_).most_common()
        pt = max(d for d, n in pc if n == pc[0][1]) if pc else 2
        out[sym] = (max(qd) if qd else None, pt)
    return out


def infer_chart_tf(s, ptf):
    """Black-box: the export's Timeframe column is sometimes not the chart the report was
    taken on (aZu9nEeK: '4H' but 1511/1528 fills at whole minutes).  For 24/7 symbols (no
    session anchor), when most fill times are off the stated bar grid, the chart timeframe
    is the gcd of the fill times (a 3m chart puts ~80% of fills off a 15m grid)."""
    import math
    if ptf[-1] in "WMS" or TD.session_anchor(s["row"]["Symbol"]):
        return ptf
    span = TD.tf_ms(ptf)
    ts = [t[k]["time"] for t in s["trades"] for k in ("entry", "exit")
          if k in t and t[k].get("time") and not t.get("open")]
    if len(ts) < 10:
        return ptf
    off = sum(1 for x in ts if x % span)
    if off / len(ts) <= 0.5:
        # ... or coarser than stated (Y41VPgEV '1H', 5f6Y0HS9 '1D': every fill on a Monday
        # 00:00 UTC = weekly bars; all fills at 00:00 UTC on an intraday chart = daily bars)
        day, week = 86_400_000, 7 * 86_400_000
        # (>= 98%: a realtime close on the last, still-open bar can fall off the grid)
        if span < week and sum((x - 4 * day) % week == 0 for x in ts) >= 0.98 * len(ts):
            return "W"
        if span < day and sum(x % day == 0 for x in ts) >= 0.98 * len(ts):
            return "D"
        return ptf
    g = 0
    for x in ts:
        g = math.gcd(g, x)
    if g < 60_000 or g >= span or span % g:
        return ptf
    return str(g // 60_000)


def exchange_tz(symbol):
    a = TD.session_anchor(symbol)
    if a:
        return a[0]
    ex = symbol.split(":")[0]
    return {"HNX": "Asia/Ho_Chi_Minh", "TFEX": "Asia/Bangkok"}.get(ex, "Etc/UTC")


def run_one(job):
    s, inst, warmup, fetch_ok = job
    row = s["row"]
    sid = s["id"]
    res = {"id": sid, "batch": s["batch"], "name": row["Strategy name"], "symbol": row["Symbol"],
           "tf": row["Timeframe"], "tv_trades": sum(1 for t in s["trades"] if not t.get("open"))}
    try:
        src = open(s["src_path"], encoding="utf-8").read()
    except OSError as e:
        res.update(status="no-source", error=str(e))
        return res
    from pine2py import load_script
    from pine2py.runtime import Engine, SymbolInfo, load_csv
    try:
        from fetch_libs import resolver as lib_resolver
        Script = load_script(src, sid, libs=lib_resolver)
    except Exception as e:      # noqa: BLE001
        res.update(status="transpile-fail", error=f"{type(e).__name__}: {e}"[:300])
        return res
    res["transpiled"] = True
    ptf = TX.tf_to_pine(row["Timeframe"])
    itf = infer_chart_tf(s, ptf)
    if itf != ptf:
        res["note"] = f"export timeframe {row['Timeframe']} contradicted by trade times; chart run on {itf}"
        res["tf_inferred"] = itf
        ptf = itf
    start, end = TX.parse_dt(row["Date range start full"]), TX.parse_dt(row["Date range end full"])
    if s.get("aligned") and s["range"][0]:
        start, end = s["range"]
    tvt = [t for t in s["trades"] if t.get("entry") and t["entry"].get("time")]
    if start is None and tvt:
        # range start missing from the export: 300 bars before TV's first entry
        start = min(t["entry"]["time"] for t in tvt) - 300 * TD.tf_ms(TX.tf_to_pine(row["Timeframe"]))
        res["note"] = "range start missing in export; inferred"
    if end is None and tvt:
        end = max((t["exit"].get("time") or t["entry"]["time"]) for t in tvt)
    rs = TD.resolve(row["Symbol"])
    res["tier"] = rs[0] if rs else "none"
    if not fetch_ok and rs:
        pass
    span = TD.tf_ms(ptf)
    d = TD.fetch(row["Symbol"], ptf, start - warmup * span, end) if rs else {"error": "no public source"}
    if "error" in d:
        res.update(status="no-data", error=d["error"])
        return res
    res.update(data_source=f"{d['source']}:{d['ticker']}:{d['native_tf']}->{ptf}", data_note=d["note"])
    if os.environ.get("TV_FETCH_ONLY"):
        res.update(status="fetched")
        return res
    bars = load_csv(d["path"])
    qd, pdp = inst.get(row["Symbol"], (None, 2))
    mintick = 10.0 ** -pdp
    # Black-box (TgXEkOq4, BITSTAMP:BTCUSD 5m, tick 1): stop levels built from highs/lows match TV
    # only with the feed's full precision (79675.27 + 50 -> buy stop 79726), while every fill is
    # quoted on the tick grid.  So by default the script sees raw feed prices and the broker
    # rounds fills (round_fills); TV_ROUND_OHLC=1 restores the old rounded-feed mode.
    rdec = max(pdp, strat_price_dec(s) or 0)
    from decimal import Decimal, ROUND_HALF_UP
    qz = Decimal(1).scaleb(-rdec)
    rnd = lambda v: float(Decimal(repr(v)).quantize(qz, rounding=ROUND_HALF_UP))
    raw_ohlc = not os.environ.get("TV_ROUND_OHLC")
    if not raw_ohlc:
        for b in bars:
            b.open, b.high, b.low, b.close = rnd(b.open), rnd(b.high), rnd(b.low), rnd(b.close)
    ex, _, tk = row["Symbol"].partition(":")
    # quantity step at report time: this report's own precision when it shows fractional
    # quantities, else the symbol's (the step has changed over time for some symbols)
    sq = strat_qty_dec(s)
    if sq is not None and 0 < sq < 9:
        qd = sq
    elif qd is None and sq == 0 and (TX.chart_overrides(row).get("default_qty_type") or "") in (
            "percent_of_equity", "cash") and len([t for t in s["trades"] if t.get("qty")]) >= 5:
        # equity/cash-sized orders that are always whole numbers: the instrument trades in
        # whole units (stocks, futures: syminfo.mincontract = 1)
        qd = 0
    mc = 10.0 ** -qd if qd is not None else None
    if qd == 0 and (TX.chart_overrides(row).get("default_qty_type") or "") in ("percent_of_equity", "cash"):
        # equity-sized whole quantities that are all multiples of 10^k (k>=1) over >=10 trades:
        # the contract step is 10^k (JVpFeVLc: low-priced token traded in lots of 100)
        qs = [t["qty"] for t in s["trades"] if t.get("qty")]
        k = 0
        while len(qs) >= 10 and k < 6 and all(abs(q / 10 ** (k + 1) - round(q / 10 ** (k + 1))) < 1e-9 for q in qs):
            k += 1
        if k:
            mc = float(10 ** k)
    sym = SymbolInfo(ticker=tk, prefix=ex, timezone=exchange_tz(row["Symbol"]), mintick=mintick, timeframe=ptf,
                     mincontract=mc)
    ov = TA.broker_overrides(s) if s.get("aligned") else TX.chart_overrides(row)
    res["mintick"], res["mincontract"] = mintick, sym.mincontract
    res["overrides"] = ov
    res["bars"] = len(bars)
    res["first_bar"] = bars[0].time if bars else None
    exp_bars = (end - start) // span + 1
    res["bar_coverage"] = round(sum(1 for b in bars if start <= b.time <= end) / max(exp_bars, 1), 3)

    def loader(symbol, tf=None):
        full = row["Symbol"] if symbol is None else (symbol if ":" in symbol else f"{ex}:{symbol}")
        pre = tf and (tf[-1:] in "DWM" or (not os.environ.get("TV_NO_HTF_PREHIST") and TD.tf_ms(tf) > span))
        dd = TD.fetch(full, tf or ptf, start - warmup * span - 400 * TD.tf_ms(tf or ptf) if pre else bars[0].time, end)
        if "error" in dd:
            raise NotImplementedError(f"request.security(): no public data for {full!r} {tf or ''}: {dd['error']}")
        return load_csv(dd["path"])
    t0 = time.time()
    try:
        if raw_ohlc:
            ov["round_fills"] = True
        fx_fn, acct = None, None
        chart_ccy = TD._split_quote(tk[:-2] if tk.endswith(".P") else tk)[1]
        rep = (row.get("Report currency") or "").strip()
        if s.get("aligned"):
            rep = TA.account_currency(s) or ""
        if chart_ccy and rep and rep not in ("NONE", chart_ccy):
            acct = rep
            rates, how = TD.fx_daily(chart_ccy, rep, start - warmup * span, end)
            if rates is None:
                res["fx_note"] = f"{chart_ccy}->{rep}: {how}"
            else:
                res["fx_note"] = f"{chart_ccy}->{rep} ({how})"
                days = sorted(rates)
                import bisect

                def fx_fn(t, _r=rates, _d=days):
                    # previous daily value (TV manual, Strategies / Currency)
                    i = bisect.bisect_left(_d, t // 86_400_000) - 1
                    return _r[_d[i]] if i >= 0 else None
        inputs, flags = None, {}
        if s.get("aligned"):
            inputs, unm = TA.map_inputs(s, getattr(Script, "INPUTS", []))
            flags = TA.engine_flags(s)
            res["inputs_mapped"] = len(inputs)
            res["inputs_unmapped"] = unm
        eng = Engine(Script, sym, inputs=inputs, data_loader=loader, trade_start=start if warmup else None,
                     fx_rate=fx_fn, account_currency=acct, **flags, **ov)
        if not s.get("aligned"):
            _infer_date_inputs(eng.ctx, s, start, end, res, span)
        eng.run(bars)
    except Exception as e:      # noqa: BLE001
        tb = traceback.extract_tb(e.__traceback__)
        where = next((f"{fr.name}:{fr.lineno}" for fr in reversed(tb)), "")
        res.update(status="runtime-error", error=f"{type(e).__name__}: {e} @{where}"[:300])
        return res
    res["secs"] = round(time.time() - t0, 1)
    ours = [{"dir": t.direction, "et": t.entry_time, "xt": t.exit_time, "ep": t.entry_price, "xp": t.exit_price,
             "qty": t.qty, "pnl": t.net_pnl, "es": t.entry_comment or t.entry_id,
             "xs": t.exit_comment or t.exit_signal} for t in eng.trades()]
    res.update(compare(s["trades"], ours, mintick, start, end))
    if os.environ.get("TV_SINCE"):
        res["tv_trades_all"], res["tv_trades"] = res.get("tv_trades"), res["tv_scope"]
    # same comparison restricted to TV trades inside our data (after 100 warm-up bars) --
    # approx sources (Yahoo intraday, ...) often cover only the recent part of the report
    if bars and res.get("bar_coverage", 1) < 0.98:
        c0, c1 = bars[0].time + 100 * span, bars[-1].time
        tv_in = [t for t in s["trades"] if t.get("entry") and t["entry"]["time"] and t["entry"]["time"] >= c0
                 and (t.get("open") or (t["exit"]["time"] or 0) <= c1)]
        cc = compare(tv_in, [o for o in ours if o["et"] >= c0], mintick, start, end)
        res.update(cov_tv_trades=sum(1 for t in tv_in if not t.get("open")), cov_matched_full=cc["matched_full"],
                   cov_matched_near=cc["matched_near"], cov_matched_time=cc["matched_time"])
    res["status"] = "ok"
    return res


_START_RE = __import__("re").compile(r"start|from|begin|since|开始|開始|起", __import__("re").I)
_STOP_RE = __import__("re").compile(r"stop|end|until|to\b|finish|结束|結束", __import__("re").I)


def _infer_date_inputs(ctx, s, start, end, res, span):
    """Strategy inputs are not in the export.  A date input (a timestamp default whose
    name/title reads start/from or stop/end) whose default excludes TV's own trades was
    evidently changed by the author: set it just before the first TV signal bar (start) or
    after the report's end (stop)."""
    tvc = [t for t in s["trades"] if t.get("entry") and t["entry"]["time"]]
    if not tvc:
        return
    first = min(t["entry"]["time"] for t in tvc)
    last = max((t["exit"]["time"] or t["entry"]["time"]) for t in tvc)
    orig = ctx.inp
    changed = res.setdefault("inferred_inputs", {})

    def inp(index, default, var=None, title=None, source=None):
        v = orig(index, default, var=var, title=title, source=source)
        if v is default and isinstance(default, (int, float)) and not isinstance(default, bool) \
                and 9.4e11 < default < 2.6e12:
            name = f"{var or ''} {title or ''}"
            if _START_RE.search(name) and default > first:
                v = first - span
            elif _STOP_RE.search(name) and default < last:
                v = end + 86_400_000
            if v is not default:
                changed[title or var or str(index)] = v
        return v
    ctx.inp = inp


def compare(tv, ours, mintick, start, end):
    tvc = [t for t in tv if not t.get("open") and t.get("entry") and t.get("exit") and t["entry"]["time"]]
    since = int(os.environ.get("TV_SINCE") or 0)
    if since:       # --since: scoring window only
        tvc = [t for t in tvc if t["entry"]["time"] >= since]
        ours = [o for o in ours if o["et"] >= since]
    ours = [o for o in ours if o["xt"] <= end + 1]
    ours.sort(key=lambda o: (o["et"], o["xt"]))
    tvs = sorted(tvc, key=lambda t: (t["entry"]["time"], t["exit"]["time"]))
    ptol = mintick * 0.51 + 1e-9

    def key(t):
        return (t["dir"], t["entry"]["time"], t["exit"]["time"])
    pool = {}
    for o in ours:
        pool.setdefault((o["dir"], o["et"], o["xt"]), []).append(o)
    n_time = n_price = n_full = n_sig = n_near = n_price1 = 0
    first_div = None
    reasons = Counter()
    qr, pdt = [], []
    first = {}        # first divergence of each kind: index, prior trades all fully matched?
    clean = True   # diagnostics: tv/ours qty ratio; entry/exit price diff in ticks
    for i, t in enumerate(tvs):
        c = pool.get(key(t))
        if not c:
            if first_div is None:
                first_div = {"i": i, "tv": _fmt_tv(t), "ours": _fmt_o(ours[i]) if i < len(ours) else None}
            reasons["time"] += 1
            if "time" not in first:
                first["time"] = {"i": i, "clean_before": clean, "tv": _fmt_tv(t)}
            clean = False
            continue
        # prefer the candidate with the closest qty
        c.sort(key=lambda o: abs(o["qty"] - (t["qty"] or 0)))
        o = c.pop(0)
        n_time += 1
        pe = abs(o["ep"] - t["entry"]["price"]) <= ptol and abs(o["xp"] - t["exit"]["price"]) <= ptol
        qok = t["qty"] is not None and abs(o["qty"] - t["qty"]) <= 1e-9 + 1e-6 * abs(t["qty"])
        pnl_ok = t["pnl"] is not None and abs(o["pnl"] - t["pnl"]) <= max(1e-6, 2e-4 * abs(t["pnl"]), 1e-4 * abs(o["qty"] * o["xp"]) * 0.01)
        sig = o["es"] == t["entry"]["signal"] and o["xs"] == t["exit"]["signal"]
        # "near" match: same bars, prices within one tick, qty within 0.1 %, P&L within 1 %
        # (or one tick x qty).  Separates last-digit feed / level noise from real logic errors.
        p1 = abs(o["ep"] - t["entry"]["price"]) <= 2 * ptol and abs(o["xp"] - t["exit"]["price"]) <= 2 * ptol
        q1 = t["qty"] is not None and abs(o["qty"] - t["qty"]) <= 1e-9 + 1e-3 * abs(t["qty"])
        n1 = t["pnl"] is not None and abs(o["pnl"] - t["pnl"]) <= max(1e-6, 1e-2 * abs(t["pnl"]), 2.1 * mintick * abs(t["qty"] or 0))
        if t["qty"] and o["qty"]:
            qr.append(t["qty"] / o["qty"])
        if mintick:
            pdt.append((round((o["ep"] - t["entry"]["price"]) / mintick), round((o["xp"] - t["exit"]["price"]) / mintick)))
        n_near += p1 and q1 and n1
        n_price += pe
        n_price1 += p1      # time + prices within one tick, qty/P&L ignored
        n_full += pe and qok and pnl_ok
        n_sig += sig
        kind = None if (pe and qok and pnl_ok) else ("price" if not pe else "qty" if not qok else "pnl")
        if kind and kind not in first:
            first[kind] = {"i": i, "clean_before": clean, "tv": _fmt_tv(t), "ours": _fmt_o(o)}
        clean = clean and kind is None
        if not pe:
            reasons["price1tick" if p1 else "price"] += 1
        elif not qok:
            reasons["qty"] += 1
        elif not pnl_ok:
            reasons["pnl"] += 1
        if not sig:
            reasons["signal"] += 1
        if first_div is None and not (pe and qok and pnl_ok):
            first_div = {"i": i, "tv": _fmt_tv(t), "ours": _fmt_o(o)}
    n = len(tvs)
    # signal alignment: TV trades whose (direction, entry bar time) also opens one of ours
    # (multiset, independent of exits, prices and quantities)
    oe = Counter((o["dir"], o["et"]) for o in ours)
    n_entry = 0
    for t in tvs:
        k = (t["dir"], t["entry"]["time"])
        if oe[k] > 0:
            oe[k] -= 1
            n_entry += 1
    return {"ours_trades": len(ours), "tv_scope": n, "matched_entry": n_entry,
            "entry_pct": round(100 * n_entry / n, 1) if n else (100.0 if not ours else 0.0),
            "matched_time": n_time, "matched_price": n_price, "matched_price1": n_price1, "matched_full": n_full,
            "matched_signal": n_sig, "match_pct": round(100 * n_full / n, 1) if n else (100.0 if not ours else 0.0),
            "time_pct": round(100 * n_time / n, 1) if n else (100.0 if not ours else 0.0),
            "matched_near": n_near, "near_pct": round(100 * n_near / n, 1) if n else (100.0 if not ours else 0.0),
            "first_div": first_div, "reasons": dict(reasons),
            "qty_ratio": _qty_ratio_summary(qr), "price_ticks": Counter(pdt).most_common(4), "first_by_kind": first}


def _qty_ratio_summary(qr):
    if not qr:
        return None
    qs = sorted(qr)
    return {"median": round(qs[len(qs) // 2], 6), "p10": round(qs[len(qs) // 10], 6), "p90": round(qs[9 * len(qs) // 10], 6)}


def _ts(ms):
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(ms / 1000))


def _fmt_tv(t):
    return (f"{'L' if t['dir'] > 0 else 'S'} {_ts(t['entry']['time'])} {t['entry']['price']} [{t['entry']['signal']}] -> "
            f"{_ts(t['exit']['time'])} {t['exit']['price']} [{t['exit']['signal']}] q={t['qty']} pnl={t['pnl']}")


def _fmt_o(o):
    return (f"{'L' if o['dir'] > 0 else 'S'} {_ts(o['et'])} {o['ep']} [{o['es']}] -> {_ts(o['xt'])} {o['xp']} "
            f"[{o['xs']}] q={o['qty']:.8g} pnl={o['pnl']:.6g}")


def _worker(job, q):
    try:
        q.put(run_one(job))
    except Exception as e:      # noqa: BLE001
        q.put({"id": job[0]["id"], "status": "harness-error", "error": f"{type(e).__name__}: {e}"[:300]})


def run_with_timeout(job, timeout):
    """Each strategy runs in a fresh interpreter (`--one ID`) so a hang or crash is isolated."""
    import subprocess, tempfile
    sid = job[0]["id"]
    tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False).name
    cmd = [sys.executable, os.path.abspath(__file__), "--one", sid, "--out", tmp, "--warmup", str(job[2])] + \
        (["--batch4"] if BATCH4 else ["--aligned"] if ALIGNED else [])
    r = None
    try:
        cp = subprocess.run(cmd, timeout=timeout, capture_output=True, text=True)
        if os.path.getsize(tmp):
            r = json.load(open(tmp))
        else:
            r = {"id": sid, "status": "crashed", "error": (cp.stderr or "")[-300:]}
    except subprocess.TimeoutExpired:
        r = {"id": sid, "status": "timeout", "error": f"timeout {timeout}s"}
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    s = job[0]
    r.setdefault("batch", s["batch"]); r.setdefault("name", s["row"]["Strategy name"])
    r.setdefault("symbol", s["row"]["Symbol"]); r.setdefault("tf", s["row"]["Timeframe"])
    r.setdefault("tier", (TD.resolve(s["row"]["Symbol"]) or ("none",))[0])
    r.setdefault("tv_trades", sum(1 for t in s["trades"] if not t.get("open")))
    with open(os.path.join(RES, r["id"] + ".json"), "w") as f:
        json.dump(r, f, indent=1, ensure_ascii=False)
    return r


def load_strats():
    return TA.load_aligned() if ALIGNED else TX.load_batches()


def _agg(rs):
    ok = [r for r in rs if r.get("status") == "ok"]
    tvn = sum(r["tv_trades"] for r in ok)
    f = lambda k: sum(r.get(k, r["matched_full"]) or 0 for r in ok)
    pct = lambda n: 100 * n / tvn if tvn else 0.0
    return {"n": len(rs), "ok": len(ok), "tv": tvn, "full": pct(f("matched_full")), "near": pct(f("matched_near")),
            "time": pct(f("matched_time")),
            "p100": sum(1 for r in ok if r["matched_full"] == r["tv_trades"] and r["ours_trades"] == r["tv_trades"]),
            "n98": sum(1 for r in ok if (r.get("near_pct") or 0) >= 98)}


def report_aligned():
    """REPORT_aligned.md: the v2 aligned dataset (snapshot inputs + properties) vs the same
    strategies' unaligned results (tests/tv_validation/results)."""
    rs = [json.load(open(os.path.join(RES, f))) for f in sorted(os.listdir(RES)) if f.endswith(".json")]
    old_dir = os.path.join(ROOT, "tests", "tv_validation", "results")
    before = {}
    for r in rs:
        p = os.path.join(old_dir, r["id"] + ".json")
        if os.path.exists(p):
            before[r["id"]] = json.load(open(p))
    cols = ["id", "batch", "tier", "status", "symbol", "tf", "tv_trades", "ours_trades", "matched_time",
            "matched_full", "matched_near", "match_pct", "near_pct", "time_pct", "data_source", "error", "name"]
    with open(os.path.join(OUT, "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        for r in sorted(rs, key=lambda r: (-(r.get("match_pct") or -1), r["id"])):
            w.writerow(r)
    A, B = _agg(rs), _agg([before[r["id"]] for r in rs if r["id"] in before])
    L = ["# pine2py vs TradingView: aligned dataset (v2)", "",
         f"Generated {time.strftime('%Y-%m-%d %H:%M')} (Asia/Taipei) by `tools/tv_validate.py --aligned`. "
         "126 Binance/Coinbase strategies whose trades, inputs and Strategy properties come from the same "
         "report snapshot; every input is set to its report value and every property to the snapshot value. "
         "*Before* = the same strategies run with source defaults and the old export columns "
         "(tests/tv_validation/results).  Match definitions as in REPORT.md.", "",
         "| run | strategies | run ok | TV trades | full % | near % | time % | 100 % | near >= 98 % |",
         "|---|---|---|---|---|---|---|---|---|"]
    for name, x in (("before (unaligned)", B), ("after (aligned)", A)):
        L.append(f"| {name} | {x['n']} | {x['ok']} | {x['tv']} | {x['full']:.1f} | {x['near']:.1f} | {x['time']:.1f} | "
                 f"{x['p100']} | {x['n98']} |")
    L += ["", "Status counts: " + ", ".join(f"{k}={v}" for k, v in Counter(r.get("status") for r in rs).most_common()), ""]
    L += ["## Per strategy (before -> after)", "",
          "| id | batch | symbol tf | status | TV | ours | full | near | time | unmapped inputs | first divergence / error |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    def ba(r, k):
        b = before.get(r["id"], {}).get(k)
        return f"{'' if b is None else b} -> {r.get(k, '')}"
    for r in sorted(rs, key=lambda r: (-(r.get("match_pct") or -1), r["id"])):
        fd = r.get("first_div")
        note = r.get("error") or (f"#{fd['i']}: TV {fd['tv']} / ours {fd['ours']}" if fd else "")
        um = r.get("inputs_unmapped") or []
        L.append(f"| {r['id']} | {r.get('batch')} | {r['symbol']} {r['tf']} | {r.get('status')} | {r.get('tv_trades')} | "
                 f"{r.get('ours_trades', '')} | {ba(r, 'match_pct')} | {ba(r, 'near_pct')} | {ba(r, 'time_pct')} | "
                 f"{len(um)} | {str(note).replace('|', '/')[:220]} |")
    L += ["", "## Unmapped inputs", ""]
    for r in sorted(rs, key=lambda r: r["id"]):
        if r.get("inputs_unmapped"):
            L.append(f"- **{r['id']}**: " + "; ".join(x.replace("|", "/") for x in r["inputs_unmapped"]))
    notes = os.path.join(OUT, "NOTES.md")       # hand-written before/after + fixes, kept across runs
    if os.path.exists(notes):
        L += ["", open(notes).read().rstrip()]
    open(os.path.join(OUT if os.environ.get("TV_OUT") else os.path.join(ROOT, "tests", "tv_validation"), "REPORT_aligned.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L[:8]))


def report_batch4():
    """REPORT_batch4.md: Kevin's batch 4 (50 BTC/ETH strategies, snapshot-aligned), numbers
    for these 50 only.  Loser classes come from batch4/classes.json (hand-verified)."""
    rs = [json.load(open(os.path.join(RES, f))) for f in sorted(os.listdir(RES)) if f.endswith(".json")]
    cp = os.path.join(OUT, "classes.json")
    cls = json.load(open(cp)) if os.path.exists(cp) else {}
    cols = ["id", "status", "symbol", "tf", "tv_trades", "ours_trades", "matched_entry", "matched_time",
            "matched_full", "matched_near", "entry_pct", "match_pct", "near_pct", "time_pct", "data_source", "error", "name"]
    with open(os.path.join(OUT, "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        for r in sorted(rs, key=lambda r: (-(r.get("match_pct") or -1), r["id"])):
            w.writerow(r)
    ok = [r for r in rs if r.get("status") == "ok"]
    tr = [r for r in rs if r.get("transpiled")]
    tvn = sum(r["tv_trades"] for r in ok)
    tv_all = sum(r.get("tv_trades") or 0 for r in rs)
    S = lambda k: sum(r.get(k) or 0 for r in ok)
    pc = lambda n, d: 100 * n / d if d else 0.0
    p100 = sum(1 for r in ok if r["matched_full"] == r["tv_trades"] and r["ours_trades"] == r["tv_trades"])
    n98 = sum(1 for r in ok if (r.get("near_pct") or 0) >= 98)
    e90 = sum(1 for r in ok if (r.get("entry_pct") or 0) >= 90)
    L = ["# pine2py vs TradingView: batch 4 (50 BTC/ETH strategies)", "",
         f"Generated {time.strftime('%Y-%m-%d %H:%M')} (Asia/Taipei) by `tools/tv_validate.py --batch4`. "
         "Source: /workspace/tv_export/v3_6c0346dc/tradingview_strategies_batch4 (alignment_criteria.txt: trades, "
         "inputs and Strategy properties from the same published report snapshot; no truncated lists). Every input "
         "is set to its report value, every property to the snapshot value, and the backtest window to the report's "
         "date range (report_settings.dateRange.backtest). All numbers below are for these 50 strategies only.", "",
         "Definitions (per closed TV trade; open trades excluded):",
         "- **signal alignment** = TV trades for which one of our trades opens in the same direction on the same "
         "entry bar (multiset match on direction + entry time; exits, prices and quantities ignored).",
         "- **time** = direction + entry bar + exit bar match; **full** = time match plus entry/exit price within "
         "½ tick, quantity and net P&L; **near** = ±1 tick, 0.1 % qty, 1 % P&L.",
         "- **transpiled** = the Pine source converts to Python and imports; **run ok** = it ran on public price "
         "data for the report's symbol/timeframe/window.", "",
         "## Summary (batch 4 only)", "",
         "| strategies | transpiled | run ok | TV trades (all) | TV trades (run ok) | signal alignment % | time % | full % | near % | 100 % | near >= 98 % | signal >= 90 % |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|",
         f"| {len(rs)} | {len(tr)} | {len(ok)} | {tv_all} | {tvn} | {pc(S('matched_entry'), tvn):.1f} | "
         f"{pc(S('matched_time'), tvn):.1f} | {pc(S('matched_full'), tvn):.1f} | {pc(S('matched_near'), tvn):.1f} | "
         f"{p100} | {n98} | {e90} |", "",
         "Success rate (strategies): transpile " + f"{len(tr)}/{len(rs)} ({pc(len(tr), len(rs)):.0f} %), run "
         f"{len(ok)}/{len(rs)} ({pc(len(ok), len(rs)):.0f} %), 100 % trade match {p100}/{len(rs)}, signal alignment "
         f">= 90 % {e90}/{len(rs)}.", "",
         "Status counts: " + ", ".join(f"{k}={v}" for k, v in Counter(r.get("status") for r in rs).most_common()), ""]
    if cls:
        agg = {}
        for r in rs:
            miss = (r.get("tv_trades") or 0) - ((r.get("matched_full") or 0) if r.get("status") == "ok" else 0)
            if miss <= 0:
                continue
            c = cls.get(r["id"], {}).get("class", "unclassified")
            a = agg.setdefault(c, [0, 0, []])
            a[0] += 1; a[1] += miss; a[2].append(f"{r['id']} ({miss})")
        tot = sum(a[1] for a in agg.values())
        L += ["## Remaining unmatched trades by cause", "",
              "| class | strategies | unmatched TV trades | share | strategies (unmatched) |", "|---|---|---|---|---|"]
        for c, a in sorted(agg.items(), key=lambda x: -x[1][1]):
            L.append(f"| {c} | {a[0]} | {a[1]} | {pc(a[1], tot):.0f} % | {', '.join(a[2])} |")
        L.append("")
    L += ["## Per strategy", "",
          "| id | symbol tf | status | TV | ours | signal | time | full | near | class | first divergence / error |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rs, key=lambda r: (-(r.get("match_pct") or -1), -(r.get("entry_pct") or -1), r["id"])):
        fd = r.get("first_div")
        note = r.get("error") or (f"#{fd['i']}: TV {fd['tv']} / ours {fd['ours']}" if fd else "")
        c = cls.get(r["id"], {})
        cn = (c.get("class", "") + (": " + c["why"] if c.get("why") else "")) if c else ""
        L.append(f"| {r['id']} | {r['symbol']} {r['tf']}{' (run ' + r['tf_inferred'] + ')' if r.get('tf_inferred') else ''} | "
                 f"{r.get('status')} | {r.get('tv_trades')} | {r.get('ours_trades', '')} | {r.get('entry_pct', '')} | "
                 f"{r.get('time_pct', '')} | {r.get('match_pct', '')} | {r.get('near_pct', '')} | {cn.replace('|', '/')} | "
                 f"{str(note).replace('|', '/')[:200]} |")
    L += ["", "## Unmapped inputs", ""]
    for r in sorted(rs, key=lambda r: r["id"]):
        if r.get("inputs_unmapped"):
            L.append(f"- **{r['id']}**: " + "; ".join(x.replace("|", "/") for x in r["inputs_unmapped"]))
    dst = OUT if os.environ.get("TV_OUT") else os.path.join(ROOT, "tests", "tv_validation")
    notes = os.path.join(OUT, "NOTES.md")       # hand-written before/after + fixes, kept across runs
    if os.path.exists(notes):
        L += ["", open(notes).read().rstrip()]
    open(os.path.join(dst, "REPORT_batch4.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L[13:17]))


def report():
    if BATCH4:
        return report_batch4()
    if ALIGNED:
        return report_aligned()
    rs = [json.load(open(os.path.join(RES, f))) for f in sorted(os.listdir(RES)) if f.endswith(".json")]
    cols = ["id", "batch", "tier", "status", "symbol", "tf", "tv_trades", "ours_trades", "matched_time",
            "matched_price", "matched_full", "matched_near", "matched_signal", "match_pct", "near_pct", "time_pct", "bar_coverage", "data_source",
            "error", "name"]
    with open(os.path.join(OUT, "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        for r in sorted(rs, key=lambda r: (r.get("tier", ""), -r.get("match_pct", -1), r["id"])):
            w.writerow(r)
    L = ["# pine2py vs TradingView Strategy Tester exports", "",
         f"Generated {time.strftime('%Y-%m-%d %H:%M')} (Asia/Taipei) by `tools/tv_validate.py`. "
         "Ground truth: Kevin's TradingView exports (3 batches, 300 strategies). A trade *matches* when direction, "
         "entry/exit bar time, entry/exit price (±½ tick), quantity and net P&L agree; *near* allows ±1 tick, 0.1 % qty, 1 % P&L "
         "(last-digit feed/level noise and its equity cascade).", ""]
    L.append(f"Transpiled: {sum(1 for r in rs if r.get('transpiled'))}/{len(rs)}")
    L.append("")
    L.append("| tier | strategies | run ok | TV trades | time-matched | fully matched | trade match % | near match % | strategies 100% |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    cov_lines = ["", "Restricted to TV trades inside our data coverage (after 100 warm-up bars):", "",
                 "| tier | TV trades covered | time-matched | fully matched | near matched |", "|---|---|---|---|---|"]
    for tier in ("exact", "approx", "none"):
        g = [r for r in rs if r.get("tier") == tier]
        ok = [r for r in g if r.get("status") == "ok"]
        tvn = sum(r["tv_trades"] for r in ok)
        mt = sum(r["matched_time"] for r in ok)
        mf = sum(r["matched_full"] for r in ok)
        mn = sum(r.get("matched_near", r["matched_full"]) for r in ok)
        perfect = sum(1 for r in ok if r["matched_full"] == r["tv_trades"] and r["ours_trades"] == r["tv_trades"])
        L.append(f"| {tier} | {len(g)} | {len(ok)} | {tvn} | {mt} | {mf} | {100 * mf / tvn if tvn else 0:.1f} | {100 * mn / tvn if tvn else 0:.1f} | {perfect} |")
        ctv = sum(r.get("cov_tv_trades", r["tv_trades"]) for r in ok)
        cmf = sum(r.get("cov_matched_full", r["matched_full"]) for r in ok)
        cmn = sum(r.get("cov_matched_near", r.get("matched_near", r["matched_full"])) for r in ok)
        cmt = sum(r.get("cov_matched_time", r["matched_time"]) for r in ok)
        cov_lines.append(f"| {tier} | {ctv} | {cmt} ({100 * cmt / ctv if ctv else 0:.1f} %) | {cmf} ({100 * cmf / ctv if ctv else 0:.1f} %) | "
                         f"{cmn} ({100 * cmn / ctv if ctv else 0:.1f} %) |")
    L += cov_lines
    L += ["", "Per batch (all tiers):", "",
          "| batch | strategies | transpiled | run ok | TV trades | full % | near % | time % | strategies 100% |",
          "|---|---|---|---|---|---|---|---|---|"]
    for b in sorted({r.get("batch") for r in rs if r.get("batch")}):
        g = [r for r in rs if r.get("batch") == b]
        ok = [r for r in g if r.get("status") == "ok"]
        tvn = sum(r["tv_trades"] for r in ok) or 1
        pf = sum(1 for r in ok if r["matched_full"] == r["tv_trades"] and r["ours_trades"] == r["tv_trades"])
        L.append(f"| {b} | {len(g)} | {sum(1 for r in g if r.get('transpiled'))} | {len(ok)} | {sum(r['tv_trades'] for r in ok)} | "
                 f"{100 * sum(r['matched_full'] for r in ok) / tvn:.1f} | "
                 f"{100 * sum(r.get('matched_near', r['matched_full']) for r in ok) / tvn:.1f} | "
                 f"{100 * sum(r['matched_time'] for r in ok) / tvn:.1f} | {pf} |")
    L += ["", "Status counts: " + ", ".join(f"{k}={v}" for k, v in Counter(r.get("status") for r in rs).most_common()), ""]
    L += ["## Per strategy", "", "| id | tier | symbol tf | status | TV | ours | full | near | time | first divergence / error |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rs, key=lambda r: (r.get("tier", ""), -(r.get("match_pct") or -1), r["id"])):
        fd = r.get("first_div")
        note = r.get("error") or (f"#{fd['i']}: TV {fd['tv']} / ours {fd['ours']}" if fd else "")
        L.append(f"| {r['id']} | {r.get('tier')} | {r['symbol']} {r['tf']} | {r.get('status')} | {r.get('tv_trades')} | "
                 f"{r.get('ours_trades', '')} | {r.get('match_pct', '')} | {r.get('near_pct', '')} | {r.get('time_pct', '')} | "
                 f"{str(note).replace('|', '/')[:260]} |")
    open(os.path.join(OUT, "REPORT.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L[:14]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids")
    ap.add_argument("--tier")
    ap.add_argument("--batch", help="comma list of batches (b1,b2,b3)")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--warmup", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--status", help="only re-run strategies whose last status/match is in this set (e.g. bad)")
    ap.add_argument("--one")
    ap.add_argument("--out")
    ap.add_argument("--aligned", action="store_true", help="v2 aligned dataset (tests/tv_validation/aligned)")
    ap.add_argument("--batch4", action="store_true", help="batch 4 aligned dataset (tests/tv_validation/batch4)")
    ap.add_argument("--since", help="score only TV trades (and ours) entered at/after YYYY-MM-DD (UTC); use with TV_OUT")
    a = ap.parse_args()
    if a.since:
        # scoring window only (the backtest still runs over the report's full date range, so
        # equity/position state carries in from earlier history); passed to --one children via env
        os.environ["TV_SINCE"] = str(int(datetime.datetime.strptime(a.since, "%Y-%m-%d")
                                         .replace(tzinfo=datetime.timezone.utc).timestamp() * 1000))
    if a.one:
        strats = load_strats()
        inst = instrument(TX.load_batches() + strats if ALIGNED else strats)
        s = next(x for x in strats if x["id"] == a.one)
        try:
            r = run_one((s, inst, a.warmup, True))
        except Exception as e:      # noqa: BLE001
            r = {"id": a.one, "status": "harness-error", "error": f"{type(e).__name__}: {e}"[:300]}
        json.dump(r, open(a.out, "w"), ensure_ascii=False, default=str)
        return
    if a.report_only:
        return report()
    strats = load_strats()
    inst = instrument(TX.load_batches() + strats if ALIGNED else strats)
    if a.ids:
        ids = set(a.ids.split(","))
        strats = [s for s in strats if s["id"] in ids]
    if a.batch:
        strats = [s for s in strats if s["batch"] in a.batch.split(",")]
    if a.tier:
        strats = [s for s in strats if (TD.resolve(s["row"]["Symbol"]) or ("none",))[0] == a.tier]
    if a.status == "bad":
        def bad(s):
            p = os.path.join(RES, s["id"] + ".json")
            if not os.path.exists(p):
                return True
            r = json.load(open(p))
            return r.get("status") != "ok" or r.get("match_pct", 0) < 100
        strats = [s for s in strats if bad(s)]
    jobs = [(s, inst, a.warmup, True) for s in strats]
    from concurrent.futures import ThreadPoolExecutor, as_completed
    with ThreadPoolExecutor(a.jobs) as ex:
        futs = [ex.submit(run_with_timeout, j, a.timeout) for j in jobs]
        for f in as_completed(futs):
            r = f.result()
            print(f"{r['id']:10s} {r.get('tier', ''):6s} {r.get('status')} tv={r.get('tv_trades')} ours={r.get('ours_trades')} "
                  f"full={r.get('match_pct')} near={r.get('near_pct')} time={r.get('time_pct')} {r.get('error', '')[:120]}", flush=True)
    report()


if __name__ == "__main__":
    main()
