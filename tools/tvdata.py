"""OHLCV for TradingView chart symbols over an exact date range, from public sources.

Tiers
  exact   the same exchange's own public API as TradingView's feed for that symbol
  approx  a different feed (other venue, index proxy, Yahoo continuous futures, ...)
Cache: /workspace/data/tv/<source>_<ticker>_<tf>_<start>_<end>.csv (columns as load_csv expects).
Bars are aligned like TradingView's 24x7 crypto sessions: intraday bars anchored at 00:00 UTC,
weeks start Monday 00:00 UTC, months on calendar months."""
from __future__ import annotations

import csv, datetime as dt, json, os, time, urllib.parse, urllib.request

CACHE = "/workspace/data/tv"
H = {"User-Agent": "Mozilla/5.0"}
DAY = 86_400_000


def get(u, tries=5):
    err = None
    for a in range(tries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=40))
        except Exception as e:      # noqa: BLE001
            err = e
            time.sleep(1.5 * (a + 1))
    raise err


def tf_ms(ptf):
    if ptf.endswith("S"):
        return int(ptf[:-1]) * 1000
    if ptf.isdigit():
        return int(ptf) * 60_000
    n = int(ptf[:-1] or 1)
    return n * {"D": DAY, "W": 7 * DAY, "M": 30 * DAY}[ptf[-1]]


def session_anchor(symbol):
    """(timezone, minutes after local midnight) at which the symbol's trading day starts."""
    ex = symbol.split(":")[0]
    if ex in ("CME", "CME_MINI", "COMEX", "COMEX_MINI", "CBOT", "CBOT_MINI", "NYMEX"):
        return ("America/Chicago", 17 * 60)
    if ex in ("NASDAQ", "NYSE", "AMEX", "NYSEARCA", "BATS"):
        return ("America/New_York", 9 * 60 + 30)
    if ex in ("NSE", "BSE"):
        return ("Asia/Kolkata", 9 * 60 + 15)
    if ex in ("OANDA", "FX", "FX_IDC", "FOREXCOM", "PEPPERSTONE", "CAPITALCOM", "IC", "EIGHTCAP",
              "THINKMARKETS", "FPMARKETS", "IG", "SAXO", "TVC"):
        return ("America/New_York", 17 * 60)
    if ex == "DELTAIN" and os.environ.get("DELTA_IST"):
        return ("Asia/Kolkata", 0)
    return None


