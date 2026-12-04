"""Shared live-trading interface v1.

The Python session (`LiveSession`) is the reference implementation of the
contract in `docs/live-interface.md` and `schemas/live-interface.v1.json`.
A C# host can drive the same JSON shapes against `pine2py ir` output; see
`docs/ir-live-semantics.md`.

Order timing
    Evaluation is at bar close (mode BarClose) and, when the strategy runs in
    Tick mode, again on every tick.  Market orders are reported on the bar that
    *places* them (`NextBarOpen`, or `ThisBarClose` when process_orders_on_close
    is set) — not one bar after the theoretical fill.  The previous runner
    waited until `step` had already filled the order and then sent a single
    market for target-minus-current; that was a one-bar delay and it dropped
    stop/limit identity.  Both are fixed: intents are the orders themselves.

Stops and targets
    `stopMode` Local: the engine keeps watching price and emits a Market intent
    when its fill rules trigger.  Broker: the engine emits a resting
    Stop, Limit or StopLimit (an exit bracket is two OCO intents) for the
    venue to hold.  Trailing stops are watched by the engine either way; a
    Broker trail that has not been given a resting stop yet still emits a
    Market when the trail fills, so the venue cannot stay open.

Position
    The engine's theoretical position is the source of truth.  `on_fill`
    records the venue fill for slippage and `reconcile` reports drift.
    Neither overwrites the theoretical position.

`request.security`
    `Engine.run` / `LiveSession.prime` still see the whole series (historical
    semantics, including "the last bar of the file closes its HTF period").
    A realtime `step` without that prime used to crash because `ctx.all_bars`
    was never set.  The higher timeframe is now aggregated from bars that have
    actually arrived, and the current bar is the last bar of its HTF period
    only when the next chart bar would fall in the next period.
"""
from __future__ import annotations

import json
import time
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Iterator, Optional, Union

from .engine import Bar, Engine, SymbolInfo, fill_time_close
from .series import NA, is_na
from . import lib
from . import stateblob


LIVE_INTERFACE_VERSION = 1

# Wire discriminator. kind is "order" or "cancel" (schemas/live-interface.v1.json).
ORDER = "order"
CANCEL = "cancel"


def dec(x) -> Optional[str]:
    """Decimal string, no exponent.  None for na."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, str):
        return x
    if isinstance(x, int):
        return str(x)
    try:
        xf = float(x)
    except (TypeError, ValueError):
        return None
    if xf != xf or xf in (float("inf"), float("-inf")):
        return None
    s = format(xf, ".12f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if s in ("", "-0", "-"):
        return "0"
    return s


def _offset_tz(off: Optional[str]) -> str:
    """Map a wire timeOffset (Z or ±HH:MM) to a name lib._tz accepts."""
    if not off or off in ("Z", "+00:00", "-00:00"):
        return "UTC"
    sign = off[0]
    return ("UTC+" if sign == "+" else "UTC-") + off[1:]


def iso_ms(ms, tzname) -> Optional[str]:
    """Exchange-local ISO-8601 with numeric offset, millisecond precision."""
    if ms is None or (isinstance(ms, float) and ms != ms):
        return None
    tz = lib._tz(tzname or "UTC")
    dt = datetime.fromtimestamp(int(ms) / 1000.0, tz)
    return dt.isoformat(timespec="milliseconds")


def parse_dec(s) -> float:
    return float(s)


def wire_px(v) -> str:
    """Required decimal. Absent prices are \"0\" (no limit or stop on this intent)."""
    d = dec(v)
    return "0" if not d else d


def wire_str(v) -> str:
    """Required string. Absent ids are empty."""
    return "" if v is None else str(v)


def as_ms(v) -> int:
    """Epoch milliseconds, or an exchange-local ISO-8601 timestamp."""
    if isinstance(v, str):
        text = v.replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    return int(v)


def as_float(v) -> float:
    if v is None or v == "":
        return 0.0
    return float(v)


# ---------------------------------------------------------------- wire types
@dataclass
class SeriesSpec:
    id: str
    interval: str
    symbol: str = ""


@dataclass
class LiveConfig:
    """`initialize` configuration.  Field names match schemas/live-interface.v1.json."""
    strategyId: str
    symbols: list
    series: list
    mode: str                       # BarClose | Tick
    maxBarsBack: int
    pointValue: float
    sessionTemplateId: str
    stopMode: str = "Local"         # default for stops/targets; Local | Broker
    stopModes: dict = field(default_factory=dict)   # orderName -> Local | Broker
    timezone: Optional[str] = None  # IANA zone; optional on the wire
    timeOffset: Optional[str] = None
    initialCapital: Optional[float] = None
    marginLong: Optional[float] = None
    marginShort: Optional[float] = None

    def __post_init__(self):
        if self.mode not in ("BarClose", "Tick"):
            raise ValueError(f"mode must be BarClose or Tick, got {self.mode!r}")
        if self.stopMode not in ("Local", "Broker"):
            raise ValueError(f"stopMode must be Local or Broker, got {self.stopMode!r}")
        self.pointValue = float(self.pointValue)
        self.maxBarsBack = int(self.maxBarsBack)
        for name in ("initialCapital", "marginLong", "marginShort"):
            v = getattr(self, name)
            if v is not None and v != "":
                setattr(self, name, float(v))
        norm = []
        for s in self.series:
            if isinstance(s, SeriesSpec):
                norm.append(s)
            else:
                norm.append(SeriesSpec(s.get("id") or s["seriesId"], s["interval"], s.get("symbol") or ""))
        self.series = norm
        self.stopModes = dict(self.stopModes or {})


@dataclass
class OrderIntent:
    kind: str
    intentId: str
    action: str
    qty: str
    orderType: str
    price: str
    stopPrice: str
    timing: str
    stopMode: str
    orderName: str
    fromEntry: str
    ocoGroup: str
    validity: str
    replacesIntentId: str


@dataclass
class CancelIntent:
    kind: str
    intentId: str


@dataclass
class FillReport:
    intentId: str
    price: str
    qty: str
    time: str


@dataclass
class BrokerPosition:
    symbol: str
    qty: str
    avgPrice: Optional[str] = None
    time: Optional[str] = None


