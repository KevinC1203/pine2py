"""Execution context and the bar loop.

The generated script only talks to `Context` (bars, inputs, plots,
`ctx.strategy`) and to the builtin library; it never iterates bars itself.
The bar loop lives here, in `Engine.step()`, so it can be driven by a
historical feed (backtest) or a realtime feed (live) - or replaced wholesale
by a native (Rust) engine that implements the same Context contract.
"""
from __future__ import annotations
import os

import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Optional

from .broker import Broker, BrokerConfig, StrategyAPI, PROFILES
from .series import NA
from . import lib

_MISSING = object()


@dataclass
class Bar:
    time: int            # bar open time, ms since epoch (UTC)
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    time_close: Optional[int] = None


@dataclass
class SymbolInfo:
    ticker: str = "SYMBOL"
    prefix: str = ""
    timezone: str = "UTC"           # exchange timezone used by timestamp()/year()/...
    mintick: float = 0.01
    pointvalue: float = 1.0
    currency: str = "NONE"
    basecurrency: str = ""
    type: str = "crypto"
    timeframe: str = "240"          # Pine timeframe string, e.g. "240", "D"
    mincontract: Optional[float] = None   # smallest tradable quantity step of the instrument


from . import drawing as _drawing


class Context:
    """Everything a generated script can see.  Attribute names are the
    runtime ABI (dotted Pine names with '.' -> '_')."""

    # <kind>.all: array of the script's current drawings (Pine manual)
    label_all = property(lambda self: _drawing.all_of(self, "label"))
    line_all = property(lambda self: _drawing.all_of(self, "line"))
    box_all = property(lambda self: _drawing.all_of(self, "box"))
    table_all = property(lambda self: _drawing.all_of(self, "table"))
    linefill_all = property(lambda self: _drawing.all_of(self, "linefill"))
    polyline_all = property(lambda self: _drawing.all_of(self, "polyline"))

    def __init__(self, symbol: SymbolInfo, broker: Broker, inputs: Optional[dict] = None,
                 record_plots: bool = True, mode: str = "backtest"):
        self.sym = symbol
        self.broker = broker
        self.strategy = StrategyAPI(self, broker)
        self.mode = mode
        self.overrides = dict(inputs or {})
        self._input_cache = {}
        self.record_plots = record_plots
        self.plots: dict = {}
        self.alerts: list = []
        self.warnings: list = []
        # history arrays for built-in series
        self.A = {k: [] for k in ("open", "high", "low", "close", "volume", "time", "time_close",
                                  "hl2", "hlc3", "ohlc4", "hlcc4", "bar_index")}
        self.bar_index = -1
        self.open = self.high = self.low = self.close = self.volume = NA
        self.time = self.time_close = NA
        self.hl2 = self.hlc3 = self.ohlc4 = self.hlcc4 = NA
        self.prev_close = NA
        self.ask = self.bid = NA      # tick-chart only (manual: na on non-1T timeframes)
        self.last_bar_index = NA
        self.last_bar_time = NA
        self.barstate_isfirst = False
        self.barstate_islast = False
        self.barstate_ishistory = True
        self.barstate_isrealtime = False
        self.barstate_isnew = True
        self.barstate_isconfirmed = True
        self.barstate_islastconfirmedhistory = False
        self.barstate_isfirstconfirmedhistory = False
        self.chart_is_heikinashi = False
        self.chart_is_standard = True
        self.chart_bg_color = "#FFFFFF"
        self.chart_fg_color = "#000000"
        self.chart_left_visible_bar_time = NA
        self.chart_right_visible_bar_time = NA
        self.session_isfirstbar = False
        self.session_islastbar = False
        self.session_ismarket = True
        self.session_isfirstbar_regular = False
        self.session_islastbar_regular = False
        self.ta_obv = 0.0
        self.ta_accdist = 0.0
        self.ta_vwap = NA
        self._vw = [0.0, 0.0]
        self._day = None
        self._day_span = None
        self.all_bars = None
        self.seen_bars = []          # bars actually stepped (live); batch security uses all_bars
        self.extra_data = {}
        self._htf = {}
        self.parent = None
        # syminfo / timeframe
        self.syminfo_mintick = symbol.mintick
        lib._MINTICK[0] = symbol.mintick
        self.syminfo_pointvalue = symbol.pointvalue
        self.syminfo_mincontract = getattr(symbol, "mincontract", None) or 1e-6
        self.syminfo_pricescale = round(1 / symbol.mintick) if symbol.mintick else 100
        self.syminfo_minmove = 1
        self.syminfo_ticker = symbol.ticker
        self.syminfo_tickerid = f"{symbol.prefix}:{symbol.ticker}" if symbol.prefix else symbol.ticker
        self.syminfo_prefix = symbol.prefix
        self.syminfo_timezone = symbol.timezone
        self.syminfo_currency = symbol.currency
        self.syminfo_basecurrency = symbol.basecurrency
        self.syminfo_type = symbol.type
        self.syminfo_description = symbol.ticker
        self.syminfo_root = symbol.ticker
        self.syminfo_session = "24x7"
        self.syminfo_country = ""
        self.syminfo_industry = ""
        self.syminfo_sector = ""
        tf = symbol.timeframe
        self.timeframe_period = tf
        self.timeframe_isdwm = tf[-1:] in ("D", "W", "M")
        self.timeframe_isintraday = not self.timeframe_isdwm
        self.timeframe_isdaily = tf.endswith("D")
        self.timeframe_isweekly = tf.endswith("W")
        self.timeframe_ismonthly = tf.endswith("M")
        self.timeframe_isseconds = tf.endswith("S")
        self.timeframe_isminutes = tf.isdigit()
        digits = "".join(ch for ch in tf if ch.isdigit())
        self.timeframe_multiplier = int(digits) if digits else 1

    # ---------------------------------------------------------------- bars
    def push_bar(self, bar: Bar, is_last=False):
        self.prev_close = self.close
        self.bar_index += 1
        self.open, self.high, self.low, self.close = bar.open, bar.high, bar.low, bar.close
        self.volume = bar.volume
        self.time = bar.time
        self.time_close = bar.time_close if bar.time_close is not None else NA
        self.hl2 = (bar.high + bar.low) / 2
        self.hlc3 = (bar.high + bar.low + bar.close) / 3
        self.ohlc4 = (bar.open + bar.high + bar.low + bar.close) / 4
        self.hlcc4 = (bar.high + bar.low + 2 * bar.close) / 4
        A = self.A
        A["open"].append(bar.open)
        A["high"].append(bar.high)
        A["low"].append(bar.low)
        A["close"].append(bar.close)
        A["volume"].append(bar.volume)
        A["time"].append(bar.time)
        A["time_close"].append(self.time_close)
        A["hl2"].append(self.hl2)
        A["hlc3"].append(self.hlc3)
        A["ohlc4"].append(self.ohlc4)
        A["hlcc4"].append(self.hlcc4)
        A["bar_index"].append(self.bar_index)
        self.barstate_isfirst = self.bar_index == 0
        self.barstate_islast = is_last
        self.barstate_islastconfirmedhistory = self.bar_index == getattr(self, "lastconfirmed_index", -2)
        # cumulative built-in indicator variables
        pc = self.prev_close
        if pc == pc:
            self.ta_obv += bar.volume if bar.close > pc else (-bar.volume if bar.close < pc else 0.0)
        rng = bar.high - bar.low
        if rng:
            self.ta_accdist += ((bar.close - bar.low) - (bar.high - bar.close)) / rng * bar.volume
        # calendar day in the exchange time zone; the tz conversion is only redone when the bar
        # leaves the [start, end) span of the current day
        span = self._day_span
        if span is not None and span[0] <= bar.time < span[1]:
            new_day = False
        else:
            d = lib._dt(self, bar.time)
            day = d.date()
            d0 = d.replace(hour=0, minute=0, second=0, microsecond=0)
            import datetime as _d
            d1 = (d0 + _d.timedelta(days=1, hours=2)).replace(hour=0)
            self._day_span = (int(d0.timestamp() * 1000), int(d1.timestamp() * 1000))
            new_day = day != self._day
            self._day = day
        self.session_isfirstbar = self.session_isfirstbar_regular = new_day
        if new_day:
            self._vw = [0.0, 0.0]
        self._vw[0] += self.hlc3 * bar.volume
        self._vw[1] += bar.volume
        self.ta_vwap = self._vw[0] / self._vw[1] if self._vw[1] else NA

    def capture_boundary(self):
        """Scalar bar state from just before `push_bar`, so a forming bar can be repriced."""
        keys = ("prev_close", "bar_index", "open", "high", "low", "close", "volume", "time",
                "time_close", "hl2", "hlc3", "ohlc4", "hlcc4", "barstate_isfirst", "barstate_islast",
                "barstate_islastconfirmedhistory", "barstate_isnew", "barstate_isconfirmed",
                "barstate_ishistory", "barstate_isrealtime", "ta_obv", "ta_accdist", "_day_span",
                "_day", "session_isfirstbar", "session_isfirstbar_regular", "ta_vwap")
        d = {k: getattr(self, k) for k in keys}
        d["_vw"] = list(self._vw)
        d["_alen"] = len(self.A["close"])
        d["_shlen"] = {k: len(v) for k, v in getattr(self, "SH", {}).items()}
        return d

    def restore_boundary(self, d):
        for k, v in d.items():
            if k in ("_vw", "_alen", "_shlen"):
                continue
            setattr(self, k, v)
        self._vw = list(d["_vw"])
        n = d["_alen"]
        for arr in self.A.values():
            if len(arr) > n:
                del arr[n:]
        sh = getattr(self, "SH", None)
        if sh is not None:
            for k, ln in d.get("_shlen", {}).items():
                if k in sh and len(sh[k]) > ln:
                    del sh[k][ln:]

    def sh(self, name, offset):
        """History of a built-in strategy variable (strategy.position_size[1]); recorded every
        bar by Engine.step before the script runs."""
        if offset != offset:
            return NA
        h = self.SH.get(name)
        n = int(offset)
        if h is None or n >= len(h):
            return NA
        return h[-1 - n]

    def bh(self, name, offset):
        """History of a built-in series: close[2] -> ctx.bh('close', 2)."""
        if offset != offset:
            return NA
        i = self.bar_index - int(offset)
        if i < 0:
            return NA
        return self.A[name][i]

    @property
    def ta_tr(self):
        return lib._true_range(self, False)

    # calendar variables (exchange timezone)
    @property
    def year(self):
        return lib.f_year(self, self.time)

    @property
    def month(self):
        return lib.f_month(self, self.time)

    @property
    def dayofmonth(self):
        return lib.f_dayofmonth(self, self.time)

    @property
    def dayofweek(self):
        return lib.f_dayofweek(self, self.time)

    @property
    def hour(self):
        return lib.f_hour(self, self.time)

    @property
    def minute(self):
        return lib.f_minute(self, self.time)

    @property
    def second(self):
        return lib.f_second(self, self.time)

    @property
    def weekofyear(self):
        return lib._dt(self, self.time).isocalendar()[1]

    @property
    def timenow(self):
        return int(datetime.now(timezone.utc).timestamp() * 1000)

    @property
    def time_tradingday(self):
        return self.time

    # ---------------------------------------------------------------- inputs
    def inp(self, index, default, var=None, title=None, source=None):
        """input.*() call: returns the user override (by var name, title or
        index) or the default.  Source inputs accept a series name override."""
        key = index
        ov = self._input_cache.get(key, _MISSING)
        if ov is _MISSING:
            ov = _MISSING
            for k in (var, title, index, str(index)):
                if k is not None and k in self.overrides:
                    ov = self.overrides[k]
                    break
            self._input_cache[key] = ov
        if ov is _MISSING:
            return default
        if source is not None and isinstance(ov, str):
            return getattr(self, ov)
        return ov

    # ---------------------------------------------------------------- visuals
    def plot(self, index, title, value):
        if self.record_plots:
            key = title or f"plot_{index}"
            lst = self.plots.get(key)
            if lst is None:
                lst = self.plots[key] = []
            lst.append(value)

    def alert(self, message, freq=None):
        self.alerts.append((self.time, message))

    # ---------------------------------------------------------------- request.security
    def security(self, st, symbol, timeframe, fn, gaps=False, lookahead=False, as_array=False,
                 ignore_invalid_symbol=False, tuple_n=None):
        if tuple_n:
            v = self._security_ignoring(st, symbol, timeframe, fn, gaps, lookahead, True, ignore_invalid_symbol)
            if v and isinstance(v[0], (tuple, list)):
                return tuple(list(col) for col in zip(*v))
            return tuple([] for _ in range(int(tuple_n)))
        return self._security_ignoring(st, symbol, timeframe, fn, gaps, lookahead, as_array, ignore_invalid_symbol)

    def _security_ignoring(self, st, symbol, timeframe, fn, gaps=False, lookahead=False, as_array=False,
                           ignore_invalid_symbol=False):
        """ignore_invalid_symbol=true (Reference Manual): a symbol that cannot be resolved yields
        na (an empty array for security_lower_tf) instead of a run-time error.  Here "cannot be
        resolved" also covers a valid symbol this runtime has no data for; that case is recorded
        in `self.warnings`."""
        if st.get("__invalid"):
            return [] if as_array else NA
        if not ignore_invalid_symbol:
            return self._security(st, symbol, timeframe, fn, gaps, lookahead, as_array)
        try:
            return self._security(st, symbol, timeframe, fn, gaps, lookahead, as_array)
        except NotImplementedError as e:
            if "no public data" not in str(e) and "no data for" not in str(e):
                raise
            st["__invalid"] = True
            w = getattr(self, "warnings", None)
            if w is None:
                w = self.warnings = []
            w.append(f"request.security({symbol!r}): ignore_invalid_symbol -> na ({e})")
            return [] if as_array else NA

    def _security(self, st, symbol, timeframe, fn, gaps=False, lookahead=False, as_array=False):
        """Same-symbol (or supplied extra feed) higher-timeframe request.

        Historical semantics (User Manual, "Other timeframes and data"):
          lookahead_off: on chart bars inside an HTF period the value of the last
          *completed* HTF bar is returned; the last chart bar of the period gets the
          period's own value.
          lookahead_on : every chart bar of the period gets the period's final value.
        `fn(htf_ctx, frame)` evaluates the expression on the HTF context."""
        if isinstance(symbol, str) and symbol.startswith(lib.NONSTD_PREFIX):
            kind = symbol.split("|")[1]
            raise NotImplementedError(f"request.security() on a {kind} ticker (non-standard chart) is not supported")
        ha = isinstance(symbol, str) and symbol.startswith(lib.HA_PREFIX)
        if ha:
            symbol = symbol[len(lib.HA_PREFIX):]
        own = symbol in (None, "", self.syminfo_tickerid, self.syminfo_ticker,
                         f"{self.sym.prefix}:{self.sym.ticker}")
        tf = timeframe or self.timeframe_period
        if as_array:
            return self._security_ltf_array(st, symbol, own, tf, ha, fn)
        if own and not ha and lib.tf_seconds(tf) == lib.tf_seconds(self.timeframe_period):
            return fn(self, st)
        if lib.tf_seconds(tf) < lib.tf_seconds(self.timeframe_period):
            return self._security_ltf(st, symbol, own, tf, ha, fn, gaps, lookahead)
        key = (symbol if not own else "__self__", tf, ha)
        h = self._htf.get(key)
        if h is None:
            h = self._htf[key] = _HTF(self, symbol, own, tf, ha)
        k, last_in_period = h.locate(self.bar_index, self.time)
        if k is None:
            return NA
        want = k if (lookahead or last_in_period) else k - 1
        vals = st.get("__vals")
        if vals is None:
            vals = st["__vals"] = {}
        if want < 0:
            return NA
        if want not in vals:
            # evaluate every HTF bar up to `want` in order (keeps ta.* state continuous)
            start = st.get("__next", 0)
            for j in range(start, want + 1):
                hctx = h.ctx_at(j)
                frame = st.setdefault("__frame", {})
                vals[j] = fn(hctx, frame)
            st["__next"] = want + 1
            for old in [x for x in vals if x < want - 1]:
                del vals[old]
        v = vals.get(want, NA)
        if gaps and st.get("__last_want") == want:
            return NA
        st["__last_want"] = want
        return v

    def _security_ltf(self, st, symbol, own, tf, ha, fn, gaps, lookahead):
        """Lower-timeframe request.security() (User Manual, "Other timeframes and data" ->
        "Lower timeframes"): the expression is evaluated on every intrabar in order; on each
        historical chart bar the call returns a single intrabar's result -- the last intrabar of
        the chart period with lookahead_off, the first with lookahead_on.  Chart bars with no
        intrabar data return na (gaps_on) or repeat the last returned value (gaps_off)."""
        # one intrabar context per call site: each expression must see the LTF bars in order
        h = st.get("__ltf")
        if h is None:
            h = st["__ltf"] = _LTF(self, symbol, own, tf, ha)
        span = lib.tf_seconds(self.timeframe_period) * 1000
        lo, hi = h.range_for(self.time, self.time + span)
        vals = st.get("__vals")
        if vals is None:
            vals = st["__vals"] = {}
        if lo >= hi:
            return NA if gaps else st.get("__last", NA)
        want = lo if lookahead else hi - 1
        start = st.get("__next", 0)
        frame = st.setdefault("__frame", {})
        for j in range(start, hi):
            vals[j] = fn(h.ctx_at(j), frame)
        st["__next"] = max(start, hi)
        for old in [x for x in vals if x < lo]:
            del vals[old]
        v = vals.get(want, NA)
        st["__last"] = v
        return v


