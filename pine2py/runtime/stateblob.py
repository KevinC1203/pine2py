"""Versioned JSON save/restore for a live engine.

The blob is pine2py-specific (a C# host persists its own runtime).  What the
shared contract requires is: JSON, a version, and restore-then-continue equal
to an uninterrupted run.  The wire envelope is `{version, engine: "pine2py"}`;
this module is the `runtime` object inside that envelope.

Security bookkeeping (`__vals`, `__frame`, `__ltf`, ...) is omitted.  On the
next `request.security` the higher-timeframe context is rebuilt from the
restored bars and the expression is replayed, which yields the same value as
a continuous run.
"""
from __future__ import annotations

import math
from collections import deque
from datetime import date, datetime

from .engine import Bar
from .series import NA, Series, PineObject, is_na

_SEC = {"__vals", "__next", "__frame", "__ltf", "__last_want", "__last", "__invalid"}


def _unset():
    from .prelude import UNSET
    return UNSET


class _Enc:
    def __init__(self):
        self.memo = {}
        self.n = 0

    def __call__(self, obj):
        if obj is None or isinstance(obj, str):
            return obj
        if isinstance(obj, bool):
            return obj
        if isinstance(obj, int):
            return obj
        if isinstance(obj, float):
            if obj != obj:
                return {"$": "na"}
            if obj == math.inf:
                return {"$": "pinf"}
            if obj == -math.inf:
                return {"$": "ninf"}
            return obj
        if obj is _unset():
            return {"$": "unset"}
        i = id(obj)
        if i in self.memo:
            return {"$": "ref", "id": self.memo[i]}
        self.n += 1
        oid = self.n
        self.memo[i] = oid
        return self._box(obj, oid)

    def _box(self, obj, oid):
        if isinstance(obj, Series):
            return {"$": "series", "id": oid, "buf": [self(x) for x in obj.buf],
                    "last_bar": obj.last_bar, "maxlen": obj.maxlen}
        if isinstance(obj, deque):
            return {"$": "deque", "id": oid, "items": [self(x) for x in obj], "maxlen": obj.maxlen}
        if isinstance(obj, Bar):
            return {"$": "bar", "id": oid, "time": obj.time, "open": obj.open, "high": obj.high,
                    "low": obj.low, "close": obj.close, "volume": obj.volume,
                    "time_close": obj.time_close}
        if isinstance(obj, date) and not isinstance(obj, datetime):
            return {"$": "date", "id": oid, "iso": obj.isoformat()}
        if isinstance(obj, datetime):
            return {"$": "datetime", "id": oid, "iso": obj.isoformat()}
        if isinstance(obj, PineObject):
            return {"$": "obj", "id": oid, "cls": type(obj).__name__,
                    "fields": [[s, self(getattr(obj, s))] for s in obj.__slots__]}
        # drawing objects (imported lazily: drawing imports series only)
        name = type(obj).__name__
        if name == "Drawing":
            return {"$": "drawing", "id": oid, "kind": obj.kind, "f": self(obj.f), "deleted": obj.deleted}
        if name == "ChartPoint":
            return {"$": "point", "id": oid, "time": self(obj.time), "index": self(obj.index),
                    "price": self(obj.price)}
        if isinstance(obj, dict):
            items = [[self(k), self(v)] for k, v in obj.items() if k not in _SEC]
            return {"$": "dict", "id": oid, "items": items}
        if isinstance(obj, list):
            return {"$": "list", "id": oid, "items": [self(x) for x in obj]}
        if isinstance(obj, tuple):
            return {"$": "tuple", "id": oid, "items": [self(x) for x in obj]}
        if isinstance(obj, set):
            return {"$": "set", "id": oid, "items": [self(x) for x in obj]}
        raise TypeError(f"cannot save live state value of type {type(obj).__name__}")