# Previous name of the same wire object.
BrokerPositionSnapshot = BrokerPosition


@dataclass
class ReconcileReport:
    theoreticalQty: str
    brokerQty: str
    drift: str
    suggestedAction: str            # None | Review


@dataclass
class Tick:
    time: int                       # exchange timestamp, ms
    price: float
    volume: float = 0.0
    barTime: Optional[int] = None   # open time of the forming bar


Intent = Union[OrderIntent, CancelIntent]


def intent_dict(intent: Intent) -> dict:
    return asdict(intent)


# ---------------------------------------------------------------- session
class LiveStrategy(ABC):
    """Lifecycle a host drives.  `LiveSession` is the reference implementation."""

    @abstractmethod
    def initialize(self, config: LiveConfig): ...

    @abstractmethod
    def warmup(self, history: dict): ...

    @abstractmethod
    def on_bar(self, seriesId: str, bar: Bar) -> list: ...

    @abstractmethod
    def on_tick(self, seriesId: str, tick: Tick) -> list: ...

    @abstractmethod
    def on_fill(self, fill: FillReport): ...

    @abstractmethod
    def reconcile(self, snap: BrokerPositionSnapshot) -> ReconcileReport: ...

    @abstractmethod
    def save_state(self) -> dict: ...

    @abstractmethod
    def restore_state(self, blob: dict): ...

    @abstractmethod
    def position(self) -> dict: ...


class _Tap:
    """Broker hooks installed by a session.  No-op while intents are discarded."""

    def __init__(self, session: "LiveSession"):
        self.s = session

    def on_order_diff(self, added, removed):
        s = self.s
        if not s._emitting:
            return
        replaced = {}
        for od in removed:
            info = s._by_oid.pop(id(od), None)
            if info is None:
                continue
            if any(a.kind == od.kind and a.id == od.id for a in added):
                replaced[id(od)] = info
            else:
                for iid in info["intent_ids"]:
                    s._emit_cancel(iid)
        for od in added:
            prev = None
            for r in removed:
                if r.kind == od.kind and r.id == od.id:
                    prev = replaced.get(id(r))
                    break
            s._announce(od, prev)

    def on_theoretical_fill(self, od, price, pos_before, pos_after):
        s = self.s
        qty = abs(pos_after - pos_before)
        if qty <= 1e-12:
            return
        s._note_theoretical(od, price, qty)
        if not s._emitting:
            return
        info = s._by_oid.get(id(od))
        kind = getattr(s.engine.broker, "_fill_kind", None)
        if info and info["intent_ids"] and (s._is_market(od) or s._stop_mode(od) == "Broker"):
            s._cancel_siblings(info, kind)
            return
        # Local stop/target, unpriced broker exit, trail, or immediate close:
        # the engine filled it; the venue still needs a market.
        s._emit_triggered_market(od, qty, price, pos_before, pos_after)


def _install_tap(broker, tap: _Tap):
    if getattr(broker, "_live_tapped", False):
        broker.listener = tap
        return
    broker._live_tapped = True
    broker.listener = tap
    broker._filled_mark = set()
    broker._silent_remove = set()

    def _wrap_phase(name):
        orig = getattr(broker, name)

        def wrapped(*a, **k):
            broker._silent_remove = set()
            broker._filled_mark = set()
            before = list(broker.pending)
            r = orig(*a, **k)
            if broker.listener is not None:
                removed = [o for o in before if o not in broker.pending
                           and id(o) not in broker._filled_mark
                           and id(o) not in broker._silent_remove]
                if removed:
                    broker.listener.on_order_diff([], removed)
            return r

        setattr(broker, name, wrapped)

    for phase in ("on_bar_open", "on_bar_close", "on_bar_cof"):
        _wrap_phase(phase)

    orig_place = broker.place

    def place(order, close_price):
        before = list(broker.pending)
        orig_place(order, close_price)
        if broker.listener is None:
            return
        after = list(broker.pending)
        added = [o for o in after if o not in before]
        removed = [o for o in before if o not in after]
        for o in removed:
            broker._silent_remove.add(id(o))
        if added or removed:
            broker.listener.on_order_diff(added, removed)

    broker.place = place

    orig_cancel = broker.cancel

    def cancel(id_, *a, **k):
        before = list(broker.pending)
        orig_cancel(id_, *a, **k)
        removed = [o for o in before if o not in broker.pending]
        for o in removed:
            broker._silent_remove.add(id(o))
        if removed and broker.listener is not None:
            broker.listener.on_order_diff([], removed)

    broker.cancel = cancel

    orig_cancel_all = broker.cancel_all

    def cancel_all(*a, **k):
        before = list(broker.pending)
        orig_cancel_all(*a, **k)
        removed = [o for o in before if o not in broker.pending]
        for o in removed:
            broker._silent_remove.add(id(o))
        if removed and broker.listener is not None:
            broker.listener.on_order_diff([], removed)

    broker.cancel_all = cancel_all

    orig_exec = broker._execute

    def _execute(od, price, bar, already_priced=False):
        pos0 = broker.position_size
        broker._filled_mark.add(id(od))
        orig_exec(od, price, bar, already_priced)
        if broker.listener is not None and broker.position_size != pos0:
            broker.listener.on_theoretical_fill(od, broker.last_fill_px, pos0, broker.position_size)

    broker._execute = _execute

    orig_px = broker._process_exit

    def _process_exit(od, p_from, lo, hi, bar):
        pos0 = broker.position_size
        n0 = len(broker.closed)
        orig_px(od, p_from, lo, hi, bar)
        if pos0 != broker.position_size or len(broker.closed) != n0:
            broker._filled_mark.add(id(od))
            if broker.listener is not None:
                broker.listener.on_theoretical_fill(od, broker.last_fill_px, pos0, broker.position_size)

    broker._process_exit = _process_exit