def _ltf_array_impl(self, st, symbol, own, tf, ha, fn):
    """request.security_lower_tf() (Reference Manual): an array with the expression's value on
    every intrabar of the chart bar, oldest first; empty when there is no intrabar data.  A
    timeframe that is not lower than the chart's yields the single chart-bar value."""
    if lib.tf_seconds(tf) >= lib.tf_seconds(self.timeframe_period) and own and not ha:
        return [fn(self, st)]
    h = st.get("__ltf")
    if h is None:
        h = st["__ltf"] = _LTF(self, symbol, own, tf, ha)
    span = lib.tf_seconds(self.timeframe_period) * 1000
    lo, hi = h.range_for(self.time, self.time + span)
    vals = st.setdefault("__vals", {})
    start = st.get("__next", 0)
    frame = st.setdefault("__frame", {})
    for j in range(start, hi):
        vals[j] = fn(h.ctx_at(j), frame)
    st["__next"] = max(start, hi)
    for old in [x for x in vals if x < lo]:
        del vals[old]
    return [vals[j] for j in range(lo, hi) if j in vals]


def _call_loader(loader, symbol, tf):
    """data_loader(symbol) or data_loader(symbol, timeframe); symbol None = the chart symbol."""
    import inspect
    try:
        nparams = len(inspect.signature(loader).parameters)
    except (TypeError, ValueError):
        nparams = 2
    if nparams >= 2:
        return loader(symbol, tf)
    if tf is not None or symbol is None:
        raise NotImplementedError("request.security(): data_loader does not accept a timeframe")
    return loader(symbol)