class _Dec:
    def __init__(self, globals_):
        self.g = globals_
        self.objs = {}

    def __call__(self, node):
        if not isinstance(node, dict) or "$" not in node:
            if isinstance(node, list):
                return [self(x) for x in node]
            return node
        kind = node["$"]
        if kind == "ref":
            return self.objs[node["id"]]
        if kind == "na":
            return NA
        if kind == "pinf":
            return math.inf
        if kind == "ninf":
            return -math.inf
        if kind == "unset":
            return _unset()
        oid = node.get("id")
        obj = self._make(node, kind)
        if oid is not None:
            self.objs[oid] = obj
        self._fill(obj, node, kind)
        return obj

    def _make(self, node, kind):
        if kind == "series":
            return Series(node.get("maxlen") or 10000)
        if kind == "deque":
            return deque(maxlen=node.get("maxlen"))
        if kind == "bar":
            return Bar(0, 0.0, 0.0, 0.0, 0.0)
        if kind == "date":
            return date.fromisoformat(node["iso"])
        if kind == "datetime":
            return datetime.fromisoformat(node["iso"])
        if kind == "obj":
            cls = self.g[node["cls"]]
            return object.__new__(cls)
        if kind == "drawing":
            from .drawing import Drawing
            return Drawing(node["kind"], {})
        if kind == "point":
            from .drawing import ChartPoint
            return ChartPoint()
        if kind == "dict":
            return {}
        if kind == "list":
            return []
        if kind == "tuple":
            return []
        if kind == "set":
            return set()
        raise TypeError(f"unknown state tag {kind!r}")

    def _fill(self, obj, node, kind):
        if kind == "series":
            obj.buf = [self(x) for x in node["buf"]]
            obj.last_bar = node["last_bar"]
            obj.maxlen = node["maxlen"]
        elif kind == "deque":
            obj.extend(self(x) for x in node["items"])
        elif kind == "bar":
            obj.time = node["time"]
            obj.open = node["open"]
            obj.high = node["high"]
            obj.low = node["low"]
            obj.close = node["close"]
            obj.volume = node["volume"]
            obj.time_close = node["time_close"]
        elif kind == "obj":
            for name, val in node["fields"]:
                setattr(obj, name, self(val))
        elif kind == "drawing":
            obj.f = self(node["f"])
            obj.deleted = node["deleted"]
        elif kind == "point":
            obj.time = self(node["time"])
            obj.index = self(node["index"])
            obj.price = self(node["price"])
        elif kind == "dict":
            for k, v in node["items"]:
                obj[self(k)] = self(v)
        elif kind == "list":
            obj.extend(self(x) for x in node["items"])
        elif kind == "tuple":
            obj.extend(self(x) for x in node["items"])
            # replaced below — tuples are immutable, so _make returned a list placeholder
        elif kind == "set":
            obj.update(self(x) for x in node["items"])

def _decode_with(node, globals_):
    dec = _Dec(globals_)
    orig_call = dec.__call__

    def rec(n):
        if isinstance(n, dict) and n.get("$") == "tuple":
            oid = n.get("id")
            # register a placeholder list so cycles can point at it, then
            # tuples cannot be mutated — Pine tuples in state are value lists.
            items = tuple(rec(x) for x in n["items"])
            if oid is not None:
                dec.objs[oid] = items
            return items
        return orig_call(n)

    dec.__call__ = rec
    return rec(node)


def _f(x):
    if is_na(x):
        return None
    if isinstance(x, float) and x in (math.inf, -math.inf):
        return "inf" if x > 0 else "-inf"
    return x


def _fin(x, na=False):
    if x is None:
        return NA if na else None
    if x == "inf":
        return math.inf
    if x == "-inf":
        return -math.inf
    return x


def _bar_out(b: Bar):
    return {"time": b.time, "open": b.open, "high": b.high, "low": b.low, "close": b.close,
            "volume": b.volume, "time_close": b.time_close}


def _bar_in(d):
    return Bar(d["time"], d["open"], d["high"], d["low"], d["close"], d.get("volume") or 0.0,
               d.get("time_close"))


def _order_out(o, open_index):
    from dataclasses import fields
    d = {}
    for f in fields(o):
        v = getattr(o, f.name)
        if f.name == "trail_state":
            d[f.name] = {str(open_index[k]): v2 for k, v2 in (v or {}).items() if k in open_index}
        elif isinstance(v, float):
            d[f.name] = _f(v)
        else:
            d[f.name] = v
    return d


def _order_in(d):
    from .broker import Order
    kw = dict(d)
    kw["trail_state"] = {}  # rekeyed once trades exist
    kw["trail_saved"] = d.get("trail_state") or {}
    for k, v in list(kw.items()):
        if isinstance(v, str) and v in ("inf", "-inf"):
            kw[k] = _fin(v, na=True)
        elif v is None and k in ("limit", "stop", "qty", "ref_price", "profit", "loss", "qty_percent",
                                 "trail_price", "trail_points", "trail_offset"):
            kw[k] = None
    saved = kw.pop("trail_saved")
    o = Order(**{k: kw[k] for k in kw if k in Order.__dataclass_fields__})
    o._trail_saved = saved
    return o


def _trade_out(t):
    return {
        "entry_id": t.entry_id, "direction": t.direction, "qty": t.qty, "entry_price": t.entry_price,
        "entry_time": t.entry_time, "entry_bar": t.entry_bar, "entry_comm": t.entry_comm,
        "entry_comment": t.entry_comment, "max_runup": t.max_runup, "max_drawdown": t.max_drawdown,
        "orig_qty": t.orig_qty, "exits_done": sorted(t.exits_done),
    }