def bucket(t, ptf, anchor=None):
    """Open time of the chart bar containing t (UTC-anchored, or anchored at the session
    start of `anchor` = (tz, minutes) for intraday and daily bars)."""
    if anchor and not ptf.endswith(("W", "M")) or (anchor and ptf.isdigit()):
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(anchor[0])
        loc = dt.datetime.fromtimestamp(t / 1000, tz)
        st = loc.replace(hour=anchor[1] // 60, minute=anchor[1] % 60, second=0, microsecond=0)
        if st > loc:
            st = (st - dt.timedelta(days=1)).replace(hour=anchor[1] // 60, minute=anchor[1] % 60)
            st = st.replace(tzinfo=tz)
        s0 = int(st.timestamp() * 1000)
        if not ptf.isdigit() and not ptf.endswith("S"):       # daily
            return s0
        span = tf_ms(ptf)
        return s0 + (t - s0) // span * span
    if ptf.endswith("M") and not ptf.isdigit():
        d = dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc)
        n = int(ptf[:-1] or 1)
        m0 = (d.year * 12 + d.month - 1) // n * n
        return int(dt.datetime(m0 // 12, m0 % 12 + 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
    if ptf.endswith("W"):
        monday0 = 4 * DAY          # 1970-01-05 is a Monday
        return t - (t - monday0) % tf_ms(ptf)
    return t - t % tf_ms(ptf)


def aggregate(rows, ptf, anchor=None):
    out = []
    for r in rows:
        k = bucket(r[0], ptf, anchor)
        if out and out[-1][0] == k:
            o = out[-1]
            out[-1] = (k, o[1], max(o[2], r[2]), min(o[3], r[3]), r[4], o[5] + r[5])
        else:
            out.append((k, r[1], r[2], r[3], r[4], r[5]))
    return out


def _clean(rows, start, end):
    rows = sorted({int(r[0]): (int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5] or 0))
                   for r in rows}.values())
    return [r for r in rows if start <= r[0] <= end]


# ------------------------------------------------------------------ exchanges
# each: (native tf list in Pine tf strings, fetch(ticker, native_tf, start, end) -> rows)
def _choose(native, ptf):
    if ptf in native:
        return ptf
    span = tf_ms(ptf)
    cands = [n for n in native if tf_ms(n) <= span and (span % tf_ms(n) == 0 or ptf[-1] in "WM")]
    return max(cands, key=tf_ms) if cands else None


BIN_IV = {"1S": "1s", "1": "1m", "3": "3m", "5": "5m", "15": "15m", "30": "30m", "60": "1h", "120": "2h",
          "240": "4h", "360": "6h", "480": "8h", "720": "12h", "D": "1d", "W": "1w", "M": "1M"}


def binance(tk, ntf, start, end, fut=False):
    base = "https://fapi.binance.com/fapi/v1/klines" if fut else "https://api.binance.com/api/v3/klines"
    lim = 1500 if fut else 1000
    out, s = [], start
    while s <= end:
        rows = get(f"{base}?symbol={tk}&interval={BIN_IV[ntf]}&limit={lim}&startTime={s}&endTime={end}")
        if not rows:
            break
        out += [r[:6] for r in rows]
        s = rows[-1][0] + 1
        if len(rows) < lim:
            break
    return out


def binance_coinm(tk, ntf, start, end):
    """USD-M is fapi; COIN-M perpetuals (TV BINANCE:<B>USD.P) are dapi <B>USD_PERP.
    dapi caps a klines request at 200 days between startTime and endTime."""
    out, s = [], start
    while s <= end:
        e = min(end, s + 200 * 86_400_000 - 1)
        rows = get(f"https://dapi.binance.com/dapi/v1/klines?symbol={tk}&interval={BIN_IV[ntf]}&limit=1500"
                   f"&startTime={s}&endTime={e}")
        if rows:
            out += [r[:6] for r in rows]
        s = (rows[-1][0] + 1) if rows and len(rows) == 1500 else e + 1
    return out


_BIN_SPOT = None


def binance_spot_symbols():
    """Binance spot symbol list (cached on disk for a day)."""
    global _BIN_SPOT
    if _BIN_SPOT is None:
        fn = f"{CACHE}/binance_spot_symbols.json"
        if not (os.path.exists(fn) and time.time() - os.path.getmtime(fn) < 86400):
            os.makedirs(CACHE, exist_ok=True)
            d = get("https://api.binance.com/api/v3/exchangeInfo?permissions=SPOT")
            json.dump(sorted(x["symbol"] for x in d["symbols"]), open(fn, "w"))
        _BIN_SPOT = set(json.load(open(fn)))
    return _BIN_SPOT


CBA_G = {"1": "ONE_MINUTE", "5": "FIVE_MINUTE", "15": "FIFTEEN_MINUTE", "30": "THIRTY_MINUTE",
         "60": "ONE_HOUR", "120": "TWO_HOUR", "360": "SIX_HOUR", "D": "ONE_DAY"}


def coinbase_adv(tk, ntf, start, end):
    """Coinbase Advanced Trade public market candles (covers INTX perpetuals, e.g. BTC-PERP-INTX)."""
    g = tf_ms(ntf)
    out, s = [], start
    while s <= end:
        e = min(end, s + g * 349)
        d = get(f"https://api.coinbase.com/api/v3/brokerage/market/products/{tk}/candles"
                f"?granularity={CBA_G[ntf]}&start={s // 1000}&end={e // 1000}")
        out += [[int(c["start"]) * 1000, c["open"], c["high"], c["low"], c["close"], c["volume"]]
                for c in d.get("candles", [])]
        s = e + g
        time.sleep(0.12)
    return out


BYB_IV = {"1": "1", "3": "3", "5": "5", "15": "15", "30": "30", "60": "60", "120": "120", "240": "240",
          "360": "360", "720": "720", "D": "D", "W": "W", "M": "M"}


def bybit(tk, ntf, start, end, cat="linear"):
    out, e = [], end
    while e >= start:
        d = get(f"https://api.bybit.com/v5/market/kline?category={cat}&symbol={tk}&interval={BYB_IV[ntf]}"
                f"&start={start}&end={e}&limit=1000")
        rows = d["result"]["list"]
        if not rows:
            break
        out += [[int(r[0])] + r[1:6] for r in rows]
        e = int(rows[-1][0]) - 1
        if len(rows) < 1000:
            break
    return out


CB_G = {"1": 60, "5": 300, "15": 900, "60": 3600, "360": 21600, "D": 86400}


def coinbase(tk, ntf, start, end):
    g = CB_G[ntf]
    out, s = [], start
    while s <= end:
        e = min(end, s + g * 1000 * 299)
        iso = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = get(f"https://api.exchange.coinbase.com/products/{tk}/candles?granularity={g}&start={iso(s)}&end={iso(e)}")
        out += [[r[0] * 1000, r[3], r[2], r[1], r[4], r[5]] for r in rows]
        s = e + g * 1000
        time.sleep(0.12)
    return out


BS_STEP = {"1": 60, "3": 180, "5": 300, "15": 900, "30": 1800, "60": 3600, "120": 7200, "240": 14400,
           "360": 21600, "720": 43200, "D": 86400}


def bitstamp(tk, ntf, start, end):
    st = BS_STEP[ntf]
    out, s = [], start // 1000
    while s * 1000 <= end:
        d = get(f"https://www.bitstamp.net/api/v2/ohlc/{tk}/?step={st}&limit=1000&start={s}")
        rows = d["data"]["ohlc"]
        if not rows:
            break
        out += [[int(r["timestamp"]) * 1000, r["open"], r["high"], r["low"], r["close"], r["volume"]] for r in rows]
        nxt = int(rows[-1]["timestamp"]) + st
        if nxt <= s:
            break
        s = nxt
    return out


PX_IV = {"1": "MINUTE_1", "5": "MINUTE_5", "15": "MINUTE_15", "30": "MINUTE_30", "60": "HOUR_1",
         "120": "HOUR_2", "240": "HOUR_4", "D": "DAY_1", "W": "WEEK_1"}


def poloniex(tk, ntf, start, end):
    out, s = [], start
    span = tf_ms(ntf) * 499
    while s <= end:
        rows = get(f"https://api.poloniex.com/markets/{tk}/candles?interval={PX_IV[ntf]}&startTime={s}"
                   f"&endTime={min(end, s + span)}&limit=500")
        out += [[int(r[12]), r[2], r[1], r[0], r[3], r[5]] for r in rows]
        s = min(end, s + span) + 1
    return out


OKX_IV = {"1": "1m", "3": "3m", "5": "5m", "15": "15m", "30": "30m", "60": "1H", "120": "2H", "240": "4H",
          "D": "1Dutc", "W": "1Wutc"}


def okx(tk, ntf, start, end):
    out, after = [], end + 1
    while True:
        d = get(f"https://www.okx.com/api/v5/market/history-candles?instId={tk}&bar={OKX_IV[ntf]}&after={after}&limit=100")
        rows = d.get("data") or []
        if not rows:
            break
        out += [[int(r[0])] + r[1:6] for r in rows]
        after = int(rows[-1][0])
        if after < start:
            break
        time.sleep(0.11)
    return out


MX_IV = {"1": "Min1", "5": "Min5", "15": "Min15", "30": "Min30", "60": "Min60", "240": "Hour4", "D": "Day1"}


def mexc(tk, ntf, start, end):
    out, s = [], start // 1000
    span = tf_ms(ntf) // 1000 * 1999
    while s * 1000 <= end:
        e = min(end // 1000, s + span)
        d = get(f"https://contract.mexc.com/api/v1/contract/kline/{tk}?interval={MX_IV[ntf]}&start={s}&end={e}")["data"]
        out += [[t * 1000, o, h, l, c, v] for t, o, h, l, c, v in zip(d["time"], d["open"], d["high"], d["low"], d["close"], d["vol"])]
        s = e + 1
    return out


WB_IV = {"1": "1m", "3": "3m", "5": "5m", "15": "15m", "30": "30m", "60": "1h", "120": "2h", "240": "4h",
         "360": "6h", "480": "8h", "720": "12h", "D": "1d", "W": "1w"}


def whitebit(tk, ntf, start, end):
    out, s = [], start // 1000
    span = tf_ms(ntf) // 1000 * 1439
    while s * 1000 <= end:
        e = min(end // 1000, s + span)
        d = get(f"https://whitebit.com/api/v1/public/kline?market={tk}&interval={WB_IV[ntf]}&start={s}&end={e}&limit=1440")
        out += [[r[0] * 1000, r[1], r[3], r[4], r[2], r[5]] for r in d["result"]]    # t, open, close, high, low, vol
        s = e + 1
    return out


DL_IV = {"1": "1m", "3": "3m", "5": "5m", "15": "15m", "30": "30m", "60": "1h", "120": "2h", "240": "4h",
         "360": "6h", "D": "1d", "W": "1w"}


def delta_in(tk, ntf, start, end):
    out, s = [], start // 1000
    span = tf_ms(ntf) // 1000 * 1999
    while s * 1000 <= end:
        e = min(end // 1000, s + span)
        d = get(f"https://api.india.delta.exchange/v2/history/candles?resolution={DL_IV[ntf]}&symbol={tk}&start={s}&end={e}")
        out += [[r["time"] * 1000, r["open"], r["high"], r["low"], r["close"], r.get("volume", 0)] for r in d["result"]]
        s = e + 1
    return out


def yahoo(tk, ntf, start, end):
    iv = {"1": "1m", "2": "2m", "5": "5m", "15": "15m", "30": "30m", "60": "60m", "D": "1d", "W": "1wk", "M": "1mo"}[ntf]
    lim = {"1": 29, "2": 59, "5": 59, "15": 59, "30": 59, "60": 729}.get(ntf)
    if lim:      # Yahoo intraday history is limited to the last N days
        start = max(start, int((time.time() - lim * 86400) * 1000))
        if start > end:
            return []
        if ntf == "1":
            out = []
            s = start
            while s <= end:
                out += yahoo_1(tk, iv, s, min(end, s + 6 * DAY))
                s += 6 * DAY
            return out
    return yahoo_1(tk, iv, start, end + tf_ms(ntf))


def yahoo_1(tk, iv, start, end):
    d = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(tk)}?interval={iv}"
            f"&period1={start // 1000}&period2={end // 1000}")
    res = d["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    out = []
    for i, t in enumerate(res.get("timestamp") or []):
        o, h, l, c, v = (q[k][i] for k in ("open", "high", "low", "close", "volume"))
        if None not in (o, h, l, c):
            out.append([t * 1000, o, h, l, c, v or 0])
    return out


DUKA_POINT = {"XAUUSD": 1000, "XAGUSD": 1000, "EURUSD": 100000, "GBPUSD": 100000, "USDJPY": 1000,
              "AUDUSD": 100000, "USDCAD": 100000, "USDCHF": 100000, "NZDUSD": 100000, "EURJPY": 1000,
              "GBPJPY": 1000, "USATECHIDXUSD": 1000, "USA500IDXUSD": 1000, "USA30IDXUSD": 1000,
              "DEUIDXEUR": 1000}


def _duka_file(url, t0, point):
    import lzma, struct
    cf = os.path.join(CACHE, "duka", url.split("datafeed/")[1].replace("/", "_"))
    if os.path.exists(cf):
        raw = open(cf, "rb").read()
    else:
        raw, ok = b"", False
        for a in range(10):
            try:
                raw = urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=20).read()
                ok = True
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    ok = True       # no data that day/month: cache the empty answer
                    break
                time.sleep(min(30, 2 + 3 * a))
            except Exception:       # noqa: BLE001
                time.sleep(min(30, 2 + 3 * a))
        if not ok:
            raise RuntimeError(f"dukascopy download failed: {url}")
        os.makedirs(os.path.dirname(cf), exist_ok=True)
        open(cf + ".tmp", "wb").write(raw)
        os.replace(cf + ".tmp", cf)
    if not raw:
        return []
    data = lzma.decompress(raw)
    out = []
    for i in range(0, len(data) - 23, 24):
        ts, o, c, lo, hi, v = struct.unpack(">5if", data[i:i + 24])
        out.append([t0 + ts * 1000, o / point, hi / point, lo / point, c / point, v])
    return out


DUKA_THREADS = int(os.environ.get("DUKA_THREADS", "3"))


def dukascopy(tk, ntf, start, end):
    """Dukascopy Bank public datafeed (BID candles; month in the URL is 0-based)."""
    point = DUKA_POINT[tk]
    out = []
    if ntf == "1":
        d = dt.datetime.fromtimestamp(start / 1000, dt.timezone.utc).replace(hour=0, minute=0, second=0)
        from concurrent.futures import ThreadPoolExecutor
        days = []
        while d.timestamp() * 1000 <= end:
            days.append(d)
            d += dt.timedelta(days=1)
        urls = [(f"https://datafeed.dukascopy.com/datafeed/{tk}/{x.year}/{x.month - 1:02d}/{x.day:02d}/BID_candles_min_1.bi5",
                 int(x.timestamp() * 1000)) for x in days if x.weekday() != 5]
        with ThreadPoolExecutor(DUKA_THREADS) as ex:
            for rows in ex.map(lambda u: _duka_file(u[0], u[1], point), urls):
                out += rows
    else:   # hourly candles, one file per month
        from concurrent.futures import ThreadPoolExecutor
        d = dt.datetime.fromtimestamp(start / 1000, dt.timezone.utc).replace(day=1, hour=0, minute=0, second=0)
        months = []
        while d.timestamp() * 1000 <= end:
            months.append(d)
            d = (d + dt.timedelta(days=32)).replace(day=1)
        urls = [(f"https://datafeed.dukascopy.com/datafeed/{tk}/{x.year}/{x.month - 1:02d}/BID_candles_hour_1.bi5",
                 int(x.timestamp() * 1000)) for x in months]
        with ThreadPoolExecutor(DUKA_THREADS) as ex:
            for rows in ex.map(lambda u: _duka_file(u[0], u[1], point), urls):
                out += rows
    return [r for r in out if r[5] > 0 or r[1] != r[4]]


DB_RES = {"1": "60", "60": "3600", "720": "43200", "D": "1D"}


def deribit_dvol(tk, ntf, start, end):
    """Deribit public volatility index (DVOL) candles: [ts, open, high, low, close]."""
    out, s = [], start
    step = {"1": 60_000, "60": 3_600_000, "720": 43_200_000, "D": 86_400_000}[ntf] * 1000
    while s <= end:
        e = min(end, s + step)
        d = get(f"https://www.deribit.com/api/v2/public/get_volatility_index_data?currency={tk}"
                f"&start_timestamp={s}&end_timestamp={e}&resolution={DB_RES[ntf]}")
        out += [[r[0], r[1], r[2], r[3], r[4], 0.0] for r in d["result"]["data"]]
        s = e + 1
    return sorted({r[0]: r for r in out}.values())


SOURCES = {
    "deribit-dvol": (list(DB_RES), deribit_dvol),
    "dukascopy": (["1", "60"], dukascopy),
    "binance": (list(BIN_IV), lambda tk, n, s, e: binance(tk, n, s, e)),
    "binance-fut": ([k for k in BIN_IV if k != "1S"], lambda tk, n, s, e: binance(tk, n, s, e, True)),
    "binance-coinm": ([k for k in BIN_IV if k != "1S"], binance_coinm),
    "coinbase-adv": (list(CBA_G), coinbase_adv),
    "bybit": (list(BYB_IV), bybit),
    "bybit-spot": (list(BYB_IV), lambda tk, n, s, e: bybit(tk, n, s, e, "spot")),
    "coinbase": (list(CB_G), coinbase),
    "bitstamp": (list(BS_STEP), bitstamp),
    "poloniex": (list(PX_IV), poloniex),
    "okx": (list(OKX_IV), okx),
    "mexc": (list(MX_IV), mexc),
    "whitebit": (list(WB_IV), whitebit),
    "delta-in": (list(DL_IV), delta_in),
    "yahoo": (["1", "2", "5", "15", "30", "60", "D", "W", "M"], yahoo),
}


def _split_quote(t):
    for q in ("USDT", "USDC", "USD", "EUR", "BTC"):
        if t.endswith(q) and len(t) > len(q):
            return t[:-len(q)], q
    return None, None


def resolve(symbol):
    """TradingView symbol -> (tier, source, ticker, note) or None."""
    ex, _, t = symbol.partition(":")
    perp = t.endswith(".P")
    base_t = t[:-2] if perp else t
    b, q = _split_quote(base_t)
    if ex == "BINANCE" and b:
        if q == "USD" and perp:
            return "exact", "binance-coinm", b + "USD_PERP", "Binance COIN-M perpetual"
        if q == "USD":
            # Binance's own spot <B>USD books are recent (BTCUSD listed late 2025) while TV's
            # BINANCE:<B>USD history is older (7nv3hTpO trades from 2020): USDT proxy
            return "approx", "binance-fut" if perp else "binance", b + "USDT", f"{symbol} proxied by Binance {b}USDT"
        return "exact", ("binance-fut" if perp else "binance"), base_t, ""
    if ex == "BYBIT" and b:
        return "exact", ("bybit" if perp else "bybit-spot"), base_t, ""
    if ex == "COINBASE" and b and perp:
        return "exact", "coinbase-adv", f"{b}-PERP-INTX", "Coinbase International perpetual (Advanced Trade public candles)"
    if ex == "COINBASE" and b and q == "USDC" and not perp:
        # Coinbase merged its USDC books into USD (2023); the public API has no <B>-USDC candles
        # black-box: b6zu2RjR (COINBASE:ETHUSDC 1H, 589 trades) matches ETH-USD candles 99.7 %
        return "exact", "coinbase", f"{b}-USD", f"{symbol} = Coinbase {b}-USD (USDC books merged into USD)"
    if ex == "COINBASE" and b and not perp:
        return "exact", "coinbase", f"{b}-{q}", ""
    if ex == "BITSTAMP" and b:
        return "exact", "bitstamp", base_t.lower(), ""
    if ex == "POLONIEX" and b:
        return "exact", "poloniex", f"{b}_{q}", ""
    if ex == "OKX" and b:
        return "exact", "okx", f"{b}-{q}" + ("-SWAP" if perp else ""), ""
    if ex == "MEXC" and b and perp:
        return "exact", "mexc", f"{b}_{q}", ""
    if ex == "WHITEBIT" and b:
        return "exact", "whitebit", f"{b}_{q}", ""
    if ex == "DELTAIN" and b:
        return "exact", "delta-in", base_t, ""
    if ex == "CRYPTO" and b:
        return "approx", "coinbase", f"{b}-USD", f"{symbol} (TradingView index) proxied by Coinbase {b}-USD"
    if ex == "BITMEX" and b:
        return "approx", "binance-fut", ("BTC" if b == "XBT" else b) + "USDT", \
            f"{symbol} proxied by Binance {b}USDT perpetual (BitMEX API not reachable)"
    if ex == "DERIBIT" and t in ("DVOL", "BTCDVOL", "ETHDVOL"):
        return "exact", "deribit-dvol", "ETH" if t.startswith("ETH") else "BTC", f"{symbol} via Deribit public DVOL API"
    if ex in ("CBOE", "TVC") and t in ("VIX", "VVIX", "VIX9D", "VIX3M"):
        return "approx", "yahoo", "^" + t, f"{symbol} via Yahoo ^{t}"
    if ex == "NSE":
        yt = {"BANKNIFTY": "^NSEBANK", "NIFTY": "^NSEI"}.get(t, t + ".NS")
        return "approx", "yahoo", yt, f"{symbol} via Yahoo {yt}"
    import re as _re
    m = _re.fullmatch(r"(M?(?:NQ|ES|YM|GC)|MGC|MES|MNQ)[FGHJKMNQUVXZ](20\d\d)", t)
    if m and ex.startswith(("CME", "COMEX", "CBOT")):
        root = m.group(1)
        return "approx", "yahoo", root + "=F", f"{symbol} (dated contract) proxied by Yahoo continuous {root}=F"
    if ex in ("NASDAQ", "NYSE", "AMEX", "NYSEARCA"):
        return "approx", "yahoo", t.replace(".", "-"), "Yahoo Finance (intraday history limited)"
    fut = {"NQ1!": "NQ=F", "MNQ1!": "MNQ=F", "ES1!": "ES=F", "MES1!": "MES=F", "YM1!": "YM=F", "GC1!": "GC=F",
           "MGC1!": "MGC=F"}
    if t in fut:
        return "approx", "yahoo", fut[t], f"{symbol} via Yahoo {fut[t]} (rollover/session may differ)"
    if t in DUKA_POINT:
        return "approx", "dukascopy", t, f"{symbol} via Dukascopy {t} BID candles (different liquidity provider)"
    if t in ("NAS100", "NAS100USD", "US100"):
        return "approx", "dukascopy", "USATECHIDXUSD", f"{symbol} via Dukascopy USA100 CFD"
    if t in ("DAX", "GER40", "DE40"):
        return "approx", "dukascopy", "DEUIDXEUR", f"{symbol} via Dukascopy DAX CFD"
    return None


def fx_daily(frm, to, start, end):
    """Daily closes (UTC day number -> rate) converting `frm` amounts into `to`.
    Stablecoin legs come from Coinbase (USDT-USD: exact match with TV's conversions);
    fiat legs from Yahoo daily FX (approximate: TV's FX feed differs slightly).
    -> (dict, tier) or (None, reason)."""
    if frm == to:
        return {}, "exact"
    s0, e0 = start - 10 * 86_400_000, end + 2 * 86_400_000
    fn = f"{CACHE}/fx_{frm}_{to}_{s0 // 86_400_000}_{e0 // 86_400_000}.json"
    if os.path.exists(fn):
        d = json.load(open(fn))
        return {int(k): v for k, v in d["r"].items()}, d["tier"]

    def usd_leg(c):          # c -> USD
        if c == "USD":
            return {}, "exact"
        if c in ("USDT",):
            rows = coinbase("USDT-USD", "D", s0, e0)
            return {int(r[0]) // 86_400_000: float(r[4]) for r in rows}, "exact"
        if c in ("USDC", "BUSD", "FDUSD"):
            return None, f"no public {c}/USD rate source"
        rows = yahoo_1(f"{c}USD=X", "1d", s0, e0)
        # Yahoo FX daily stamps sit at London midnight (23:00 UTC in summer)
        return {(int(r[0]) + 43_200_000) // 86_400_000: float(r[4]) for r in rows}, "approx"
    a, ta_ = usd_leg(frm)
    b, tb = usd_leg(to)
    if a is None or b is None:
        return None, ta_ if a is None else tb
    days = sorted(set(a) | set(b))
    out, la, lb = {}, 1.0, 1.0
    for dday in days:
        la = a.get(dday, la) if a else 1.0
        lb = b.get(dday, lb) if b else 1.0
        out[dday] = la / lb
    tier = "exact" if ta_ == tb == "exact" else "approx"
    os.makedirs(CACHE, exist_ok=True)
    json.dump({"r": out, "tier": tier}, open(fn, "w"))
    return out, tier


def _write(fn, rows):
    with open(fn, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["open_time_utc", "open_time_ms", "open", "high", "low", "close", "volume"])
        for r in rows:
            w.writerow([dt.datetime.fromtimestamp(r[0] / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")] + list(r))


def fetch(symbol, ptf, start, end):
    """-> dict(path, tier, source, ticker, bars, note) or dict(error=...)."""
    rs = resolve(symbol)
    if rs is None:
        return {"error": f"no public source for {symbol}"}
    tier, src, tk, note = rs
    native, fn_ = SOURCES[src]
    ntf = _choose(native, ptf)
    if ntf is None:
        return {"error": f"{src} has no {ptf} or finer aggregatable interval"}
    os.makedirs(CACHE, exist_ok=True)
    path = f"{CACHE}/{src}_{tk.replace('=', '_').replace('^', '')}_{ptf}_{start}_{end}.csv"
    meta = {"path": path, "tier": tier, "source": src, "ticker": tk, "note": note, "native_tf": ntf}
    if os.path.exists(path + ".err"):
        return {"error": open(path + ".err").read(), **meta}
    if not os.path.exists(path):
        try:
            rows = _clean(fn_(tk, ntf, start, end + tf_ms(ptf) - 1), start, end + tf_ms(ptf) - 1)
        except Exception as e:      # noqa: BLE001
            return {"error": f"{src} fetch failed: {e}", **meta}
        anchor = session_anchor(symbol)
        if ntf != ptf or (anchor and ptf.isdigit() and int(ptf) >= 60):
            rows = aggregate(rows, ptf, anchor)
            rows = [r for r in rows if start <= r[0] <= end]
        if not rows:
            open(path + ".err", "w").write(f"{src} returned no bars for {tk} {ptf} in range")
            return {"error": f"{src} returned no bars for {tk} {ptf} in range", **meta}
        _write(path, rows)
    with open(path) as f:
        n = sum(1 for _ in f) - 1
    meta["bars"] = n
    return meta