class _LTF:
    """Intrabar feed for lower-timeframe request.security(); needs real LTF data
    (from Engine(extra_data={(symbol_or_None, tf): bars}) or data_loader(symbol, tf))."""

    def __init__(self, ctx, symbol, own, tf, ha=False):
        import bisect
        self._bisect = bisect
        sk = None if own else symbol
        src = ctx.extra_data.get((sk, tf))
        if src is None and getattr(ctx, "data_loader", None) is not None:
            src = ctx.extra_data[(sk, tf)] = _call_loader(ctx.data_loader, sk, tf)
        if not src:
            raise NotImplementedError(f"request.security(): no public data for "
                                      f"{(symbol if not own else ctx.syminfo_tickerid)!r} on lower timeframe {tf!r}")
        if ha:
            src = [Bar(b.time, b.open, b.high, b.low, b.close, b.volume, b.time_close) for b in src]
            _to_heikin_ashi(src)
        self.bars = src
        self.times = [b.time for b in self.bars]
        sym = ctx.sym
        self.hctx = Context(SymbolInfo(sym.ticker, sym.prefix, sym.timezone, sym.mintick, sym.pointvalue,
                                       sym.currency, sym.basecurrency, sym.type, tf),
                            ctx.broker, ctx.overrides, record_plots=False)
        self.hctx.parent = ctx
        self.pushed = -1

    def range_for(self, t0, t1):
        b = self._bisect
        return b.bisect_left(self.times, t0), b.bisect_left(self.times, t1)

    def ctx_at(self, j):
        while self.pushed < j:
            self.pushed += 1
            self.hctx.push_bar(self.bars[self.pushed])
        return self.hctx