def _trade_in(d):
    from .broker import Trade
    t = Trade(d["entry_id"], d["direction"], d["qty"], d["entry_price"], d["entry_time"],
              d["entry_bar"], d["entry_comm"], d.get("entry_comment"), d.get("max_runup") or 0.0,
              d.get("max_drawdown") or 0.0, d.get("orig_qty") or d["qty"], set(d.get("exits_done") or []))
    return t


def _closed_out(t):
    from dataclasses import fields
    return {f.name: _f(getattr(t, f.name)) if isinstance(getattr(t, f.name), float) else getattr(t, f.name)
            for f in fields(t)}


def _closed_in(d):
    from .broker import ClosedTrade
    kw = {k: (_fin(v, na=True) if isinstance(v, float) or v is None else v) for k, v in d.items()}
    # None comment fields stay None; float fields that were None are NA only if they were nan.
    # Closed trades store real floats. Restore None comments as None.
    for k in ("exit_comment", "entry_comment"):
        if k in d and d[k] is None:
            kw[k] = None
    return ClosedTrade(**kw)


def dump_engine(engine) -> dict:
    enc = _Enc()
    ctx = engine.ctx
    b = engine.broker
    open_index = {id(t): i for i, t in enumerate(b.open)}
    script = {k: enc(v) for k, v in engine.script.__dict__.items() if k != "ctx"}
    extra = []
    for k, v in ctx.extra_data.items():
        bars = [_bar_out(x) for x in v] if isinstance(v, list) else enc(v)
        extra.append([enc(k), bars])
    return {
        "ctx": {
            "A": {k: [_f(x) for x in vals] for k, vals in ctx.A.items()},
            "bar_index": ctx.bar_index,
            "boundary": enc(ctx.capture_boundary()),
            "last_bar_index": _f(ctx.last_bar_index),
            "last_bar_time": _f(ctx.last_bar_time),
            "lastconfirmed_index": ctx.lastconfirmed_index,
            "chart_left_visible_bar_time": _f(ctx.chart_left_visible_bar_time),
            "chart_right_visible_bar_time": _f(ctx.chart_right_visible_bar_time),
            "all_bars": None if ctx.all_bars is None else [_bar_out(x) for x in ctx.all_bars],
            "seen_bars": [_bar_out(x) for x in ctx.seen_bars],
            "SH": {k: [_f(x) for x in vals] for k, vals in getattr(ctx, "SH", {}).items()},
            "plots": enc(ctx.plots),
            "alerts": enc(ctx.alerts),
            "warnings": list(ctx.warnings),
            "extra": extra,
            "barstate_ishistory": ctx.barstate_ishistory,
            "barstate_isrealtime": ctx.barstate_isrealtime,
            "mode": ctx.mode,
        },
        "broker": {
            "open": [_trade_out(t) for t in b.open],
            "closed": [_closed_out(t) for t in b.closed],
            "pending": [_order_out(o, open_index) for o in b.pending],
            "ledger": b.ledger,
            "netprofit": b.netprofit,
            "grossprofit": b.grossprofit,
            "grossloss": b.grossloss,
            "commission_paid": b.commission_paid,
            "margin_calls": b.margin_calls,
            "bar": b.bar,
            "price": _f(b.price),
            "equity_curve": [_f(x) for x in b.equity_curve],
            "max_equity": b.max_equity,
            "max_drawdown": b.max_drawdown,
            "max_runup": b.max_runup,
            "min_equity": b.min_equity,
            "max_drawdown_pct": getattr(b, "max_drawdown_pct", 0.0),
            "max_runup_pct": getattr(b, "max_runup_pct", 0.0),
            "warnings": list(b.warnings),
            "_phase": b._phase,
            "allow_entry_in": b.allow_entry_in,
            "max_position_size": b.max_position_size,
            "risk_max_drawdown": list(b.risk_max_drawdown) if b.risk_max_drawdown else None,
            "halted": b.halted,
            "fills": b.fills,
            "last_fill_px": _f(b.last_fill_px),
            "_tick": b._tick,
            "_cof": b._cof,
            "_seq": b._seq,
            "_lastleg_done": getattr(b, "_lastleg_done", False),
        },
        "script": script,
    }