class LiveSession(LiveStrategy):
    def __init__(self, script_cls=None, symbol: Optional[SymbolInfo] = None, engine: Optional[Engine] = None,
                 **engine_kw):
        if engine is not None:
            self.engine = engine
        else:
            if script_cls is None:
                raise TypeError("LiveSession needs a script class or an engine")
            self.engine = Engine(script_cls, symbol, **engine_kw)
        self.engine.ctx.mode = "live"
        self.config: Optional[LiveConfig] = None
        self.primary_id = "Data1"
        self._emitting = True
        self._intrabar = False
        self._historical_replay = False
        self._primed = False
        self._need_announce_resting = False
        self._bucket: list = []
        self._by_oid: dict = {}
        self._seqs: dict = {}
        self._theo: dict = {}          # intentId -> theoretical price string
        self._theo_log: list = []
        self._broker_fills: list = []
        self._slippage: list = []
        self._forming: Optional[Bar] = None
        self._bar_snap = None
        self._boundary = None
        self._sh_done = False
        self._sh_values = None
        self._last_price = None
        self._seen_high = None
        self._seen_low = None
        self.warnings: list = []
        self._tap = _Tap(self)
        _install_tap(self.engine.broker, self._tap)

    @classmethod
    def from_engine(cls, engine: Engine, **cfg):
        s = cls(engine=engine)
        meta = getattr(engine.script, "META", {})
        decl = meta.get("declaration", {}).get("args", {})
        mode = "Tick" if decl.get("calc_on_every_tick") else "BarClose"
        sym = engine.symbol
        spec = SeriesSpec("Data1", str(sym.timeframe), sym.ticker)
        s.initialize(LiveConfig(
            strategyId=cfg.get("strategyId", "strategy"),
            symbols=cfg.get("symbols", [sym.ticker]),
            series=cfg.get("series", [spec]),
            mode=cfg.get("mode", mode),
            maxBarsBack=int(cfg.get("maxBarsBack", 5000)),
            pointValue=cfg.get("pointValue", sym.pointvalue),
            sessionTemplateId=cfg.get("sessionTemplateId", "24x7"),
            stopMode=cfg.get("stopMode", "Local"),
            stopModes=cfg.get("stopModes") or {},
            timezone=cfg.get("timezone", sym.timezone or "UTC"),
            timeOffset=cfg.get("timeOffset"),
            initialCapital=cfg.get("initialCapital"),
            marginLong=cfg.get("marginLong"),
            marginShort=cfg.get("marginShort"),
        ))
        return s

    # ------------------------------------------------------- lifecycle
    def initialize(self, config: LiveConfig):
        if not isinstance(config, LiveConfig):
            config = LiveConfig(**config)
        self.config = config
        if not config.series:
            raise ValueError("initialize: series list is empty")
        self.primary_id = config.series[0].id
        sym = self.engine.symbol
        sym.pointvalue = float(config.pointValue)
        self.engine.ctx.syminfo_pointvalue = sym.pointvalue
        if not config.timezone:
            config.timezone = _offset_tz(config.timeOffset) if config.timeOffset else (sym.timezone or "UTC")
        sym.timezone = config.timezone
        self.engine.ctx.syminfo_timezone = config.timezone
        if config.initialCapital is not None:
            self.engine.broker.cfg.initial_capital = float(config.initialCapital)
        if config.marginLong is not None:
            self.engine.broker.cfg.margin_long = float(config.marginLong)
        if config.marginShort is not None:
            self.engine.broker.cfg.margin_short = float(config.marginShort)
        if config.sessionTemplateId:
            self.engine.ctx.syminfo_session = config.sessionTemplateId
        self.engine.ctx._max_bars_back = int(config.maxBarsBack)
        declared = "Tick" if self._declared_tick() else "BarClose"
        if declared != config.mode:
            self.warnings.append(
                f"strategy declares {declared} (calc_on_every_tick) but initialize mode is {config.mode}; "
                f"the host mode is used")
        return self

    def _declared_tick(self) -> bool:
        meta = getattr(self.engine.script, "META", {})
        return bool(meta.get("declaration", {}).get("args", {}).get("calc_on_every_tick"))

    @property
    def mode(self) -> str:
        return self.config.mode if self.config else "BarClose"

    def prime(self, history: dict):
        """Attach a finished primary series so bar-by-bar `on_bar` matches `Engine.run`.

        Historical `request.security` and `barstate.islastconfirmedhistory` need the
        whole series before the first bar.  Realtime sessions skip `prime` and only
        see bars that have arrived.
        """
        self._ingest_extra(history)
        bars = list(history.get(self.primary_id) or [])
        self.engine.prepare(bars)
        self._historical_replay = True
        self._primed = True
        return self

    def warmup(self, history: dict):
        """Replay history.  Intents are discarded; theoretical state is kept.

        Without a prior `prime`, the history passed here is prepared like a backtest
        (it is the whole series the warmup knows about).
        """
        if not self._primed:
            self.prime(history)
            n = len(self.engine.ctx.all_bars or [])
        else:
            self._ingest_extra(history)
            n = len(list(history.get(self.primary_id) or []))
        self._emitting = False
        self._step_prepared_until(n)
        self._emitting = True
        self._need_announce_resting = True

    def _step_prepared_until(self, n):
        bars = self.engine.ctx.all_bars or []
        start = self.engine.ctx.bar_index + 1
        for i in range(start, min(n, len(bars))):
            self.engine.step(bars[i], i == len(bars) - 1)

    def _ingest_extra(self, history: dict):
        """Secondary series (Data2, ...) are feeds for request.security, not the chart."""
        if not self.config:
            return
        by_id = {s.id: s for s in self.config.series}
        for sid, bars in (history or {}).items():
            if sid == self.primary_id:
                continue
            spec = by_id.get(sid)
            if spec is None:
                continue
            key = (spec.symbol, spec.interval)
            self.engine.ctx.extra_data[key] = list(bars)
            self.engine.ctx.extra_data[spec.symbol] = list(bars)

    def on_bar(self, seriesId: str, bar: Bar):
        if self.config is None:
            raise RuntimeError("LiveSession.initialize was not called")
        if seriesId != self.primary_id:
            spec = next((s for s in self.config.series if s.id == seriesId), None)
            if spec is None:
                return []
            key = (spec.symbol, spec.interval)
            prev = list(self.engine.ctx.extra_data.get(key) or [])
            if not prev or prev[-1].time != bar.time:
                prev.append(bar)
            else:
                prev[-1] = bar
            self.engine.ctx.extra_data[key] = prev
            self.engine.ctx.extra_data[spec.symbol] = prev
            return []
        bar = self._norm_bar(bar)
        self._bucket = []
        self._emitting = True
        if self._need_announce_resting:
            self._need_announce_resting = False
            self._announce_resting()
        prior: list = []
        if self._forming is not None and bar.time == self._forming.time:
            return self._confirm_forming(bar)
        if self._forming is not None:
            prior = self._confirm_forming(self._forming)
        if not self._historical_replay:
            ctx = self.engine.ctx
            ctx.barstate_ishistory = False
            ctx.barstate_isrealtime = True
            ctx.barstate_isconfirmed = True
            ctx.barstate_isnew = True
        self._intrabar = False
        self.engine.step(bar, self._upcoming_is_last())
        out = prior + list(self._bucket)
        self._bucket = []
        return out

    def on_tick(self, seriesId: str, tick: Tick):
        if self.mode != "Tick":
            raise RuntimeError("on_tick is only valid when initialize mode is Tick")
        if self.config is None:
            raise RuntimeError("LiveSession.initialize was not called")
        if seriesId != self.primary_id:
            return []
        if not isinstance(tick, Tick):
            tick = Tick(as_ms(tick["time"]), as_float(tick["price"]), as_float(tick.get("volume") or 0.0),
                        barTime=as_ms(tick["barTime"]) if tick.get("barTime") else None)
        elif isinstance(tick.time, str):
            tick = Tick(as_ms(tick.time), as_float(tick.price), as_float(tick.volume or 0.0), tick.barTime)
        self._bucket = []
        self._emitting = True
        self._intrabar = True
        try:
            if self._need_announce_resting:
                self._need_announce_resting = False
                self._announce_resting()
            bar_time = tick.barTime if tick.barTime is not None else self._floor_time(tick.time)
            prior: list = []
            if self._forming is None or self._forming.time != bar_time:
                if self._forming is not None:
                    self._intrabar = False
                    prior = self._confirm_forming(self._forming)
                    self._intrabar = True
                bar = Bar(bar_time, tick.price, tick.price, tick.price, tick.price, tick.volume,
                          bar_time + self._tf_ms())
                self._start_forming(bar)
            else:
                self._continue_forming(tick.price, tick.volume)
            out = prior + list(self._bucket)
            self._bucket = []
            return out
        finally:
            self._intrabar = False

    def on_fill(self, fill: FillReport):
        """Record a venue fill.  Does not change the theoretical position."""
        if not isinstance(fill, FillReport):
            fill = FillReport(**fill)
        self._broker_fills.append(asdict(fill))
        theo = self._theo.get(fill.intentId)
        slip = None
        if theo is not None:
            slip = dec(parse_dec(fill.price) - parse_dec(theo))
        self._slippage.append({
            "intentId": fill.intentId,
            "theoreticalPrice": theo,
            "brokerPrice": fill.price,
            "brokerQty": fill.qty,
            "slippage": slip,
            "time": fill.time,
        })

    def reconcile(self, snap: BrokerPosition) -> ReconcileReport:
        if not isinstance(snap, BrokerPosition):
            snap = BrokerPosition(**snap)
        theo = parse_dec(self.position()["qty"])
        broker = parse_dec(snap.qty)
        drift = broker - theo
        # "None" is the enum value for no suggested action (not JSON null).
        action = "None" if abs(drift) <= 1e-9 else "Review"
        return ReconcileReport(dec(theo), dec(broker), dec(drift), action)

    def position(self) -> dict:
        b = self.engine.broker
        q = b.position_size
        if q > 1e-12:
            mp = "Long"
        elif q < -1e-12:
            mp = "Short"
        else:
            mp = "Flat"
        names = []
        for t in b.open:
            if t.entry_id not in names:
                names.append(t.entry_id)
        avg = b.position_avg_price
        return {
            "qty": dec(q),
            "avgEntry": "0" if is_na(avg) else dec(avg),
            "openEntries": names,
            "marketPosition": mp,
        }

    def save_state(self) -> dict:
        enc = stateblob._Enc()
        snap = None if self._bar_snap is None else enc(self._bar_snap)
        return {
            "version": LIVE_INTERFACE_VERSION,
            "engine": "pine2py",
            "runtime": stateblob.dump_engine(self.engine),
            "session": {
                "strategyId": self.config.strategyId,
                "mode": self.mode,
                "stopMode": self.config.stopMode,
                "stopModes": dict(self.config.stopModes),
                "primaryId": self.primary_id,
                "historicalReplay": self._historical_replay,
                "primed": self._primed,
                "needAnnounce": self._need_announce_resting,
                "seqs": {f"{a}|{b}": n for (a, b), n in self._seqs.items()},
                "announced": list(self._by_oid.values()),
                "theo": self._theo,
                "theoLog": self._theo_log,
                "brokerFills": self._broker_fills,
                "slippage": self._slippage,
                "forming": None if self._forming is None else stateblob._bar_out(self._forming),
                "barSnap": snap,
                "boundary": None if self._boundary is None else enc(self._boundary),
                "shDone": self._sh_done,
                "shValues": None if self._sh_values is None else {k: stateblob._f(v) for k, v in self._sh_values.items()},
                "lastPrice": stateblob._f(self._last_price) if isinstance(self._last_price, float) else self._last_price,
                "seenHigh": self._seen_high,
                "seenLow": self._seen_low,
                "warnings": list(self.warnings),
            },
        }

    def restore_state(self, blob: dict):
        if blob.get("engine") != "pine2py":
            raise ValueError(f"state blob is for engine {blob.get('engine')!r}")
        if blob.get("version") != LIVE_INTERFACE_VERSION:
            raise ValueError(f"unsupported live state version {blob.get('version')!r}")
        stateblob.load_engine(self.engine, blob["runtime"])
        # load_engine replaced script state but the broker object (and its hooks) is the same
        self.engine.broker.listener = self._tap
        s = blob["session"]
        self._historical_replay = s["historicalReplay"]
        self._primed = s["primed"]
        self._need_announce_resting = s["needAnnounce"]
        self._seqs = {}
        for k, n in s["seqs"].items():
            a, _, b = k.partition("|")
            self._seqs[(int(a), b)] = n
        self._theo = dict(s.get("theo") or {})
        self._theo_log = list(s.get("theoLog") or [])
        self._broker_fills = list(s.get("brokerFills") or [])
        self._slippage = list(s.get("slippage") or [])
        self.warnings = list(s.get("warnings") or [])
        self._by_oid = {}
        # pending orders are new objects; reattach announcements by (kind, id, seq)
        pending = {(o.kind, o.id, o.seq): o for o in self.engine.broker.pending}
        for info in s.get("announced") or []:
            od = pending.get((info.get("kind"), info.get("id"), info.get("seq")))
            if od is not None:
                self._by_oid[id(od)] = info
        g = self.engine.script.on_bar.__globals__
        self._bar_snap = None if not s.get("barSnap") else stateblob._decode_with(s["barSnap"], g)
        self._boundary = None if not s.get("boundary") else stateblob._decode_with(s["boundary"], g)
        self._forming = None if not s.get("forming") else stateblob._bar_in(s["forming"])
        self._sh_done = s.get("shDone") or False
        sv = s.get("shValues")
        self._sh_values = None if sv is None else {k: stateblob._fin(v, na=True) for k, v in sv.items()}
        self._last_price = stateblob._fin(s.get("lastPrice"), na=True) if not isinstance(s.get("lastPrice"), (int, float)) or s.get("lastPrice") is None else s.get("lastPrice")
        self._seen_high = s.get("seenHigh")
        self._seen_low = s.get("seenLow")
        self._bucket = []

    # ------------------------------------------------------- intents
    def _announce_resting(self):
        for od in list(self.engine.broker.pending):
            if id(od) not in self._by_oid:
                self._announce(od, None)

    def _stop_mode(self, od) -> str:
        if self._is_market(od):
            return "Broker"
        name = od.id
        if self.config and name in self.config.stopModes:
            return self.config.stopModes[name]
        return self.config.stopMode if self.config else "Local"

    @staticmethod
    def _is_market(od) -> bool:
        if od.kind in ("close", "close_all"):
            return True
        if od.kind in ("entry", "order"):
            return od.limit is None and od.stop is None
        return False

    def _announce(self, od, prev):
        if self._is_local_resting(od):
            self._by_oid[id(od)] = self._info(od, [], [])
            return
        built = self._build(od, prev)
        if not built:
            self._by_oid[id(od)] = self._info(od, [], [])
            return
        intents, sides = built
        self._by_oid[id(od)] = self._info(od, [i.intentId for i in intents], sides)
        # supersede old sides that this replace did not carry forward
        if prev:
            new_sides = {s for s, _ in sides}
            for s, iid in prev.get("sides") or []:
                if s not in new_sides:
                    self._emit_cancel(iid)
        self._bucket.extend(intents)

    def _info(self, od, intent_ids, sides):
        return {"kind": od.kind, "id": od.id, "seq": od.seq, "intent_ids": list(intent_ids),
                "sides": [[a, b] for a, b in sides]}

    def _is_local_resting(self, od) -> bool:
        if self._is_market(od):
            return False
        if od.kind == "exit" and self._stop_mode(od) == "Local":
            return True
        if od.kind in ("entry", "order") and not self._is_market(od) and self._stop_mode(od) == "Local":
            return True
        return False

    def _timing(self, market: bool) -> str:
        if self._intrabar:
            return "Intrabar"
        poc = bool(self.engine.broker.cfg.process_orders_on_close)
        if market and poc:
            return "ThisBarClose"
        if market:
            return "NextBarOpen"
        # resting orders become active at the close they were submitted on when
        # process_orders_on_close is set, otherwise from the next bar's open
        return "ThisBarClose" if poc else "NextBarOpen"

    def _next_seq(self, name) -> int:
        bi = self.engine.ctx.bar_index
        key = (bi, name)
        n = self._seqs.get(key, 0) + 1
        self._seqs[key] = n
        return n

    def _new_id(self, name, seq) -> str:
        return f"{self.config.strategyId}:{self.engine.ctx.bar_index}:{name}:{seq}"

    def _intent(self, iid, action, qty, order_type, price, stop_price, timing, stop_mode,
                order_name, from_entry, oco, validity, replaces):
        return OrderIntent(
            ORDER, iid, action, dec(qty), order_type, wire_px(price), wire_px(stop_price),
            timing, stop_mode, wire_str(order_name), wire_str(from_entry), wire_str(oco),
            validity, wire_str(replaces))

    def _build(self, od, prev):
        b = self.engine.broker
        name = "close_all" if od.kind == "close_all" else od.id
        prev_sides = {s: iid for s, iid in (prev.get("sides") if prev else []) or []}
        if self._is_market(od):
            legs = self._market_legs(b, od)
            intents = []
            sides = []
            for action, qty in legs:
                if qty <= 1e-12:
                    continue
                seq = self._next_seq(name)
                iid = self._new_id(name, seq)
                intents.append(self._intent(
                    iid, action, qty, "Market", None, None, self._timing(True),
                    "Broker", name, od.from_entry, od.oca_name, "OneBar",
                    prev_sides.get("market")))
                sides.append(("market", iid))
            return (intents, sides) if intents else None
        # resting entry/order or broker exit
        if od.kind in ("entry", "order"):
            return self._resting_entry(b, od, name, prev_sides)
        return self._resting_exit(b, od, name, prev_sides)

    def _market_legs(self, b, od):
        if od.kind in ("close", "close_all"):
            qty = self._close_qty(b, od)
            pos = b.position_size
            if pos > 1e-12 or (od.kind == "close" and self._entry_dir(b, od) > 0):
                return [("Sell", qty)]
            return [("BuyToCover", qty)]
        d = 1 if od.direction == "long" else -1
        qty = abs(od.qty or 0.0)
        pos = b.position_size
        if od.kind == "entry" and pos * d < -1e-12:
            return [("BuyToCover" if pos < 0 else "Sell", abs(pos)),
                    ("Buy" if d > 0 else "SellShort", qty)]
        if od.kind == "order" and pos * d < -1e-12:
            closing = min(qty, abs(pos))
            legs = [("BuyToCover" if pos < 0 else "Sell", closing)]
            if qty - closing > 1e-12:
                legs.append(("Buy" if d > 0 else "SellShort", qty - closing))
            return legs
        if d > 0:
            return [("Buy", qty)]
        return [("SellShort", qty)]

    def _entry_dir(self, b, od) -> int:
        for t in b.open:
            if od.from_entry in (None, t.entry_id) or t.entry_id == od.id:
                return t.direction
        if b.position_size < -1e-12:
            return -1
        return 1

    def _close_qty(self, b, od) -> float:
        if od.kind == "close_all":
            return abs(b.position_size)
        if od.qty is not None and not is_na(od.qty):
            return abs(od.qty)
        base = b._ledger_qty(od.id) if od.kind == "close" else abs(b.position_size)
        if not base:
            base = abs(b.position_size)
        if od.qty_percent is not None and not is_na(od.qty_percent):
            return abs(base * od.qty_percent / 100.0)
        return abs(base)

    def _resting_entry(self, b, od, name, prev_sides):
        if od.limit is not None and od.stop is not None:
            otype, price, stop = "StopLimit", od.limit, od.stop
            side = "stop_limit"
        elif od.stop is not None:
            otype, price, stop = "Stop", None, od.stop
            side = "stop"
        else:
            otype, price, stop = "Limit", od.limit, None
            side = "limit"
        d = 1 if od.direction == "long" else -1
        action = "Buy" if d > 0 else "SellShort"
        qty = abs(od.qty or 0.0)
        if qty <= 1e-12:
            return None
        seq = self._next_seq(name)
        iid = self._new_id(name, seq)
        intent = self._intent(
            iid, action, qty, otype, price, stop, self._timing(False),
            self._stop_mode(od), name, None, od.oca_name, "GTC", prev_sides.get(side))
        return [intent], [(side, iid)]

    def _resting_exit(self, b, od, name, prev_sides):
        limit, stop = self._exit_prices(b, od)
        has_trail = od.trail_offset is not None and (od.trail_price is not None or od.trail_points is not None)
        if limit is None and stop is None:
            # profit/loss not priceable yet, or a pure trail: announce later / on trigger
            if has_trail:
                stop = self._trail_stop_price(b, od)
            if limit is None and stop is None:
                return None
        action = "Sell" if self._entry_dir(b, od) > 0 else "BuyToCover"
        qty = self._protected_qty(b, od)
        if qty <= 1e-12:
            return None
        oco = od.oca_name
        both = limit is not None and stop is not None
        if both and not oco:
            oco = f"{od.id}|{od.from_entry or ''}"
        mode = self._stop_mode(od)
        intents, sides = [], []
        if limit is not None and stop is not None:
            for side, otype, price, sp in (("limit", "Limit", limit, None), ("stop", "Stop", None, stop)):
                seq = self._next_seq(name)
                iid = self._new_id(name, seq)
                intents.append(self._intent(
                    iid, action, qty, otype, price, sp, self._timing(False),
                    mode, name, od.from_entry, oco, "GTC", prev_sides.get(side)))
                sides.append((side, iid))
        elif stop is not None:
            seq = self._next_seq(name)
            iid = self._new_id(name, seq)
            intents.append(self._intent(
                iid, action, qty, "Stop", None, stop, self._timing(False),
                mode, name, od.from_entry, oco, "GTC", prev_sides.get("stop")))
            sides.append(("stop", iid))
        else:
            seq = self._next_seq(name)
            iid = self._new_id(name, seq)
            intents.append(self._intent(
                iid, action, qty, "Limit", limit, None, self._timing(False),
                mode, name, od.from_entry, oco, "GTC", prev_sides.get("limit")))
            sides.append(("limit", iid))
        return intents, sides

    def _protected_qty(self, b, od) -> float:
        trades = [t for t in b.open if od.from_entry in (None, t.entry_id)]
        if od.qty is not None and not is_na(od.qty):
            return abs(od.qty)
        if od.qty_percent is not None and not is_na(od.qty_percent) and trades:
            return abs(sum(t.orig_qty * od.qty_percent / 100.0 for t in trades))
        if trades:
            return abs(sum(t.qty for t in trades))
        return abs(b.position_size)

    def _exit_prices(self, b, od):
        mt = b.cfg.mintick or 0.0
        trades = [t for t in b.open if od.from_entry in (None, t.entry_id)]
        limit, stop = od.limit, od.stop
        if trades and mt:
            t = trades[0]
            if limit is None and od.profit is not None and not is_na(od.profit):
                limit = t.entry_price + t.direction * od.profit * mt
            if stop is None and od.loss is not None and not is_na(od.loss):
                stop = t.entry_price - t.direction * od.loss * mt
        return limit, stop

    def _trail_stop_price(self, b, od):
        mt = b.cfg.mintick or 0.0
        if not mt or od.trail_offset is None:
            return None
        import math
        off = math.floor(od.trail_offset + 1e-9) * mt
        for t in b.open:
            if od.from_entry not in (None, t.entry_id):
                continue
            stt = (od.trail_state or {}).get(id(t)) or {}
            if stt.get("on") and "best" in stt:
                return stt["best"] - off if t.direction > 0 else stt["best"] + off
        return None

    def _emit_cancel(self, intent_id: str):
        if any(isinstance(x, CancelIntent) and x.intentId == intent_id for x in self._bucket):
            return
        self._bucket.append(CancelIntent(CANCEL, intent_id))

    def _cancel_siblings(self, info, kind):
        sides = info.get("sides") or []
        if len(sides) < 2:
            return
        if kind == "trail":
            for _, iid in sides:
                self._emit_cancel(iid)
            return
        if not any(s == kind for s, _ in sides):
            return
        for s, iid in sides:
            if s != kind:
                self._emit_cancel(iid)

    def _emit_triggered_market(self, od, qty, price, pos_before, pos_after):
        name = "close_all" if od.kind == "close_all" else od.id
        if pos_after > pos_before:
            # position became longer (or less short)
            action = "Buy" if pos_before >= -1e-12 else "BuyToCover"
            if pos_before < -1e-12 and pos_after > 1e-12:
                # reversal already represented by two legs when the order was a market
                # entry announced up front.  This path is the unannounced fill.
                self._emit_one_market(name, "BuyToCover", abs(pos_before), price, od)
                self._emit_one_market(name, "Buy", pos_after, price, od)
                return
        else:
            action = "Sell" if pos_before > 1e-12 else "SellShort"
            if pos_before > 1e-12 and pos_after < -1e-12:
                self._emit_one_market(name, "Sell", abs(pos_before), price, od)
                self._emit_one_market(name, "SellShort", abs(pos_after), price, od)
                return
        self._emit_one_market(name, action, qty, price, od)

    def _emit_one_market(self, name, action, qty, price, od):
        if qty <= 1e-12:
            return
        seq = self._next_seq(name)
        iid = self._new_id(name, seq)
        # The level traded on the bar's price path (or on a tick).  A close-phase
        # fill (process_orders_on_close) is ThisBarClose; everything else is Intrabar.
        timing = "ThisBarClose" if (not self._intrabar and self.engine.broker._phase == "close") else "Intrabar"
        intent = self._intent(
            iid, action, qty, "Market", None, None, timing, "Local",
            name, getattr(od, "from_entry", None), None, "OneBar", None)
        self._bucket.append(intent)
        self._theo[iid] = dec(price)
        self._by_oid.setdefault(id(od), self._info(od, [], []))
        self._by_oid[id(od)]["intent_ids"].append(iid)
        self._by_oid[id(od)]["sides"].append(["market", iid])

    def _note_theoretical(self, od, price, qty):
        info = self._by_oid.get(id(od))
        iid = None
        if info and info["intent_ids"]:
            iid = info["intent_ids"][0]
            if iid not in self._theo:
                self._theo[iid] = dec(price)
        self._theo_log.append({
            "intentId": iid,
            "orderName": getattr(od, "id", None),
            "price": dec(price),
            "qty": dec(qty),
            "time": iso_ms(self._fill_time(), self._tz()),
            "barIndex": self.engine.ctx.bar_index,
        })

    def _fill_time(self):
        bar = self.engine.broker.bar or {}
        if self.engine.broker._phase == "close":
            return bar.get("time")
        return bar.get("time")

    def _tz(self):
        return (self.config.timezone if self.config else None) or self.engine.symbol.timezone or "UTC"

    # ------------------------------------------------------- ticks
    def _tf_ms(self) -> int:
        return int(lib.tf_seconds(self.engine.symbol.timeframe) * 1000)

    def _floor_time(self, t: int) -> int:
        span = self._tf_ms() or 1
        return int(t) // span * span

    def _norm_bar(self, bar: Bar) -> Bar:
        if not isinstance(bar, Bar):
            bar = Bar(as_ms(bar["time"]), as_float(bar["open"]), as_float(bar["high"]), as_float(bar["low"]),
                      as_float(bar["close"]), as_float(bar.get("volume") or 0.0),
                      as_ms(bar["time_close"]) if bar.get("time_close") else None)
        if bar.time_close is None:
            fill_time_close([bar], self.engine.symbol.timeframe)
        return bar

    def _upcoming_is_last(self) -> bool:
        lb = self.engine.ctx.last_bar_index
        if lb is None or (isinstance(lb, float) and lb != lb):
            return False
        return self.engine.ctx.bar_index + 1 == lb

    def _bd(self, bar: Bar):
        return {"time": bar.time, "open": bar.open, "high": bar.high, "low": bar.low,
                "close": bar.close, "index": self.engine.ctx.bar_index}

    def _push_only(self, bar: Bar, confirmed: bool, is_new: bool):
        eng = self.engine
        eng._note_seen(bar)
        eng.ctx.push_bar(bar, is_last=False)
        eng.ctx.barstate_isnew = is_new
        eng.ctx.barstate_isconfirmed = confirmed
        eng.ctx.barstate_ishistory = False
        eng.ctx.barstate_isrealtime = True

    def _run_script(self, confirmed: bool, is_new: bool):
        eng = self.engine
        eng.ctx.barstate_isconfirmed = confirmed
        eng.ctx.barstate_isnew = is_new
        if not self._sh_done:
            eng._record_sh()
            self._sh_done = True
            self._sh_values = {k: (v[-1] if v else None) for k, v in eng.ctx.SH.items()}
        elif self._sh_values:
            for k, val in self._sh_values.items():
                if val is not None and k in eng.ctx.SH:
                    eng.ctx.SH[k].append(val)
        eng.script.on_bar(eng.ctx)

    def _start_forming(self, bar: Bar):
        eng = self.engine
        self._boundary = eng.ctx.capture_boundary()
        self._push_only(bar, confirmed=False, is_new=True)
        eng.broker.on_bar_open(self._bd(bar))
        self._bar_snap = eng._snapshot()
        self._sh_done = False
        self._sh_values = None
        self._last_price = bar.close
        self._seen_high = bar.high
        self._seen_low = bar.low
        self._forming = bar
        self._run_script(confirmed=False, is_new=True)

    def _continue_forming(self, price, volume):
        eng = self.engine
        bar = self._forming
        eng.restore_script_snapshot(self._bar_snap)
        eng.ctx.restore_boundary(self._boundary)
        bar.high = max(bar.high, price)
        bar.low = min(bar.low, price)
        bar.close = price
        bar.volume = (bar.volume or 0.0) + (volume or 0.0)
        self._push_only(bar, confirmed=False, is_new=False)
        if price != self._last_price:
            eng.broker._process_price_orders(self._last_price, price, self._bd(bar))
            eng.broker.price = price
        self._last_price = price
        self._seen_high = max(self._seen_high, price)
        self._seen_low = min(self._seen_low, price)
        self._run_script(confirmed=False, is_new=False)

    def _confirm_forming(self, bar: Bar):
        eng = self.engine
        self._intrabar = False
        if self._bar_snap is not None:
            eng.restore_script_snapshot(self._bar_snap)
        if self._boundary is not None:
            eng.ctx.restore_boundary(self._boundary)
        bar = self._norm_bar(bar)
        self._push_only(bar, confirmed=True, is_new=False)
        self._cover_unseen(bar)
        self._run_script(confirmed=True, is_new=False)
        eng.broker.on_bar_close(self._bd(bar), path_done=True)
        self._forming = None
        self._bar_snap = None
        self._boundary = None
        self._sh_done = False
        out = list(self._bucket)
        self._bucket = []
        return out

    def _cover_unseen(self, bar: Bar):
        b = self.engine.broker
        bd = self._bd(bar)
        last = self._last_price if self._last_price is not None else bar.open
        pts = [last]
        if self._seen_high is None or bar.high > self._seen_high + 1e-12:
            pts.append(bar.high)
        if self._seen_low is None or bar.low < self._seen_low - 1e-12:
            pts.append(bar.low)
        if pts[-1] != bar.close:
            pts.append(bar.close)
        for a, c in zip(pts, pts[1:]):
            if a != c:
                b._process_price_orders(a, c, bd)
        b.price = bar.close
        self._last_price = bar.close