def _to_heikin_ashi(bars):
    """In-place Heikin Ashi transform: close=(o+h+l+c)/4, open=(prev open+prev close)/2,
    high=max(h, open, close), low=min(l, open, close)."""
    po = pc = None
    for b in bars:
        c = (b.open + b.high + b.low + b.close) / 4.0
        o = (b.open + b.close) / 2.0 if po is None else (po + pc) / 2.0
        b.high = max(b.high, o, c)
        b.low = min(b.low, o, c)
        b.open, b.close = o, c
        po, pc = o, c


class _HTF:
    """Higher-timeframe bars aggregated from the chart feed (or an extra feed)."""

    def __init__(self, ctx: "Context", symbol, own, tf, ha=False):
        self.ctx = ctx
        self.tf = tf
        # Batch backtests set all_bars to the whole series before the first bar, which is
        # what historical request.security lookahead / "last bar of the HTF period" needs.
        # A live step() never sees the future: aggregate only bars received so far and decide
        # "last chart bar of the period" from the chart timeframe, not from a bar that has
        # not arrived.  (The final bar of a finite backtest is still forced last — see locate.)
        self.incremental = bool(own and ctx.all_bars is None)
        self._seen_n = 0
        if own and self.incremental:
            src = list(getattr(ctx, "seen_bars", None) or [])
            self._seen_n = len(src)
        elif own:
            src = ctx.all_bars
        else:
            src = ctx.extra_data.get(symbol)
        if src is None and not own and getattr(ctx, "data_loader", None) is not None:
            src = ctx.extra_data[symbol] = _call_loader(ctx.data_loader, symbol, None)
        if src is None:
            raise NotImplementedError(f"request.security(): no data for {symbol!r}; pass Engine(extra_data=...)")
        self.bars = []
        self.keys = []
        if own and src and getattr(ctx, "data_loader", None) is not None:
            src = self._with_history(ctx, src, tf)
        for b in src:
            self._accumulate(b)
        if ha:
            _to_heikin_ashi(self.bars)
        self.index_of = {k: i for i, k in enumerate(self.keys)}
        self.own = own
        # chart bar -> is it the last chart bar of its HTF period?
        # Incremental live has no future bar; locate() answers from the timeframe instead.
        if own and not self.incremental:
            ck = [self.period_key(b.time) for b in ctx.all_bars]
            self.chart_keys = ck
            self.chart_last = [i == len(ck) - 1 or ck[i + 1] != ck[i] for i in range(len(ck))]
        sym = ctx.sym
        self.hctx = Context(SymbolInfo(sym.ticker, sym.prefix, sym.timezone, sym.mintick, sym.pointvalue,
                                       sym.currency, sym.basecurrency, sym.type, tf),
                            ctx.broker, ctx.overrides, record_plots=False)
        self.hctx.parent = ctx
        self.pushed = -1
        # Chart bars aggregated into this snapshot.  Bars appended after a warmup
        # prefix are folded in by locate(); they use the timeframe boundary test
        # rather than the backtest "last bar of the file" flag.
        self._chart_n = len(ctx.all_bars) if (own and not self.incremental and ctx.all_bars is not None) else 0

    def _with_history(self, ctx, src, tf):
        """The requested timeframe has its own history on TradingView, which can start long
        before the chart's first bar.  If the data loader supplies bars for (chart symbol, tf),
        prepend the ones for periods that end before the chart's first period (warm-up only;
        periods covered by the chart are still aggregated from chart bars)."""
        try:
            extra = _call_loader(ctx.data_loader, None, tf)
        except Exception:
            return src
        if not extra:
            return src
        first = self.period_key(src[0].time)
        pre = [Bar(b.time, b.open, b.high, b.low, b.close, b.volume, b.time_close)
               for b in extra if self.period_key(b.time) < first]
        return pre + list(src)

    def period_key(self, t):
        tf = self.tf.upper()
        unit = tf[-1] if tf[-1] in "SDWM" else ""
        n = int(tf[:-1] or 1) if unit else int(tf)
        if unit in ("", "S"):
            span = n * (60000 if unit == "" else 1000)
            return t // span
        d = lib._dt(self.ctx, t)
        if unit == "D":
            return (d.date().toordinal() - 1) // n
        if unit == "W":
            return (d.date().toordinal() - d.isoweekday() + 1) // (7 * n)   # weeks start Monday
        return (d.year * 12 + d.month - 1) // n

    def period_start(self, t, key):
        return t if self.tf.upper()[-1] in "DWM" else key * (lib.tf_seconds(self.tf) * 1000)

    def _accumulate(self, b):
        key = self.period_key(b.time)
        if self.keys and self.keys[-1] == key:
            hb = self.bars[-1]
            hb.high = max(hb.high, b.high)
            hb.low = min(hb.low, b.low)
            hb.close = b.close
            hb.volume += b.volume
            hb.time_close = b.time_close
            return False
        self.keys.append(key)
        self.bars.append(Bar(self.period_start(b.time, key), b.open, b.high, b.low, b.close,
                             b.volume, b.time_close))
        return True

    def _sync_incremental(self):
        src = getattr(self.ctx, "seen_bars", None) or []
        while self._seen_n < len(src):
            b = src[self._seen_n]
            self._seen_n += 1
            if self._accumulate(b):
                self.index_of[self.keys[-1]] = len(self.bars) - 1

    def _closes_period(self, t):
        """Would the next chart bar (one chart-timeframe later) fall in a new HTF period?
        Gapless sessions match the backtest's 'next bar has a different period key' test.
        Unlike a finished backtest, the newest bar is NOT treated as last merely because
        no later bar has arrived."""
        nxt = t + lib.tf_seconds(self.ctx.timeframe_period) * 1000
        return self.period_key(nxt) != self.period_key(t)

    def _append_extended_chart_bars(self):
        ab = self.ctx.all_bars
        if not ab:
            return
        while self._chart_n < len(ab):
            b = ab[self._chart_n]
            self._chart_n += 1
            if self._accumulate(b):
                self.index_of[self.keys[-1]] = len(self.bars) - 1

    def locate(self, chart_index, t):
        if self.incremental:
            self._sync_incremental()
            key = self.period_key(t)
            k = self.index_of.get(key)
            if k is None:
                return None, False
            return k, self._closes_period(t)
        if self.own and chart_index >= len(getattr(self, "chart_last", ())):
            self._append_extended_chart_bars()
            key = self.period_key(t)
            k = self.index_of.get(key)
            if k is None:
                return None, False
            return k, self._closes_period(t)
        key = self.period_key(t)
        k = self.index_of.get(key)
        if k is None:
            if self.own or not self.keys:
                return None, False
            # foreign feed with no bar in this chart bar's period (holiday, different session
            # calendar): the latest completed foreign bar is the value (Manual: gaps_off fills
            # with the last available value; gaps_on yields na because the value repeats)
            import bisect
            j = bisect.bisect_left(self.keys, key) - 1
            if j < 0:
                return None, False
            return j, True
        if self.own:
            return k, self.chart_last[chart_index]
        # foreign feed: the period is complete when the chart bar closes at or after its end
        nxt = self.period_key(t + lib.tf_seconds(self.ctx.timeframe_period) * 1000)
        return k, nxt != key

    def ctx_at(self, j):
        while self.pushed < j:
            self.pushed += 1
            self.hctx.push_bar(self.bars[self.pushed])
        return self.hctx


