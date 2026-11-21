"""Batch validation harness for public TradingView strategies (private testing only).

usage: python tools/validate.py [slug ...]        (default: every tvscan page not yet in INDEX.csv)
       python tools/validate.py --all             (re-run everything)

For each script: write tests/strategies/<slug>.pine with a provenance header, transpile, fetch
free public data for the chart symbol/timeframe shown on the script page, backtest, parse any
performance numbers published in the description and record the outcome in INDEX.csv."""
import csv, json, multiprocessing as mp, os, re, sys, time, traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, "/workspace/data")
sys.path.insert(0, "/workspace/tvscan")
sys.path.insert(0, os.path.join(ROOT, "tools"))
TV = "/workspace/tvscan"
SDIR = os.path.join(ROOT, "tests", "strategies")
INDEX = os.path.join(SDIR, "INDEX.csv")
FIELDS = ["slug", "name", "author", "url", "symbol", "tf", "data_source", "bars", "features", "status",
          "published", "ours", "verdict", "notes"]
FETCH_DATE = "2026-11-18"

NUM = r"([-+]?\d[\d,]*(?:\.\d+)?)"
PATTERNS = {
    "net_profit_pct": [r"(?i)net\s*profit[^\d\n-]{0,25}" + NUM + r"\s*%", r"(?i)" + NUM + r"\s*%\s*net\s*profit",
                       r"(?i)(?:return|profit)\s*(?:of)?\s*:?\s*" + NUM + r"\s*%"],
    "trades": [r"(?i)total\s*(?:closed\s*)?trades\s*[:=]?\s*" + NUM, r"(?i)" + NUM + r"\s*(?:closed\s*)?trades\b"],
    "win_rate": [r"(?i)(?:win\s*rate|percent\s*profitable|profitable\s*trades|win\s*%)[^\d\n]{0,20}" + NUM + r"\s*%",
                 r"(?i)" + NUM + r"\s*%\s*(?:win\s*rate|profitable|winning)"],
    "profit_factor": [r"(?i)profit\s*factor[^\d\n]{0,15}" + NUM],
    "max_dd_pct": [r"(?i)(?:max(?:imum)?\.?\s*)?draw\s*down[^\d\n]{0,25}" + NUM + r"\s*%"],
}


def published_numbers(desc):
    out = {}
    for k, pats in PATTERNS.items():
        for p in pats:
            m = re.search(p, desc)
            if m:
                try:
                    out[k] = float(m.group(1).replace(",", ""))
                except ValueError:
                    continue
                break
    if "trades" in out and out["trades"] < 1:
        del out["trades"]
    return out


FEATURE_RX = {"security": r"request\.security|\bsecurity\(", "trail": r"trail_(?:points|offset|price)",
              "oca": r"oca_name|oca\.", "udt": r"^\s*type\s+\w+", "method": r"^\s*method\s",
              "risk": r"strategy\.risk\.", "lib": r"^\s*import\s+\w+/\w+/\d+", "exit": r"strategy\.exit", "pyramiding": r"pyramiding\s*=\s*[1-9]",
              "arrays": r"array\.", "legacy<=v4": r"//@version=[1-4]\b", "noversion": None}


def features(src):
    f = [k for k, rx in FEATURE_RX.items() if rx and re.search(rx, src, re.M)]
    if not re.search(r"//@version=", src):
        f.append("v1")
    m = re.search(r"//@version=(\d)", src)
    if m:
        f.insert(0, "v" + m.group(1))
    return ";".join(f)


def load_index():
    if not os.path.exists(INDEX):
        return {}
    with open(INDEX, newline="") as f:
        return {r["slug"]: r for r in csv.DictReader(f)}