# ---------------------------------------------------------------- adapters
class ExecutionAdapter:
    """Venue adapter.  `submit` receives OrderIntent and CancelIntent.

    The default `submit` turns a Market intent into `submit_market` so an
    adapter written against the v0 hook still receives a signed quantity.
    Resting orders are ignored unless overridden.  The adapter's position is
    the venue position; it never writes the engine's theoretical position.
    """

    def position(self) -> float:
        raise NotImplementedError

    def submit_market(self, qty: float, tag: str = "") -> None:
        raise NotImplementedError

    def submit(self, intent: Intent) -> None:
        if isinstance(intent, CancelIntent) or getattr(intent, "kind", None) == CANCEL:
            return
        if getattr(intent, "orderType", None) != "Market":
            return
        q = parse_dec(intent.qty)
        if intent.action in ("Sell", "SellShort"):
            q = -q
        self.submit_market(q, intent.orderName)


class PaperAdapter(ExecutionAdapter):
    """Paper venue.  Market intents change the paper position immediately.
    Resting Stop/Limit/StopLimit intents are held, not filled here — the
    engine's theoretical fills stay independent (reconcile reports drift)."""

    def __init__(self):
        self.pos = 0.0
        self.log = []
        self.resting = {}
        self.queued = []          # NextBarOpen markets, filled on the next on_bar_open

    def position(self):
        return self.pos

    def submit_market(self, qty, tag=""):
        self.pos += qty
        self.log.append((time.time(), qty, tag))
        side = "BUY" if qty > 0 else "SELL"
        print(f"[paper] market {side} {abs(qty)} ({tag}) -> position {self.pos}")

    def on_bar_open(self):
        """Fill markets that were staged at the previous bar close for this open."""
        queued, self.queued = self.queued, []
        for intent in queued:
            self._fill_market(intent)

    def _fill_market(self, intent):
        q = parse_dec(intent.qty)
        if intent.action in ("Sell", "SellShort"):
            q = -q
        self.submit_market(q, intent.orderName)

    def submit(self, intent: Intent):
        if isinstance(intent, CancelIntent) or getattr(intent, "kind", None) == CANCEL:
            self.resting.pop(intent.intentId, None)
            self.queued = [q for q in self.queued if q.intentId != intent.intentId]
            print(f"[paper] cancel {intent.intentId}")
            return
        if intent.orderType == "Market":
            if intent.timing == "NextBarOpen":
                self.queued.append(intent)
                print(f"[paper] stage {intent.action} {intent.qty} {intent.orderName} for next open")
                return
            self._fill_market(intent)
            return
        replaced = intent.replacesIntentId
        if replaced:
            self.resting.pop(replaced, None)
        self.resting[intent.intentId] = intent
        print(f"[paper] {intent.orderType} {intent.action} {intent.qty} {intent.orderName} "
              f"({intent.intentId})")