class ScriptBase:
    META: dict = {}
    INPUTS: list = []

    def __init__(self, ctx: Context):
        self.ctx = ctx

    def on_bar(self, ctx: Context):  # pragma: no cover - generated
        raise NotImplementedError


class Engine:
    """Drives a script bar by bar.  Same object for backtest and live; only
    the feed and the broker/execution adapter differ."""

    def __init__(self, script_cls, symbol: Optional[SymbolInfo] = None, inputs=None,
                 broker_config: Optional[BrokerConfig] = None, profile: str = "tv",
                 record_plots=True, mode="backtest", extra_data=None, data_loader=None, trade_start=None,
                 fx_rate=None, account_currency=None, calc_on_order_fills=None, **broker_overrides):
        meta = getattr(script_cls, "META", {})
        decl = meta.get("declaration", {"kind": "indicator", "args": {}})
        self.is_strategy = decl.get("kind") == "strategy"
        if broker_config is None:
            ov = dict(PROFILES.get(profile, {}))
            ov.update({k: v for k, v in broker_overrides.items() if v is not None})
            # Order quantities are floored to the instrument's quantity step
            # (syminfo.mincontract) when the host supplies one.  Black-box evidence: the
            # TradingView exports show per-symbol quantity precision (BINANCE:BTCUSDT 0.00001,
            # COINBASE:ETHUSD 0.0001, ...) for default and explicit quantities alike.
            if ov.get("qty_step") is None and symbol is not None and symbol.mincontract:
                ov["qty_step"] = symbol.mincontract
            broker_config = BrokerConfig.from_declaration(decl.get("args", {}), meta.get("version"), **ov)
        self.symbol = symbol or SymbolInfo()
        broker_config.mintick = self.symbol.mintick
        self.broker = Broker(broker_config)
        self.broker.trade_start = trade_start
        # account currency != chart currency: fx_rate(time_ms) -> chart-to-account rate
        self.broker.fx = fx_rate
        self.broker.account_currency = account_currency
        self.ctx = Context(self.symbol, self.broker, inputs, record_plots, mode)
        self.ctx.extra_data = extra_data or {}
        self.ctx.data_loader = data_loader
        self.script = script_cls(self.ctx)
        self._sh_names = list(getattr(script_cls, "META", {}).get("builtin_hist", []))
        self.cof = self.is_strategy and bool(decl.get("args", {}).get("calc_on_order_fills")
                                             if calc_on_order_fills is None else calc_on_order_fills)
        # max_*_count (manual: default 50, at most 500): the oldest drawings are removed
        dargs = decl.get("args", {})
        self.ctx._draw_max = {k: dargs.get(f"max_{k}s_count", dargs.get(f"max_{k}es_count", 50))
                              for k in ("label", "line", "box", "polyline")}
        self._varip = set(meta.get("varip", []))
        self.ctx.SH = {n: [] for n in self._sh_names}

    def _note_seen(self, bar: Bar):
        sb = self.ctx.seen_bars
        if sb and sb[-1].time == bar.time:
            sb[-1] = bar
        else:
            sb.append(bar)

    def step(self, bar: Bar, is_last=False):
        ctx = self.ctx
        self._note_seen(bar)
        # A prepared series (backtest / prime / warmup) already contains this bar.
        # Bars that arrive after that prefix extend it so request.security can see them.
        ab = ctx.all_bars
        if ab is not None and ctx.bar_index + 1 >= len(ab):
            if not ab or ab[-1].time != bar.time:
                ab.append(bar)
        ctx.push_bar(bar, is_last)
        bd = {"time": bar.time, "open": bar.open, "high": bar.high, "low": bar.low,
              "close": bar.close, "index": ctx.bar_index}
        if self.cof:
            return self._step_cof(bd)
        if self.is_strategy:
            self.broker.on_bar_open(bd)
            if self._sh_names:
                st = ctx.strategy
                for n in self._sh_names:
                    ctx.SH[n].append(getattr(st, n[9:].replace(".", "_")))
        self.script.on_bar(ctx)
        if self.is_strategy:
            self.broker.on_bar_close(bd)

    def _record_sh(self):
        if self._sh_names:
            st = self.ctx.strategy
            for n in self._sh_names:
                self.ctx.SH[n].append(getattr(st, n[9:].replace(".", "_")))

    def _snapshot(self):
        import copy
        sc, ctx = self.script, self.ctx
        d = {k: v for k, v in sc.__dict__.items() if k != "ctx" and k not in self._varip}
        memo = {id(ctx): ctx, id(self.broker): self.broker, id(ctx.strategy): ctx.strategy}
        return copy.deepcopy(d, memo)

    def _step_cof(self, bd):
        """One bar with calc_on_order_fills: extra executions after fills, each starting
        from the bar's committed (rolled-back) state except varip variables."""
        import copy
        ctx, sc = self.ctx, self.script
        snap = [None]
        recorded = [False]

        def execute(final=False):
            if not recorded[0]:
                self._record_sh()
                recorded[0] = True
            if snap[0] is None:
                if not final:
                    snap[0] = self._snapshot()
            else:
                memo = {id(ctx): ctx, id(self.broker): self.broker, id(ctx.strategy): ctx.strategy}
                sc.__dict__.update(copy.deepcopy(snap[0], memo))
            sc.on_bar(ctx)

        self.broker.on_bar_cof(bd, execute)
        execute(final=True)
        self.broker._cof = True
        self.broker.on_bar_close(bd, path_done=True)

    def restore_script_snapshot(self, snap):
        """Roll non-varip script state back to `snap` (see `_snapshot`). varip attributes stay."""
        import copy
        ctx, sc = self.ctx, self.script
        memo = {id(ctx): ctx, id(self.broker): self.broker, id(ctx.strategy): ctx.strategy}
        sc.__dict__.update(copy.deepcopy(snap, memo))

    def prepare(self, bars: Iterable[Bar]):
        """Load a finished series the way a backtest does, without stepping it.

        `request.security` on historical bars and `barstate.islastconfirmedhistory` both need
        the whole series before bar 0.  Live replay of a file calls this so bar-by-bar
        `step` matches `run`.  A realtime session leaves `all_bars` unset and security
        aggregates only bars that have actually arrived.
        """
        bars = list(bars)
        fill_time_close(bars, self.symbol.timeframe)
        self.ctx.all_bars = bars
        n = len(bars)
        self.ctx.last_bar_index = n - 1
        self.ctx.last_bar_time = bars[-1].time if bars else NA
        # barstate.islastconfirmedhistory: "the bar immediately preceding the real-time bar, if
        # market is open", else the last bar. A 24x7 feed's last bar is the export-time forming
        # bar (black-box batch 4 OmrCq7H3: close_all on it fills at the 2026-08-08 daily close,
        # one bar before the data's last 08-09 bar)
        lc = n - 2 if (self.ctx.syminfo_session == "24x7" and n > 1 and not os.environ.get("TV_LCH_LAST")) else n - 1
        self.ctx.lastconfirmed_index = lc
        # chart.left/right_visible_bar_time: no chart viewport in a backtest; treat the whole
        # loaded history as visible (only drawing/table placement depends on it)
        self.ctx.chart_left_visible_bar_time = bars[0].time if bars else NA
        self.ctx.chart_right_visible_bar_time = bars[-1].time if bars else NA
        return bars

    def run(self, bars: Iterable[Bar]):
        bars = self.prepare(bars)
        n = len(bars)
        for i, b in enumerate(bars):
            self.step(b, i == n - 1)
        return self

    # results -------------------------------------------------------------
    @property
    def warnings(self):
        return self.ctx.warnings

    def summary(self):
        return self.broker.summary(self.ctx.close)

    def trades(self):
        return self.broker.closed