def save_row(row):
    """Insert/replace one row under an exclusive lock (several shards may run at once)."""
    import fcntl
    with open(INDEX + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        rows = load_index()
        rows[row["slug"]] = row
        _write_index(rows)


def save_index(rows):
    _write_index(rows)


def _write_index(rows):
    with open(INDEX, "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for r in sorted(rows.values(), key=lambda r: r["slug"].lower()):
            w.writerow({k: r.get(k, "") for k in FIELDS})


def header(m, url, pub, decl):
    claims = "; ".join(f"{k}={v:g}" for k, v in pub.items()) or "none stated in the description"
    lines = ["// ---------------------------------------------------------------------------",
             "// pine2py validation copy -- private testing only, do not redistribute",
             f"// source : {url}",
             f"// author : {m.get('author')}",
             f"// title  : {m.get('title')}",
             f"// fetched: {FETCH_DATE} (public open-source script page, no login)",
             f"// chart  : {m.get('symbol')}  timeframe {m.get('interval')}",
             f"// declaration: {decl[:180]}",
             f"// published performance (description): {claims}",
             "// ---------------------------------------------------------------------------"]
    return "\n".join(lines) + "\n"


def _run(src, data, q):
    try:
        from pine2py import load_script
        from pine2py.runtime import Engine, SymbolInfo, load_csv
        from fetch_libs import resolver as lib_resolver
        Script = load_script(src, libs=lib_resolver)
        bars = load_csv(data["path"])
        ex, _, tk = (data.get("pro_symbol") or ":").partition(":")
        sym = SymbolInfo(ticker=data["ticker"], prefix=ex, timezone=data["timezone"], mintick=data["mintick"],
                         timeframe=data["tf"])
        t0 = time.time()
        import getdata
        notes = []

        def loader(symbol, tf=None):
            # symbol None = the chart symbol (lower-timeframe requests); tf None = chart timeframe
            full = data.get("pro_symbol") if symbol is None else (symbol if ":" in symbol else f"{ex}:{symbol}")
            try:
                d = getdata.fetch(full, tf or data["tf"])
            except Exception:
                d = None
            if d is None:
                raise NotImplementedError(f"request.security(): no public data for {full!r} {tf or ''}".strip())
            ltf = load_csv(d["path"])
            if tf is not None and ltf:
                notes.append(f"lower-timeframe request {tf}: intrabars only from "
                             f"{time.strftime('%Y-%m-%d', time.gmtime(ltf[0].time / 1000))}")
            return ltf
        eng = Engine(Script, sym, data_loader=loader)
        eng.run(bars)
        s = eng.summary()
        s["bars"] = len(bars)
        s["secs"] = round(time.time() - t0, 1)
        s["first"] = bars[0].time
        if not any(b.volume for b in bars):
            s.setdefault("data_notes", []).append("feed has no volume (volume-based indicators are na)")
        s["warnings"] = notes + s.get("data_notes", []) + list(eng.broker.warnings)[:5] + list(getattr(eng, "warnings", []))[:5]
        q.put(("ok", s))
    except Exception as e:
        tb = traceback.extract_tb(e.__traceback__)
        where = next((f"{fr.name}:{fr.lineno}" for fr in reversed(tb)), "")
        q.put(("err", f"{type(e).__name__}: {e} @{where}"[:300]))


def backtest(src, data, timeout=240):
    q = mp.Queue()
    p = mp.Process(target=_run, args=(src, data, q))
    p.start()
    p.join(timeout)
    if p.is_alive():
        p.kill()
        return "err", f"timeout after {timeout}s"
    return q.get() if not q.empty() else ("err", "crashed")


def fmt_ours(s):
    pf = s["profit_factor"]
    wr = s["percent_profitable"]
    return (f"net={s['net_profit_pct']:.2f}% trades={s['closed_trades']} win={wr if wr is None else round(wr, 1)}% "
            f"pf={pf if pf is None else round(pf, 3)} maxdd={s['max_drawdown']:.2f}"
            f" ({100 * s['max_drawdown'] / s['initial_capital']:.1f}% of capital)")


def verdict(pub, s):
    if not pub:
        return "ran OK; no published numbers to compare"
    diffs = []
    if "trades" in pub:
        diffs.append(abs(s["closed_trades"] - pub["trades"]) / max(pub["trades"], 1))
    if "win_rate" in pub and s["percent_profitable"] is not None:
        diffs.append(abs(s["percent_profitable"] - pub["win_rate"]) / 100)
    if "profit_factor" in pub and s["profit_factor"]:
        diffs.append(abs(s["profit_factor"] - pub["profit_factor"]) / max(pub["profit_factor"], 0.01))
    if not diffs:
        return "published numbers not comparable (no trade count / win rate / PF)"
    if max(diffs) < 0.1:
        return "close to published (within 10%)"
    return "differs from published: likely data/settings difference (date range / exchange feed / settings unknown)"


def main(argv):
    from pine2py import transpile
    import getdata, meta as tvmeta
    cands = {}
    for fn in ("candidates.json", "candidates2.json"):
        p = os.path.join(TV, fn)
        if os.path.exists(p):
            for c in json.load(open(p)):
                cands.setdefault(c["url"].rstrip("/").split("/")[-1], c)
    rows = load_index()
    allmode = "--all" in argv
    shard = next((a.split("=", 1)[1] for a in argv if a.startswith("--shard=")), None)
    only_status = next((a.split("=", 1)[1] for a in argv if a.startswith("--status=")), None)
    slugs = [a for a in argv if not a.startswith("--")]
    if not slugs:
        slugs = sorted(os.path.basename(p)[:-5] for p in os.listdir(os.path.join(TV, "pages")) if p.endswith(".html"))
        slugs = [s for s in slugs if os.path.exists(os.path.join(TV, "src", s + ".pine"))]
        if only_status:
            slugs = [s for s in slugs if s in rows and rows[s].get("status", "").startswith(only_status)]
        elif not allmode:
            slugs = [s for s in slugs if s not in rows]
    if shard:
        i, n = map(int, shard.split("/"))
        slugs = [s for k, s in enumerate(slugs) if k % n == i]
    for slug in slugs:
        src = open(os.path.join(TV, "src", slug + ".pine"), encoding="utf-8").read()
        if not re.search(r"^\s*strategy\s*\(", src, re.M):
            continue
        m = tvmeta.meta(slug)
        c = cands.get(slug, {})
        url = f"https://www.tradingview.com/script/{slug}/"
        pub = published_numbers(m.get("desc", ""))
        dm = re.search(r"^\s*strategy\s*\((.*)$", src, re.M)
        decl = dm.group(0).strip() if dm else ""
        name = (m.get("title") or c.get("name", slug)).split(" — ")[0].split(" by ")[0].strip()
        with open(os.path.join(SDIR, slug + ".pine"), "w", encoding="utf-8") as f:
            f.write(header(m, url, pub, decl) + src)
        row = {"slug": slug, "name": name, "author": m.get("author") or c.get("author", ""), "url": url,
               "symbol": m.get("symbol") or "", "tf": m.get("interval") or "", "features": features(src),
               "published": "; ".join(f"{k}={v:g}" for k, v in pub.items())}
        try:
            from fetch_libs import resolver as lib_resolver
            transpile(src, slug, libs=lib_resolver)
        except Exception as e:
            row.update(status="transpile-fail", verdict="unsupported: " + f"{type(e).__name__}: {e}"[:200])
            rows[slug] = row
            print(slug, "TRANSPILE FAIL", e)
            save_row(row)
            continue
        try:
            data = getdata.fetch(m.get("symbol"), m.get("interval"))
        except Exception as e:
            data = None
            row["notes"] = f"data fetch error: {e}"[:150]
        if data is None:
            row.update(status="skipped: no data", verdict="skipped: no data")
            rows[slug] = row
            print(slug, "NO DATA", m.get("symbol"), m.get("interval"))
            save_row(row)
            continue
        data["pro_symbol"] = m.get("symbol")
        row["data_source"] = f"{data['source']}:{data['ticker']}:{data['tf']}"
        st, res = backtest(src, data)
        if st == "ok" and res["closed_trades"] == 0:
            years = [int(y) for y in re.findall(r"\b(20[012]\d)\b", src) if int(y) <= 2025]
            last_year = int(time.strftime("%Y", time.gmtime(res.get("first", 0) / 1000))) if res.get("first") else 2026
            # the script's date window may end before our (recent) data starts: retry with data
            # ending in the window's last year, or the year before ("To: 01 Jan YYYY" windows)
            for ey in ([max(years), max(years) - 1] if years and max(years) >= 2018 else []):
                try:
                    d2 = getdata.fetch(m.get("symbol"), m.get("interval"), end_year=ey)
                except Exception:
                    d2 = None
                if d2:
                    d2["pro_symbol"] = m.get("symbol")
                    st2, res2 = backtest(src, d2)
                    if st2 == "err" or res2["closed_trades"]:
                        data, st, res = d2, st2, res2
                        data["note"] = (data.get("note", "") + f" data ending {ey} (script date window)").strip()
                        row["data_source"] = f"{data['source']}:{data['ticker']}:{data['tf']}:to{ey}"
                        break
        if st == "err" and "no public data for" in res:
            row.update(status="skipped: no data", ours=res, verdict="skipped: no data (secondary symbol in request.security)",
                       notes=data.get("note", ""))
        elif st == "err":
            row.update(status="runtime-error", ours=res, verdict="likely our bug (runtime error)", notes=data.get("note", ""))
        else:
            row.update(status="ok" if res["closed_trades"] else "ok-0-trades", bars=res["bars"], ours=fmt_ours(res),
                       verdict=verdict(pub, res) if res["closed_trades"] else "no trades on our data: check",
                       notes="; ".join(filter(None, [data.get("note", "")] + res["warnings"]))[:300])
        rows[slug] = row
        print(slug, row["status"], row.get("ours"))
        save_row(row)


if __name__ == "__main__":
    main(sys.argv[1:])