class LiveRunner:
    """Confirmed-bar driver on top of `LiveSession`.

    `on_bar` forwards each intent to the adapter as soon as the bar that
    placed the order has been evaluated.  A `NextBarOpen` market is therefore
    in the adapter's hands before the next bar exists, which is the fill time
    the theoretical model uses.  The old target-minus-current market, sent
    only after the fill bar had closed, is gone.
    """

    def __init__(self, engine: Engine, adapter: ExecutionAdapter, min_qty: float = 1e-9, **cfg):
        self.engine = engine
        self.adapter = adapter
        self.min_qty = min_qty
        self.session = LiveSession.from_engine(engine, **cfg)

    def warmup(self, bars):
        self.session.warmup({self.session.primary_id: list(bars)})

    def on_bar(self, bar: Bar):
        if hasattr(self.adapter, "on_bar_open"):
            self.adapter.on_bar_open()
        intents = self.session.on_bar(self.session.primary_id, bar)
        for it in intents:
            if getattr(it, "kind", None) == ORDER and it.orderType == "Market":
                if abs(parse_dec(it.qty)) <= self.min_qty:
                    continue
            submit = getattr(self.adapter, "submit", None)
            if submit is not None:
                submit(it)
            elif getattr(it, "kind", None) == ORDER and it.orderType == "Market":
                q = parse_dec(it.qty)
                if it.action in ("Sell", "SellShort"):
                    q = -q
                self.adapter.submit_market(q, it.orderName)
        return intents

    def run(self, feed: Iterator[Bar]):
        for bar in feed:
            self.on_bar(bar)


class BinanceKlineFeed:
    """Polls Binance public REST klines and yields each newly *closed* bar."""

    URL = "https://api.binance.com/api/v3/klines?symbol={s}&interval={i}&limit={n}"

    def __init__(self, symbol="BTCUSDC", interval="4h", poll_seconds=10.0):
        self.symbol, self.interval, self.poll = symbol, interval, poll_seconds
        self.last_open: Optional[int] = None

    def _fetch(self, n):
        with urllib.request.urlopen(self.URL.format(s=self.symbol, i=self.interval, n=n), timeout=20) as r:
            rows = json.loads(r.read())
        now = int(time.time() * 1000)
        return [Bar(int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5]), int(k[6]) + 1)
                for k in rows if int(k[6]) < now]          # closed bars only

    def history(self, n=1000):
        bars = self._fetch(n)
        if bars:
            self.last_open = bars[-1].time
        return bars

    def __iter__(self):
        while True:
            for b in self._fetch(3):
                if self.last_open is None or b.time > self.last_open:
                    self.last_open = b.time
                    yield b
            time.sleep(self.poll)