# ------------------------------------------------------------------- data
def fill_time_close(bars, timeframe):
    """time_close for feeds without close times: open time + the timeframe's duration
    (calendar month for monthly charts)."""
    if not bars or all(b.time_close is not None for b in bars):
        return
    tf = str(timeframe or "D").upper()
    for b in bars:
        if b.time_close is not None:
            continue
        if tf[-1] == "M":
            d = datetime.fromtimestamp(b.time / 1000, timezone.utc)
            n = int(tf[:-1] or 1)
            m = d.month - 1 + n
            b.time_close = int(d.replace(year=d.year + m // 12, month=m % 12 + 1, day=1).timestamp() * 1000)
        else:
            b.time_close = b.time + lib.tf_seconds(tf) * 1000


def _parse_time(v: str) -> int:
    v = v.strip()
    if v.isdigit():
        n = int(v)
        return n * 1000 if n < 10_000_000_000 else n
    v = v.replace("Z", "+00:00")
    dt = datetime.fromisoformat(v)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def load_csv(path: str, start: Optional[str] = None, end: Optional[str] = None) -> list[Bar]:
    """Load OHLCV bars from CSV.  Recognised time columns: open_time_ms,
    time, timestamp, date, datetime, open_time_utc (ms, s, or ISO-8601)."""
    bars = []
    with open(path, newline="") as f:
        r = csv.DictReader(f)
        cols = {c.lower(): c for c in r.fieldnames}
        tcol = next((cols[c] for c in ("open_time_ms", "time", "timestamp", "datetime", "date",
                                       "open_time_utc", "open_time") if c in cols), None)
        if tcol is None:
            raise ValueError("CSV needs a time column (time/timestamp/date/open_time_ms)")
        g = lambda row, name: row[cols[name]]
        ctcol = cols.get("close_time_ms")
        for row in r:
            t = _parse_time(row[tcol])
            bars.append(Bar(t, float(g(row, "open")), float(g(row, "high")), float(g(row, "low")),
                            float(g(row, "close")), float(row[cols["volume"]]) if "volume" in cols else 0.0,
                            int(row[ctcol]) + 1 if ctcol and row[ctcol] else None))
    bars.sort(key=lambda b: b.time)
    if start:
        ts = _parse_time(start)
        bars = [b for b in bars if b.time >= ts]
    if end:
        te = _parse_time(end)
        bars = [b for b in bars if b.time <= te]
    return bars

Context._security_ltf_array = _ltf_array_impl