def load_engine(engine, blob: dict):
    ctx = engine.ctx
    g = engine.script.on_bar.__globals__
    c = blob["ctx"]
    # One decoder so shared objects (script frame `G[i]` is `self.c{i}`) stay shared.
    # Script state is encoded first, so decode it first; later pieces may reference it.
    packed = _decode_with({
        "$": "dict",
        "id": 0,
        "items": [
            ["script", {"$": "dict", "id": -1, "items": [[k, v] for k, v in blob["script"].items()]}],
            ["boundary", c["boundary"]],
            ["plots", c["plots"]],
            ["alerts", c["alerts"]],
            ["extra", {"$": "list", "id": -2, "items": c.get("extra") or []}],
        ],
    }, g)
    boundary = packed["boundary"]
    ctx.restore_boundary(boundary)
    # capture_boundary does not include the A arrays' contents, only their length.
    # Restore the arrays explicitly (history the script reads via ctx.bh).
    for k, vals in c["A"].items():
        ctx.A[k] = [_fin(x, na=True) if not isinstance(x, str) else x for x in vals]
        # strings shouldn't appear; floats and nulls do. _fin(None) if na=True is NA,
        # but a genuine None time_close is stored as null too. time_close uses NA for missing.
    ctx.bar_index = c["bar_index"]
    ctx.last_bar_index = _fin(c["last_bar_index"], na=True)
    ctx.last_bar_time = _fin(c["last_bar_time"], na=True)
    ctx.lastconfirmed_index = c["lastconfirmed_index"]
    ctx.chart_left_visible_bar_time = _fin(c["chart_left_visible_bar_time"], na=True)
    ctx.chart_right_visible_bar_time = _fin(c["chart_right_visible_bar_time"], na=True)
    ctx.all_bars = None if c["all_bars"] is None else [_bar_in(x) for x in c["all_bars"]]
    ctx.seen_bars = [_bar_in(x) for x in c["seen_bars"]]
    ctx.SH = {k: [_fin(x, na=True) for x in vals] for k, vals in c.get("SH", {}).items()}
    ctx.plots = packed["plots"]
    ctx.alerts = packed["alerts"]
    ctx.warnings = list(c["warnings"])
    ctx.extra_data = {}
    for k, v in packed["extra"]:
        if isinstance(v, list) and (not v or (isinstance(v[0], dict) and "time" in v[0] and "$" not in v[0])):
            ctx.extra_data[k] = [_bar_in(x) for x in v]
        else:
            ctx.extra_data[k] = v
    ctx.barstate_ishistory = c["barstate_ishistory"]
    ctx.barstate_isrealtime = c["barstate_isrealtime"]
    ctx.mode = c.get("mode") or ctx.mode
    ctx._htf = {}
    ctx._input_cache = {}
    # current OHLC scalars were restored by the boundary; re-apply the last bar
    # so `close` matches A["close"][-1] even if the boundary snapshot was taken
    # at a different instant than the arrays. The boundary is end-of-bar state
    # when we save between bars, and its scalars match. Keep them.

    b = engine.broker
    bb = blob["broker"]
    b.open = [_trade_in(t) for t in bb["open"]]
    b.closed = [_closed_in(t) for t in bb["closed"]]
    b.pending = [_order_in(o) for o in bb["pending"]]
    for o in b.pending:
        saved = getattr(o, "_trail_saved", {})
        o.trail_state = {}
        for k, v in saved.items():
            i = int(k)
            if 0 <= i < len(b.open):
                o.trail_state[id(b.open[i])] = v
        if hasattr(o, "_trail_saved"):
            del o._trail_saved
    b.ledger = bb["ledger"]
    b.netprofit = bb["netprofit"]
    b.grossprofit = bb["grossprofit"]
    b.grossloss = bb["grossloss"]
    b.commission_paid = bb["commission_paid"]
    b.margin_calls = bb["margin_calls"]
    b.bar = bb["bar"]
    b.price = _fin(bb["price"], na=True)
    b.equity_curve = [_fin(x, na=True) for x in bb["equity_curve"]]
    b.max_equity = bb["max_equity"]
    b.max_drawdown = bb["max_drawdown"]
    b.max_runup = bb["max_runup"]
    b.min_equity = bb["min_equity"]
    b.max_drawdown_pct = bb.get("max_drawdown_pct") or 0.0
    b.max_runup_pct = bb.get("max_runup_pct") or 0.0
    b.warnings = list(bb["warnings"])
    b._phase = bb["_phase"]
    b.allow_entry_in = bb["allow_entry_in"]
    b.max_position_size = bb["max_position_size"]
    b.risk_max_drawdown = tuple(bb["risk_max_drawdown"]) if bb["risk_max_drawdown"] else None
    b.halted = bb["halted"]
    b.fills = bb["fills"]
    b.last_fill_px = _fin(bb["last_fill_px"], na=True)
    b._tick = bb["_tick"]
    b._cof = bb["_cof"]
    b._seq = bb["_seq"]
    b._lastleg_done = bb.get("_lastleg_done", False)

    ctx_ref = engine.script.ctx
    engine.script.__dict__.clear()
    engine.script.__dict__.update(packed["script"])
    engine.script.ctx = ctx_ref
