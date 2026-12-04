"""Broker emulator (reference implementation of TradingView's strategy
order-fill model as described in the public User Manual, "Strategies").

Implemented
  * market orders: fill on the next bar's open, or on the same bar's close
    when `process_orders_on_close=true`
  * limit / stop orders (strategy.entry/order with limit=/stop=,
    strategy.exit with limit/stop/profit/loss) filled along the assumed
    intrabar path: open -> (high or low, whichever is nearer the open)
    -> the other extreme -> close; gaps fill at the open
  * strategy.entry (pyramiding limit, reversal of an opposite position),
    strategy.order, strategy.close (qty / qty_percent), strategy.close_all,
    strategy.exit (bracket per entry), strategy.cancel / cancel_all
  * qty types fixed / cash / percent_of_equity, commission percent /
    cash_per_contract / cash_per_order, slippage in ticks, FIFO closing
  * margin (margin_long / margin_short) and margin calls using the manual's
    algorithm: liquidate 4x the quantity needed to cover the shortfall
Not implemented (v0.1): trailing stops, OCA groups, bar magnifier,
calc_on_order_fills, strategy.risk.*.
"""
from __future__ import annotations

import math, os
from dataclasses import dataclass, field
from typing import Optional

from .series import NA, is_na

LONG, SHORT = "long", "short"


@dataclass
class BrokerConfig:
    initial_capital: float = 1_000_000.0
    default_qty_type: str = "fixed"
    default_qty_value: float = 1.0
    commission_type: str = "percent"
    commission_value: float = 0.0
    pyramiding: int = 1
    process_orders_on_close: bool = False
    margin_long: float = 100.0
    margin_short: float = 100.0
    slippage: int = 0                  # ticks
    mintick: float = 0.01
    close_entries_rule: str = "FIFO"
    # --- quantity precision (instrument-dependent in TradingView) -------
    qty_step: float = 1e-6             # minimum position size step
    qty_rounding: str = "floor"        # floor | round | floor_eps  (percent_of_equity / cash sizing)
    qty_round_eps: float = 0.0         # floor_eps: floor(q/step + eps), empirical fit only
    margin_call_qty_step: Optional[float] = None   # defaults to qty_step
    margin_call_rounding: str = "truncate"         # truncate (manual) | ceil
    margin_call_multiplier: float = 4.0
    tick_round_orders: bool = True     # snap limit/stop prices to syminfo.mintick
    round_fills: bool = False          # quote fill prices on the tick grid (feed has finer prices)
    exit_qty_reservation: bool = True     # exits share the entry qty in creation order
    reject_unfunded_entries: bool = True  # skip entries whose margin exceeds available funds
    cancel_exits_on_close: bool = True # a fully closed entry cancels its pending exits
    margin_call_slippage: bool = True  # liquidation fills carry the strategy slippage
    margin_call_min_unit: bool = True  # a zero cover amount still liquidates 1 unit

    @classmethod
    def from_declaration(cls, args: dict, version: Optional[int], **overrides):
        c = cls()
        for k in ("initial_capital", "default_qty_value", "commission_value",
                  "pyramiding", "margin_long", "margin_short", "slippage"):
            if args.get(k) is not None:
                setattr(c, k, type(getattr(c, k))(args[k]))
        for k in ("default_qty_type", "commission_type", "close_entries_rule"):
            if args.get(k) is not None:
                setattr(c, k, args[k])
        if args.get("process_orders_on_close") is not None:
            c.process_orders_on_close = bool(args["process_orders_on_close"])
        # Pine v6 changed the default margin to 100%; v5 scripts default to 0% (no margin calls)
        if version is not None and version < 6:
            if args.get("margin_long") is None:
                c.margin_long = 0.0
            if args.get("margin_short") is None:
                c.margin_short = 0.0
        for k, v in overrides.items():
            if v is not None:
                setattr(c, k, v)
        return c


PROFILES = {
    # Behaviour as literally described in the TradingView manual.
    "tv": {},
    # Matches the black-box reference results in data/st_trades_full.csv
    # (quantities rounded to 6 decimals, margin-call size rounded up to a whole unit).
    # The qty rule is an *empirical fit* to that black-box output (floor with a
    # +0.19 step tolerance); it is not a documented TradingView behaviour.
    "reference": {"qty_rounding": "floor_eps", "qty_round_eps": 0.19,
                  "margin_call_qty_step": 1.0, "margin_call_rounding": "ceil"},
}


@dataclass
class Order:
    kind: str                 # entry | order | close | close_all | exit
    id: str
    direction: Optional[str] = None
    qty: Optional[float] = None
    limit: Optional[float] = None
    stop: Optional[float] = None
    comment: Optional[str] = None
    from_entry: Optional[str] = None
    qty_percent: Optional[float] = None
    ref_price: Optional[float] = None   # close of the bar the order was placed on
    seq: Optional[int] = None           # creation order (exit quantity reservation)
    profit: Optional[float] = None
    loss: Optional[float] = None
    created_bar: int = -1
    created_tick: int = 0               # calc_on_order_fills: intrabar execution that placed it
    auto_sized: bool = False            # quantity from the strategy() default
    signal: Optional[str] = None
    oca_name: Optional[str] = None
    oca_type: Optional[str] = None
    trail_price: Optional[float] = None
    trail_points: Optional[float] = None
    trail_offset: Optional[float] = None
    trail_state: dict = field(default_factory=dict)
    comment_profit: Optional[str] = None
    comment_loss: Optional[str] = None
    comment_trailing: Optional[str] = None


@dataclass
class Trade:
    entry_id: str
    direction: int            # +1 long, -1 short
    qty: float
    entry_price: float
    entry_time: int
    entry_bar: int
    entry_comm: float         # commission attributable to the remaining qty
    entry_comment: Optional[str] = None
    max_runup: float = 0.0
    max_drawdown: float = 0.0
    orig_qty: float = 0.0              # traded quantity of the entry (qty_percent base)
    exits_done: set = field(default_factory=set)   # strategy.exit ids already filled for this entry

    def __post_init__(self):
        if not self.orig_qty:
            self.orig_qty = self.qty


@dataclass
class ClosedTrade:
    trade_no: int
    entry_id: str
    direction: int
    qty: float
    entry_price: float
    entry_time: int
    entry_bar: int
    exit_signal: str
    exit_comment: Optional[str]
    exit_price: float
    exit_time: int
    exit_bar: int
    commission: float
    net_pnl: float
    run_up: float
    drawdown: float
    entry_comment: Optional[str] = None

    @property
    def pnl_pct(self):
        base = self.entry_price * self.qty
        return 100.0 * self.net_pnl / base if base else NA


class Broker:
    def __init__(self, config: BrokerConfig):
        self._seq = 0
        self.cfg = config
        self.open: list[Trade] = []
        # logical per-entry quantities ([entry_id, qty] in entry order). Under the default
        # close_entries_rule "FIFO" an exit physically closes the oldest open trades first, but
        # its quantity still comes from (and is booked against) the entry id it names
        # (User Manual, Strategies > Closing a market position: strategy.close("Buy2") for
        # 10 units closes the 5-unit "Buy1" trade and half of "Buy2"; the "Buy1" bracket then
        # closes the rest).
        self.ledger: list = []
        self.closed: list[ClosedTrade] = []
        self.pending: list[Order] = []
        self.netprofit = 0.0
        self.grossprofit = 0.0
        self.grossloss = 0.0
        self.commission_paid = 0.0
        self.margin_calls = 0
        self.bar = None             # current bar (dict-like: time/open/high/low/close/index)
        self.price = NA             # last processed price
        self.equity_curve = []
        self.max_equity = config.initial_capital
        self.max_drawdown = 0.0
        self.max_runup = 0.0
        self.min_equity = config.initial_capital
        self.warnings: list[str] = []
        self._phase = "open"
        self.allow_entry_in = "all"
        self.max_position_size = None
        self.risk_max_drawdown = None      # (value, type)
        self.halted = False
        self.trade_start = None            # epoch ms; orders placed before it are ignored
        self.fx = None                     # chart -> account currency rate, fn(time_ms) (None = same currency)
        self.fills = 0                     # fill counter (calc_on_order_fills executions)
        self.last_fill_px = NA
        self._tick = 0                     # intrabar tick sequence of the current bar
        self._cof = False

    # ------------------------------------------------------------ state
    @property
    def position_size(self) -> float:
        return sum(t.direction * t.qty for t in self.open)

    @property
    def position_avg_price(self) -> float:
        q = sum(t.qty for t in self.open)
        if q == 0:
            return NA
        return sum(t.entry_price * t.qty for t in self.open) / q

    def open_profit(self, price=None) -> float:
        p = self.price if price is None else price
        if not self.open or is_na(p):
            return 0.0
        return sum(t.direction * (p - t.entry_price) * t.qty - t.entry_comm for t in self.open)

    def rate(self) -> float:
        """Chart-to-account currency rate for the current bar.  TV manual (Strategies /
        Currency): a strategy whose account currency differs from the chart's uses the
        previous daily value of the currency pair and multiplies all monetary values by it
        (the host supplies `fx`; black-box pWT8wmAC: per-trade P&L = chart P&L x previous
        UTC day's USDT/USD close)."""
        if self.fx is None or self.bar is None:
            return 1.0
        r = self.fx(self.bar["time"])
        return 1.0 if r is None or is_na(r) or r <= 0 else r

    def equity(self, price=None) -> float:
        """Account-currency equity."""
        op = self.open_profit(price)
        if op and self.fx is not None:
            op *= self.rate()
        return self.cfg.initial_capital + self.netprofit + op

    # ------------------------------------------------------------ helpers
    def commission(self, qty, price) -> float:
        ct, v = self.cfg.commission_type, self.cfg.commission_value
        if not v:
            return 0.0
        if ct == "percent":
            return abs(qty) * price * v / 100.0
        # cash commissions are account-currency amounts (-> chart currency)
        r = self.rate() if self.fx is not None else 1.0
        if ct == "cash_per_contract":
            return abs(qty) * v / r
        if ct == "cash_per_order":
            return v / r
        raise ValueError(f"unknown commission_type {ct!r}")

    def _round_qty(self, q, step=None, mode=None):
        step = step or self.cfg.qty_step
        mode = mode or self.cfg.qty_rounding
        n = q / step
        if mode == "round":
            n = math.floor(n + 0.5)
        elif mode == "floor_eps":
            n = math.floor(n + self.cfg.qty_round_eps)
        elif mode == "ceil":
            n = math.ceil(n - 1e-9)
        else:
            n = math.floor(n + 1e-9)
        # avoid binary noise: express with the step's decimals
        dec = max(0, -int(math.floor(math.log10(step)))) if step < 1 else 0
        return round(n * step, dec)

    def default_qty(self, price, equity_price=None) -> float:
        c = self.cfg
        if c.default_qty_type == "fixed":
            return float(c.default_qty_value)
        if is_na(price) or price <= 0:
            return NA
        if c.default_qty_type == "percent_of_equity":
            money = self.equity(price if equity_price is None else equity_price) * c.default_qty_value / 100.0
        elif c.default_qty_type == "cash":
            money = float(c.default_qty_value)
        else:
            raise ValueError(f"unknown default_qty_type {c.default_qty_type!r}")
        r = 1.0
        if self.fx is not None:         # account-currency money -> chart currency
            r = self.rate()
            money /= r
        # percent_of_equity: the order value plus its commission must fit into `money`.
        # cash: the order value alone is `money` (black-box: 4DkeA0yv 1000 cash at 13.471 ->
        # 74.233 = floor(1000 / 13.471); NoxpUsDz, glkDiVaQ, JBkhGG04 likewise)
        if c.default_qty_type == "cash":
            q = money / price
        elif c.commission_type == "percent":
            q = money / (price * (1 + c.commission_value / 100.0))
        elif c.commission_type == "cash_per_contract":
            q = money / (price + c.commission_value / r)
        elif c.commission_type == "cash_per_order":
            q = max(money - c.commission_value / r, 0) / price
        else:
            q = money / price
        return self._round_qty(q)

    def _slip(self, price, side):
        if self.cfg.slippage:
            return price + side * self.cfg.slippage * self.cfg.mintick
        return price

    # ------------------------------------------------------------ script API
    def place(self, order: Order, close_price):
        """Called by the strategy.* functions while the script executes."""
        order.created_bar = self.bar["index"]
        order.created_tick = self._tick
        order.ref_price = None if is_na(close_price) else close_price
        if self.halted and order.kind in ("entry", "order"):
            return
        # backtesting date range: bars before the range only warm up the script
        if self.trade_start is not None and self.bar["time"] < self.trade_start:
            return
        if order.kind in ("entry", "order") and order.qty is None:
            if self._cof and not is_na(self.price) and not os.environ.get("TV_COF_SIZE_CLOSE"):
                # black-box (ATF5bdhc cash 10 re-entry at the 00:48 open 0.07408 -> 134.989 =
                # 10 / 0.07408; 8qSr57Sx): an order placed by a calc_on_order_fills execution is
                # sized at the price of the tick that execution runs on, not the bar's close
                close_price = self.price
            px = self._fill_px(close_price) if not is_na(close_price) else close_price
            lvl = order.limit if order.limit is not None and not is_na(order.limit) else order.stop
            lng = order.direction == LONG
            marketable = lvl is not None and not is_na(lvl) and not is_na(close_price) and (
                (lvl >= close_price if lng else lvl <= close_price) if order.limit is not None and not is_na(order.limit)
                else (lvl <= close_price if lng else lvl >= close_price))
            if lvl is not None and not is_na(lvl) and order.kind in ("entry", "order") and not marketable:
                # black-box (4BrEQ7T, 100% of equity, stop entry): a limit/stop entry is sized
                # at its own order price (10000 / 423.09 = 23.635633)
                up = (order.limit is None) == (order.direction == LONG)
                px = self._to_tick(lvl, up=up) if self.cfg.tick_round_orders else lvl
            elif marketable:
                # black-box (JqHBw7D3, 100% of equity, limit buy at close + 3 ticks: 1000 /
                # 34.12 = 29.279, not / 34.15): a limit/stop entry already marketable at the
                # close is sized at the tick-rounded close like a market order
                pass
            elif self._is_market(order) and not is_na(px) and self.cfg.default_qty_type != "cash" and \
                    (self.cfg.margin_long if order.direction == LONG else self.cfg.margin_short) > 0:
                # a market order is sized at the price it is expected to fill at: the close
                # moved by the slippage against the order (black-box: TV exports with
                # slippage size 10% of equity at close -/+ slippage ticks).  Only with a margin
                # requirement: with margin 0 (v5 default; JqHBw7D3 v6 margin_long=0,
                # 4b2zWsyX/5fFW7vOH v5) TV sizes at the tick-rounded close without slippage.
                # Cash sizing never carries slippage (JBkhGG04 v6, margin 100, slippage 2:
                # 100 cash short at close 8.07 -> 12.3915, long at close 8.32 -> 12.0192).
                px = self._slip(px, 1 if order.direction == LONG else -1)
            # equity is marked at the close; only the unit price carries the slippage
            order.qty = self.default_qty(px, close_price)
            order.auto_sized = True
        elif order.kind in ("entry", "order") and not is_na(order.qty):
            # explicit quantities are floored to the quantity step as well
            order.qty = math.copysign(self._round_qty(abs(order.qty)), order.qty)
        if order.kind in ("entry", "order") and not is_na(order.qty) and order.qty == 0:
            return
        # strategy.close()/close_all(): "if there are no open entries with the specified ID by
        # the moment the command is triggered, the command will not come into effect"
        if order.kind == "close" and not (self._ledger_qty(order.id) > 1e-12 if self._fifo() else
                                          any(t.entry_id == order.id for t in self.open)):
            return
        if order.kind == "close_all" and not self.open:
            return
        # an order with the same id replaces the pending one (modification)
        if order.kind in ("entry", "order", "exit"):
            if order.kind == "exit":
                for o in self.pending:     # a re-issued exit keeps its trailing-stop state
                    if o.kind == "exit" and o.id == order.id:
                        # ... unless its activation level moved: re-issued with a new
                        # trail_price it restarts (black-box batch 4 wZaUyI1j: trail_price =
                        # low + 10 each bar; on 2016-08-28 TV's stop sits 2 ticks above the
                        # 11.18 issuing close, not above the earlier 11.17 low)
                        if (o.trail_price == order.trail_price and o.trail_points == order.trail_points) \
                                or os.environ.get("TV_TRAIL_KEEP"):
                            order.trail_state = o.trail_state
                        order.seq = o.seq  # ... and its place in the exit queue
            if order.seq is None:
                self._seq += 1
                order.seq = self._seq
            self.pending = [o for o in self.pending if not (o.id == order.id and o.kind == order.kind)]
        elif order.kind == "close":
            # Black-box (FIFO grids 3VLM19TH / ABkXz6BY / 9pHwOZsM: a bar that crosses several
            # levels calls strategy.close() for several entry ids, yet every one of 898 exit
            # times shows a single close order -- the last one called): under FIFO a pending
            # strategy.close() order is replaced by a later strategy.close() call.
            fifo = self._fifo()
            self.pending = [o for o in self.pending if not (o.kind == "close" and (fifo or o.id == order.id))]
        elif order.kind == "close_all":
            self.pending = [o for o in self.pending if o.kind != "close_all"]
        self.pending.append(order)

    def cancel(self, id_):
        self.pending = [o for o in self.pending if not (o.id == id_ and o.kind in ("entry", "order", "exit"))]

    def cancel_all(self):
        self.pending = [o for o in self.pending if o.kind not in ("entry", "order", "exit")]

    # ------------------------------------------------------------ bar processing
    def on_bar_open(self, bar):
        """Process everything that happens before the script runs on `bar`."""
        self.bar = bar
        o, h, l = bar["open"], bar["high"], bar["low"]
        self.price = o
        self._phase = "open"
        # 1) market orders from the previous bar
        for od in list(self.pending):
            if self._is_market(od) and od.created_bar < bar["index"] and od in self.pending:
                self.pending.remove(od)
                self._execute(od, o, bar)
        # 2) price path for stop/limit orders and margin calls
        path = [o, h, l] if abs(h - o) <= abs(o - l) else [o, l, h]
        prev = o
        for p in path:
            self._process_price_orders(prev, p, bar)
            self._check_margin(p, bar)
            prev = p
            self.price = p
        if not os.environ.get("TV_LASTLEG_LATE"):
            # the last leg (low/high -> close) also happens before the script's close
            # execution, so it runs against the orders as they stood at the bar's open: an exit
            # the script re-issues every bar is a modification made at the close and must not
            # sit out the leg (black-box batch 4 aVzNdTMg 2022-01-03 20:00: a short's trailing
            # take-profit activates at 3711.44, the low is 3681.62, the stop 3681.99 fills on
            # the low->close leg of the same bar)
            self._process_price_orders(prev, bar["close"], bar)
            self._lastleg_done = True
        else:
            self._lastleg_done = False
        self._update_excursions(h, l)

    def on_bar_cof(self, bar, execute):
        """calc_on_order_fills = true (TV manual, "Strategies / calc_on_order_fills"): the
        script executes an additional time on each tick where the emulator fills an order;
        orders placed by such an execution can fill on the following ticks of the same bar
        (a market order on the next available tick).  Historical ticks are the bar's
        open, the two extremes in the emulator's order (high first if the open is closer to
        it) and the close.  `execute()` runs one intrabar execution (the engine rolls back
        non-varip state before each one).  The regular close execution is done by the
        caller afterwards, followed by on_bar_close(..., path_done=True)."""
        self.bar = bar
        self._cof = True
        o, h, l, c = bar["open"], bar["high"], bar["low"], bar["close"]
        self.price = o
        self._phase = "open"
        self._tick = 0

        def run():
            self._tick += 1
            execute()
            self._tick += 1

        n0 = self.fills
        for od in list(self.pending):
            if self._is_market(od) and od.created_bar < bar["index"] and od in self.pending:
                self.pending.remove(od)
                self._execute(od, o, bar)
        self._check_margin(o, bar)
        if self.fills != n0:
            run()
            # black-box (ATF5bdhc, calc_on_order_fills): a market order placed by the
            # execution that follows a fill at the open fills at that same open price (TV:
            # exit 0.07408 at the 00:48 open, re-entry 0.07408), not on the next tick
            if not os.environ.get("TV_COF_OPEN_NEXT_TICK"):
                # black-box ATF5bdhc 01:27: only one such round fills at the open (short entry
                # at the open, condition close at the open); the long placed by the execution
                # after that close fills on the next tick (the low 0.07877), see below
                for _ in range(1 if not os.environ.get("TV_COF_OPEN_CHAIN") else 10):
                    n1 = self.fills
                    for od in list(self.pending):
                        if self._is_market(od) and od.created_bar == bar["index"] and od in self.pending:
                            self.pending.remove(od)
                            self._execute(od, o, bar)
                    if self.fills == n1:
                        break
                    run()
        ticks = ([o, h, l] if abs(h - o) <= abs(o - l) else [o, l, h]) + [c]
        open_tick = self._tick
        cur = o
        for i in range(1, 4):
            target = ticks[i]
            for _ in range(50):
                n0 = self.fills
                self._process_price_orders(cur, target, bar)
                if self.fills == n0:
                    break
                # a fill inside the leg: execute, then continue from the fill price with
                # the orders that execution placed
                cur = self.last_fill_px if not is_na(self.last_fill_px) else target
                self.price = cur
                run()
            cur = target
            self.price = target
            # market orders placed by intrabar executions fill on the next tick
            n0 = self.fills
            if i == 1 and not os.environ.get("TV_COF_OPEN_CHAIN"):
                for od in list(self.pending):
                    if self._is_market(od) and od.created_bar == bar["index"] and 0 < od.created_tick <= open_tick \
                            and od in self.pending:
                        self.pending.remove(od)
                        if od.auto_sized and not os.environ.get("TV_COF_SIZE_EXEC"):
                            # sized at that tick too (TV 126.951 = 10 / 0.07877, not 10 / 0.0789)
                            q = self.default_qty(target)
                            if not is_na(q) and q > 0:
                                od.qty = q
                        self._execute(od, target, bar)
            for od in list(self.pending):
                if self._is_market(od) and od.created_bar == bar["index"] and 0 < od.created_tick < self._tick \
                        and od in self.pending and os.environ.get("TV_COF_NEXT_TICK"):
                    # (off by default) black-box ATF5bdhc: a market order placed by the
                    # execution after an intrabar (high/low leg) fill waits for the next bar's
                    # open (TV: trailing exit at 0.07993 on the 00:54 bar, re-entry at the
                    # 00:57 open 0.077, not at the 00:54 close 0.07703); 50.9 -> 88.5 %
                    self.pending.remove(od)
                    self._execute(od, target, bar)
            if i < 3:
                self._check_margin(target, bar)
            if self.fills != n0:
                run()
        self._update_excursions(h, l)

    def on_bar_close(self, bar, path_done=False):
        """After the script ran on `bar`."""
        c = bar["close"]
        prev = self.price if not is_na(self.price) else bar["open"]
        self._phase = "close"
        if not os.environ.get("TV_KEEP_ORPHAN_EXITS"):
            # black-box (4b2zWsyX: strategy.exit("Long Exit", from_entry="Trap Long") is issued
            # every bar while only "Trap Short" is open; TV never fills it against a later
            # "Trap Long" whose stop/limit were computed during the short): an exit issued for
            # an entry id with no open trade and no pending entry order does not survive the
            # script execution that issued it.
            live = {t.entry_id for t in self.open} | {o.id for o in self.pending if o.kind == "entry"}
            self.pending = [o for o in self.pending if not (
                o.kind == "exit" and o.from_entry is not None and o.from_entry not in live
                and o.created_bar == bar["index"])]
        # stop/limit orders still active get the last leg of the path (low/high -> close)
        if not path_done and not getattr(self, "_lastleg_done", False):
            self._process_price_orders(prev, c, bar, only_old=True)
        self.price = c
        if self.cfg.process_orders_on_close:
            for od in list(self.pending):
                if self._is_market(od) and od in self.pending:
                    self.pending.remove(od)
                    self._execute(od, c, bar)
            # newly created limit/stop orders may fill at the close too
            self._process_price_orders(c, c, bar)
        eq = self.equity(c)
        self.equity_curve.append(eq)
        self.max_equity = max(self.max_equity, eq)
        self.min_equity = min(self.min_equity, eq)
        self.max_drawdown = max(self.max_drawdown, self.max_equity - eq)
        if self.max_equity > 0:
            self.max_drawdown_pct = max(getattr(self, "max_drawdown_pct", 0.0), 100.0 * (self.max_equity - eq) / self.max_equity)
        if self.min_equity > 0:
            self.max_runup_pct = max(getattr(self, "max_runup_pct", 0.0), 100.0 * (eq - self.min_equity) / self.min_equity)
        if self.risk_max_drawdown and not self.halted:
            v, typ = self.risk_max_drawdown
            dd = self.max_equity - eq
            limit = v if "cash" in str(typ) else self.max_equity * v / 100.0
            if dd >= limit:
                self.halted = True
                self.pending = []
                if self.open:
                    self._reduce(list(self.open), sum(t.qty for t in self.open), c, bar,
                                 "Risk management: max drawdown", None)
        self.max_runup = max(self.max_runup, eq - self.min_equity)

    # ------------------------------------------------------------ internals
    @staticmethod
    def _is_market(od: Order) -> bool:
        if od.kind in ("close", "close_all"):
            return True
        if od.kind in ("entry", "order"):
            return od.limit is None and od.stop is None
        return False

    def _process_price_orders(self, p_from, p_to, bar, only_old=False):
        lo, hi = min(p_from, p_to), max(p_from, p_to)
        for od in list(self.pending):
            if od not in self.pending:
                continue
            if self._cof and od.created_bar == bar["index"] and od.created_tick < self._tick:
                pass            # placed by an earlier intrabar (order-fill) execution of this bar
            elif only_old and od.created_bar >= bar["index"]:
                continue
            elif od.created_bar >= bar["index"] and self._phase != "close":
                continue
            if od.kind in ("entry", "order") and not self._is_market(od):
                side = 1 if od.direction == LONG else -1
                px = self._limit_stop_fill(od.limit, od.stop, side, p_from, lo, hi)
                if px is not None:
                    self.pending.remove(od)
                    self._execute(od, px, bar, already_priced=True)
            elif od.kind == "exit":
                self._process_exit(od, p_from, lo, hi, bar)

    def _to_tick(self, price, up):
        """Snap an order price to the tick grid, away from the market: buy limits and sell
        stops down, sell limits and buy stops up.  (Black-box evidence from TradingView
        exports: a long's take-profit 14.9129 fills at 14.92, its stop 13120.1149 at 13120.1.)"""
        mt = self.cfg.mintick
        if not mt or price is None or is_na(price):
            return price
        n = round(price / mt, 7)
        n = math.ceil(n) if up else math.floor(n)
        dec = max(0, -int(math.floor(math.log10(mt)))) if mt < 1 else 0
        return round(n * mt, dec + 2)

    def _limit_stop_fill(self, limit, stop, side, p_from, lo, hi):
        """side=+1 buy, -1 sell. Return fill price or None."""
        if self.cfg.tick_round_orders:
            if limit is not None:
                limit = self._to_tick(limit, up=side < 0)
            if stop is not None:
                stop = self._to_tick(stop, up=side > 0)
        self._fill_kind = "limit"
        if limit is not None:
            if side > 0 and lo <= limit:
                return min(limit, p_from) if p_from <= limit else limit
            if side < 0 and hi >= limit:
                return max(limit, p_from) if p_from >= limit else limit
        self._fill_kind = "stop"
        # stop fills are market fills: slippage applies (black-box: TV exports with 2 ticks
        # of slippage show a short's stop at 216.28 filled at 216.30)
        if stop is not None:
            if side > 0 and hi >= stop:
                return self._slip(max(stop, p_from) if p_from >= stop else stop, side)
            if side < 0 and lo <= stop:
                return self._slip(min(stop, p_from) if p_from <= stop else stop, side)
        return None

    def _process_exit(self, od: Order, p_from, lo, hi, bar):
        trades = [t for t in self.open if od.from_entry in (None, t.entry_id)]
        if not trades:
            return
        for t in trades:
            if od.id in t.exits_done or t not in self.open:
                continue        # each exit order fills at most once per entry
            side = -t.direction            # exit is opposite to the trade
            mt = self.cfg.mintick
            limit = od.limit
            if limit is None and od.profit is not None:
                limit = t.entry_price + t.direction * od.profit * mt
            stop = od.stop
            if stop is None and od.loss is not None:
                stop = t.entry_price - t.direction * od.loss * mt
            px = self._limit_stop_fill(limit, stop, side, p_from, lo, hi)
            kind = self._fill_kind
            tr = self._trail_fill(od, t, p_from, lo, hi)
            if tr is not None:
                # within one leg the level the price reaches first fills (black-box 6hnGTVTM:
                # a short's trailing stop 231.17 fills on the low->high leg before its
                # fixed stop 247.61)
                up = (hi if p_from == lo else lo) > p_from
                raw = None if px is None else (px - self._slip(px, side) + px if kind == "stop" else px)
                if px is None or (tr < raw if up else tr > raw):
                    px, kind = self._slip(tr, side), "trail"
            if px is None:
                continue
            # comment_profit / comment_loss / comment_trailing override `comment` for the
            # matching exit kind (Reference Manual, strategy.exit)
            self._fill_kind = kind
            special = {"limit": od.comment_profit, "stop": od.comment_loss, "trail": od.comment_trailing}[kind]
            comment = special if special else od.comment
            qty = t.qty
            if od.qty is not None:
                # explicit exit quantities are floored to the qty step like entries
                # (black-box YdPN7mVe: 40% of 426.1098 exits 170.4439, leaving 0.0001 open)
                qty = min(qty, self._round_qty(od.qty))
                if qty <= 0:
                    continue
            elif od.qty_percent is not None:
                # percentage of the entry's traded quantity, capped by what is still open
                qty = min(t.qty, self._round_qty(t.orig_qty * od.qty_percent / 100.0))
            if self.cfg.exit_qty_reservation:
                # Black-box (1tMfiPij: 'SL/TSL L' then 'TP L' for the same entry, both full size;
                # TV never fills 'TP L' in 1,100 trades): exit orders reserve the entry's quantity
                # in creation order, so a later full-size exit has nothing left to close.
                qty = min(qty, max(0.0, t.qty - self._reserved_before(od, t)))
                if qty <= 1e-12:
                    continue
            t.exits_done.add(od.id)
            self._close_trade(t, qty, px, bar, od.id, comment)
        if not any(od.from_entry in (None, t.entry_id) for t in self.open):
            if od in self.pending:
                self.pending.remove(od)

    def _reserved_before(self, od, t):
        tot = 0.0
        for o in self.pending:
            if o is od or o.kind != "exit" or o.seq is None or od.seq is None or o.seq >= od.seq:
                continue
            if o.from_entry not in (None, t.entry_id) or o.id in t.exits_done:
                continue
            if o.qty is not None and not is_na(o.qty):
                tot += self._round_qty(o.qty)
            elif o.qty_percent is not None and not is_na(o.qty_percent):
                tot += self._round_qty(t.orig_qty * o.qty_percent / 100.0)
            else:
                tot += t.qty
        return tot

    def _oca_after_fill(self, od: Order, qty):
        if not od.oca_name or od.oca_type in (None, "none"):
            return
        for o in list(self.pending):
            if o is od or o.oca_name != od.oca_name:
                continue
            if od.oca_type == "cancel":
                self.pending.remove(o)
            elif od.oca_type == "reduce" and o.qty is not None:
                o.qty -= qty
                if o.qty <= 1e-12:
                    self.pending.remove(o)

    def _trail_fill(self, od: Order, t: Trade, p_from, lo, hi):
        """Trailing stop (strategy.exit trail_price / trail_points + trail_offset).
        Activates when price reaches the activation level; the stop then follows the
        best price at `trail_offset` ticks and fills when touched."""
        if od.trail_offset is None or (od.trail_price is None and od.trail_points is None):
            return None
        mt = self.cfg.mintick
        stt = od.trail_state.setdefault(id(t), {})
        act = od.trail_price if od.trail_price is not None else t.entry_price + t.direction * od.trail_points * mt
        # Black-box (1Y4pNLSm): a fractional trail_offset is truncated to whole ticks.
        off = (math.floor(od.trail_offset + 1e-9) if self.cfg.tick_round_orders else od.trail_offset) * mt
        p_to = hi if p_from == lo else lo
        if off <= 0 and not stt.get("on") and not os.environ.get("TV_TRAIL0_FOLLOW"):
            # zero offset (also a fractional one truncated to 0 ticks): the stop sits on the
            # price the moment the activation level trades, so it fills there (black-box batch 4
            # rXKcOXbw: short at 16714.96, trail_points 250, trail_offset 0.05 -> exit 16712.46 =
            # the activation level, not the bar's low 16676.74; aligned A48GRBwD likewise)
            if (hi >= act) if t.direction > 0 else (lo <= act):
                stt["on"] = True
                return max(act, p_from) if t.direction > 0 else min(act, p_from)
            return None
        ref = od.ref_price
        if not stt.get("on") and ref is not None and not is_na(ref) and od.created_bar >= t.entry_bar and not self._cof \
                and not os.environ.get("TV_TRAIL_NO_REF") \
                and ((ref >= act) if t.direction > 0 else (ref <= act)):
            # an exit issued while the trade is open whose activation level is already passed at
            # the issuing close is live from that close and trails from it (black-box batch 4
            # wZaUyI1j: long from 14.00, exit issued at the 14.10 close with trail_price 4.59 and
            # a 2-tick offset; TV fills at the next open 14.06, below the 14.08 stop)
            stt["on"] = True
            stt["best"] = ref
        if p_to == p_from and stt.get("on") and "best" in stt:
            stop = stt["best"] - off if t.direction > 0 else stt["best"] + off
            if (p_from <= stop) if t.direction > 0 else (p_from >= stop):
                return p_from
            stt["best"] = max(stt["best"], p_from) if t.direction > 0 else min(stt["best"], p_from)
            return None
        if t.direction > 0:
            if not stt.get("on"):
                if hi >= act:
                    stt["on"] = True
                    stt["best"] = max(act, p_from) if p_to < p_from else hi
                else:
                    return None
            if p_to >= p_from:                    # favourable leg: move the stop up
                stt["best"] = max(stt["best"], hi)
                return None
            stop = stt["best"] - off
            if lo <= stop:
                return min(stop, p_from)
        else:
            if not stt.get("on"):
                if lo <= act:
                    stt["on"] = True
                    stt["best"] = min(act, p_from) if p_to > p_from else lo
                else:
                    return None
            if p_to <= p_from:
                stt["best"] = min(stt["best"], lo)
                return None
            stop = stt["best"] + off
            if hi >= stop:
                return max(stop, p_from)
        return None

    def _execute(self, od: Order, price, bar, already_priced=False):
        before = self.position_size
        self._execute_inner(od, price, bar, already_priced)
        filled = abs(self.position_size - before)
        if filled > 0:
            self._oca_after_fill(od, filled)

    def _execute_inner(self, od: Order, price, bar, already_priced=False):
        if od.kind == "close" and self._fifo():
            total = self._ledger_qty(od.id)
            if total <= 1e-12 or not self.open:
                return
            qty = total
            if od.qty is not None and not is_na(od.qty):
                qty = min(total, self._round_qty(od.qty))
            elif od.qty_percent is not None and not is_na(od.qty_percent):
                qty = self._round_qty(total * od.qty_percent / 100.0)
            qty = min(qty, sum(t.qty for t in self.open))
            self._ledger_take(od.id, qty)
            px = price if already_priced else self._slip(price, -self.open[0].direction)
            self._reduce(list(self.open), qty, px, bar, od.signal or f"Close entry(s) order {od.id}",
                         od.comment, ledger=False)
            return
        if od.kind == "close":
            trades = [t for t in self.open if t.entry_id == od.id]
            if not trades:
                return
            total = sum(t.qty for t in trades)
            qty = total
            if od.qty is not None and not is_na(od.qty):
                qty = min(total, self._round_qty(od.qty))
            elif od.qty_percent is not None and not is_na(od.qty_percent):
                qty = self._round_qty(total * od.qty_percent / 100.0)
            px = price if already_priced else self._slip(price, -trades[0].direction)
            self._reduce(trades, qty, px, bar, od.signal or f"Close entry(s) order {od.id}", od.comment)
            return
        if od.kind == "close_all":
            if not self.open:
                return
            px = price if already_priced else self._slip(price, -self.open[0].direction)
            self._reduce(list(self.open), sum(t.qty for t in self.open), px, bar,
                         od.signal or "Close position order", od.comment)
            return
        # entry / order
        d = 1 if od.direction == LONG else -1
        qty = od.qty
        if qty is None or is_na(qty) or qty <= 0:
            return
        px = price if already_priced else self._slip(price, d)
        pos = self.position_size
        if od.kind == "entry" and self.allow_entry_in not in ("all", od.direction):
            # strategy.risk.allow_entry_in: opposite entries only close the position
            if pos * d < 0:
                self._reduce(list(self.open), abs(pos), px, bar, od.id, od.comment)
            return
        if self.max_position_size is not None:
            room = self.max_position_size - (abs(pos) if pos * d > 0 else 0)
            qty = min(qty, max(room, 0) + (abs(pos) if pos * d < 0 and od.kind == "order" else 0))
            if qty <= 0:
                return
        if od.kind == "entry":
            if pos * d < 0:
                # reverse: close the whole opposite position, then open qty
                self._reduce(list(self.open), abs(pos), px, bar, od.id, od.comment)
            elif pos * d > 0:
                n_open = len(self.open)
                if n_open >= self.cfg.pyramiding:
                    return
            if not self._funded(d, qty, od.ref_price if od.ref_price is not None else px):
                return
            self._open_trade(od.id, d, qty, px, bar, od.comment)
        else:  # strategy.order: net position arithmetic, no pyramiding limit
            if pos * d < 0:
                closing = min(qty, abs(pos))
                self._reduce(list(self.open), closing, px, bar, od.id, od.comment)
                qty -= closing
            if qty > 0 and self._funded(d, qty, od.ref_price if od.ref_price is not None else px):
                self._open_trade(od.id, d, qty, px, bar, od.comment)

    def _funded(self, d, qty, px):
        """Black-box (2CFPtrWZ, 1 BTC fixed, 100% margin): TV never opens an entry whose
        required margin exceeds the funds still available; such an entry is skipped.  The
        check prices the order at the close it was placed on (sizing reference)."""
        if not self.cfg.reject_unfunded_entries:
            return True
        ratio = (self.cfg.margin_long if d > 0 else self.cfg.margin_short) / 100.0
        if ratio <= 0:
            return True
        p = self._fill_px(px)
        used = sum(t.qty * p * ratio for t in self.open)
        return (qty * p * ratio + used) * (self.rate() if self.fx is not None else 1.0) <= self.equity(p) + 1e-9

    def _fill_px(self, px):
        """Fill prices are quoted on the tick grid (nearest tick, half up)."""
        mt = self.cfg.mintick
        if not self.cfg.round_fills or not mt or px is None or is_na(px):
            return px
        n = math.floor(px / mt + 0.5 + 1e-9)
        dec = max(0, -int(math.floor(math.log10(mt)))) if mt < 1 else 0
        return round(n * mt, dec + 2)

    def _open_trade(self, id_, d, qty, px, bar, comment):
        px = self._fill_px(px)
        self.fills += 1
        self.last_fill_px = px
        comm = self.commission(qty, px)
        self.commission_paid += comm
        self.open.append(Trade(id_, d, qty, px, bar["time"], bar["index"], comm, comment))
        self.ledger.append([id_, qty])

    def _fifo(self):
        return str(self.cfg.close_entries_rule).upper() != "ANY"

    def _ledger_qty(self, id_):
        return sum(q for i, q in self.ledger if i == id_)

    def _ledger_take(self, id_, qty):
        for e in self.ledger:
            if qty <= 1e-12:
                break
            if e[0] == id_:
                q = min(e[1], qty)
                e[1] -= q
                qty -= q
        self.ledger = [e for e in self.ledger if e[1] > 1e-12]

    def _reduce(self, trades, qty, px, bar, signal, comment, ledger=True):
        remaining = qty
        order_comm_charged = False
        for t in list(trades):
            if remaining <= 1e-12:
                break
            q = min(t.qty, remaining)
            self._close_trade(t, q, px, bar, signal, comment, order_comm_charged, ledger=ledger)
            if self.cfg.commission_type == "cash_per_order":
                order_comm_charged = True
            remaining -= q

    def _close_trade(self, t: Trade, q, px, bar, signal, comment, skip_order_comm=False, ledger=True):
        if q <= 0:
            return
        if ledger:
            self._ledger_take(t.entry_id, q)
        px = self._fill_px(px)
        self.fills += 1
        self.last_fill_px = px
        frac = q / t.qty
        entry_comm = t.entry_comm * frac
        exit_comm = 0.0 if skip_order_comm else self.commission(q, px)
        gross = t.direction * (px - t.entry_price) * q
        pnl = gross - entry_comm - exit_comm
        if self.fx is not None:
            pnl *= self.rate()
        self.commission_paid += exit_comm
        self.netprofit += pnl
        if pnl >= 0:
            self.grossprofit += pnl
        else:
            self.grossloss += -pnl
        self.closed.append(ClosedTrade(
            trade_no=len(self.closed) + 1, entry_id=t.entry_id, direction=t.direction, qty=q,
            entry_price=t.entry_price, entry_time=t.entry_time, entry_bar=t.entry_bar,
            exit_signal=signal, exit_comment=comment, exit_price=px, exit_time=bar["time"],
            exit_bar=bar["index"], commission=entry_comm + exit_comm, net_pnl=pnl,
            run_up=t.max_runup * frac, drawdown=t.max_drawdown * frac, entry_comment=t.entry_comment))
        if q >= t.qty - 1e-12:
            self.open.remove(t)
            if not self.open:
                self.ledger = []
            if self.cfg.cancel_exits_on_close and not any(o.entry_id == t.entry_id for o in self.open):
                # the entry is fully closed: its pending strategy.exit() orders are cancelled
                # (black-box: TV never fills a stale stop left over from a closed entry when
                # an entry with the same id reopens)
                flat = not self.open
                self.pending = [o for o in self.pending if not (
                    o.kind == "exit" and (o.from_entry == t.entry_id or (o.from_entry is None and flat)))]
        else:
            t.qty = t.qty - q
            t.entry_comm -= entry_comm
            t.max_runup *= (1 - frac)
            t.max_drawdown *= (1 - frac)

    def _check_margin(self, price, bar):
        if not self.open:
            return
        pos = self.position_size
        ratio = (self.cfg.margin_long if pos > 0 else self.cfg.margin_short) / 100.0
        if ratio <= 0:
            return
        mvs = abs(pos) * price
        equity = self.equity(price)
        if self.fx is not None:         # margin arithmetic in chart currency
            equity /= self.rate()
        available = equity - mvs * ratio
        if available >= 0:
            return
        loss = available / ratio
        step = self.cfg.margin_call_qty_step or self.cfg.qty_step
        if self.cfg.margin_call_rounding == "ceil":
            cover = abs(loss) / price
            size = self._round_qty(cover * self.cfg.margin_call_multiplier, step, "ceil")
        else:
            cover = self._round_qty(abs(loss) / price, step, "floor")
            size = cover * self.cfg.margin_call_multiplier
            if cover <= 0 and self.cfg.margin_call_min_unit:
                # Black-box (TV exports, 100%-margin strategies on BTC 0.001, XAUUSD 0.01,
                # stocks/futures 1): when the shortfall truncates to a zero cover amount TV
                # still liquidates one whole unit (capped at the position size).
                # (never less than one quantity step: TV quantities stay on the step grid)
                size = max(1.0, step or 0.0)
        size = min(size, abs(pos))
        if size <= 0:
            return
        self.margin_calls += 1
        fill = price
        if self.cfg.margin_call_slippage:
            # Black-box (IWsVZZLF, slippage=2): margin-call liquidations fill `slippage` ticks
            # against the position, like any other market fill
            fill = self._slip(price, 1 if pos < 0 else -1)
        self._reduce(list(self.open), size, fill, bar, "Margin call", "Margin call")

    def _update_excursions(self, h, l):
        for t in self.open:
            fav = (h - t.entry_price) if t.direction > 0 else (t.entry_price - l)
            adv = (l - t.entry_price) if t.direction > 0 else (t.entry_price - h)
            t.max_runup = max(t.max_runup, fav * t.qty)
            t.max_drawdown = max(t.max_drawdown, -adv * t.qty)

    # ------------------------------------------------------------ reporting
    def summary(self, last_price=None) -> dict:
        n = len(self.closed)
        wins = sum(1 for t in self.closed if t.net_pnl > 0)
        losses = sum(1 for t in self.closed if t.net_pnl < 0)
        return {
            "initial_capital": self.cfg.initial_capital,
            "net_profit": self.netprofit,
            "net_profit_pct": 100.0 * self.netprofit / self.cfg.initial_capital,
            "gross_profit": self.grossprofit,
            "gross_loss": self.grossloss,
            "profit_factor": (self.grossprofit / self.grossloss) if self.grossloss else None,
            "commission_paid": self.commission_paid,
            "closed_trades": n,
            "winning_trades": wins,
            "losing_trades": losses,
            "percent_profitable": (100.0 * wins / n) if n else None,
            "open_trades": len(self.open),
            "open_profit": self.open_profit(last_price),
            "final_equity": self.equity(last_price),
            "max_drawdown": self.max_drawdown,
            "max_runup": self.max_runup,
            "margin_calls": self.margin_calls,
        }


class StrategyAPI:
    """`strategy.*` namespace as seen by generated code (ctx.strategy)."""

    def __init__(self, ctx, broker: Broker):
        self._ctx = ctx
        self._b = broker

    # orders ---------------------------------------------------------
    @staticmethod
    def _dir(direction, long=None):
        if direction is None and long is not None:
            direction = long
        if direction is True:
            return LONG
        if direction is False:
            return SHORT
        if isinstance(direction, (int, float)) and direction == direction:
            # v1-v4: strategy.long/short were bool constants, scripts pass 1/0 directly
            return LONG if direction else SHORT
        return direction

    @staticmethod
    def _skip(when):
        return when is not None and not (when is True or (when == when and bool(when)))

    def entry(self, id, direction=None, qty=None, limit=None, stop=None, oca_name=None, oca_type=None,
              comment=None, alert_message=None, disable_alert=None, when=None, long=None, **kw):
        if self._skip(when):
            return
        od = Order("entry", id, self._dir(direction, long), _num(qty), _num(limit), _num(stop), comment)
        od.oca_name, od.oca_type = oca_name or None, _oca(oca_type)
        self._b.place(od, self._ctx.close)

    def order(self, id, direction=None, qty=None, limit=None, stop=None, oca_name=None, oca_type=None,
              comment=None, alert_message=None, disable_alert=None, when=None, long=None, **kw):
        if self._skip(when):
            return
        od = Order("order", id, self._dir(direction, long), _num(qty), _num(limit), _num(stop), comment)
        od.oca_name, od.oca_type = oca_name or None, _oca(oca_type)
        self._b.place(od, self._ctx.close)

    def close(self, id, *args, **kw):
        # v5/v6: close(id, comment, qty, qty_percent, alert_message, immediately, disable_alert)
        # v1-v4: close(id, when, ...) -- a leading bool positional is `when`
        when = kw.pop("when", None)
        args = list(args)
        if args and isinstance(args[0], bool) or (args and when is None and not isinstance(args[0], str)
                                                  and args[0] is not None and "comment" in kw):
            when = args.pop(0)
        names = ["comment", "qty", "qty_percent", "alert_message", "immediately", "disable_alert"]
        p = dict(zip(names, args))
        p.update(kw)
        if self._skip(when):
            return
        od = Order("close", id, qty=_num(p.get("qty")), comment=p.get("comment"),
                   qty_percent=_num(p.get("qty_percent")))
        if p.get("immediately"):
            od.created_bar = self._b.bar["index"]
            self._b._execute(od, self._ctx.close, self._b.bar)
            return
        self._b.place(od, self._ctx.close)

    def close_all(self, *args, **kw):
        when = kw.pop("when", None)
        args = list(args)
        if args and (isinstance(args[0], bool) or (not isinstance(args[0], str) and args[0] is not None)):
            when = args.pop(0)
        names = ["comment", "alert_message", "immediately", "disable_alert"]
        p = dict(zip(names, args))
        p.update(kw)
        if self._skip(when):
            return
        od = Order("close_all", "__all__", comment=p.get("comment"))
        if p.get("immediately"):
            self._b._execute(od, self._ctx.close, self._b.bar)
            return
        self._b.place(od, self._ctx.close)

    def exit(self, id, from_entry=None, qty=None, qty_percent=None, profit=None, limit=None,
             loss=None, stop=None, trail_price=None, trail_points=None, trail_offset=None,
             oca_name=None, comment=None, comment_profit=None, comment_loss=None,
             comment_trailing=None, alert_message=None, alert_profit=None, alert_loss=None,
             alert_trailing=None, disable_alert=None, when=None, **kw):
        if self._skip(when):
            return
        od = Order("exit", id, qty=_num(qty), limit=_num(limit), stop=_num(stop), comment=comment,
                   from_entry=from_entry or None, qty_percent=_num(qty_percent),
                   profit=_num(profit), loss=_num(loss))
        od.trail_price, od.trail_points, od.trail_offset = _num(trail_price), _num(trail_points), _num(trail_offset)
        od.comment_profit, od.comment_loss, od.comment_trailing = comment_profit, comment_loss, comment_trailing
        has_trail = od.trail_offset is not None and (od.trail_price is not None or od.trail_points is not None)
        if od.limit is None and od.stop is None and od.profit is None and od.loss is None and not has_trail:
            return
        self._b.place(od, self._ctx.close)

    # strategy.risk.* ---------------------------------------------------
    def risk_allow_entry_in(self, value):
        self._b.allow_entry_in = {"long": "long", "short": "short"}.get(value, "all")

    def risk_max_position_size(self, contracts):
        self._b.max_position_size = contracts

    def risk_max_drawdown(self, value, type="cash", alert_message=None):
        self._b.risk_max_drawdown = (value, type)

    def _risk_unsupported(self, name):
        msg = f"strategy.risk.{name} is not implemented (ignored)"
        if msg not in self._b.warnings:
            self._b.warnings.append(msg)

    def risk_max_intraday_loss(self, *a, **k):
        self._risk_unsupported("max_intraday_loss")

    def risk_max_cons_loss_days(self, *a, **k):
        self._risk_unsupported("max_cons_loss_days")

    def risk_max_intraday_filled_orders(self, *a, **k):
        self._risk_unsupported("max_intraday_filled_orders")

    def cancel(self, id, when=None, **kw):
        if isinstance(when, str):
            when = None
        if self._skip(when):
            return
        self._b.cancel(id)

    def cancel_all(self, when=None, **kw):
        if self._skip(when):
            return
        self._b.cancel_all()

    # state ----------------------------------------------------------
    @property
    def position_size(self):
        return self._b.position_size

    @property
    def position_avg_price(self):
        return self._b.position_avg_price

    @property
    def equity(self):
        return self._b.equity(self._ctx.close)

    @property
    def netprofit(self):
        return self._b.netprofit

    @property
    def openprofit(self):
        return self._b.open_profit(self._ctx.close)

    @property
    def closedtrades(self):
        return len(self._b.closed)

    @property
    def opentrades(self):
        return len(self._b.open)

    @property
    def margin_liquidation_price(self):
        """Price at which the open position would trigger a margin call (equity equals the
        required margin); na when flat or when no finite price exists (e.g. 100% margin)."""
        b = self._b
        q = b.position_size
        if not q:
            return NA
        r = (b.cfg.margin_long if q > 0 else b.cfg.margin_short) / 100.0
        c = self._ctx.close
        e = b.equity(c)
        den = q - r * abs(q)
        if r <= 0 or abs(den) < 1e-12:
            return NA
        p = (q * c - e) / den
        return p if p > 0 else NA

    @property
    def closedtrades_first_index(self):
        """Index of the oldest closed trade still available (TV trims very long histories);
        this runtime keeps every closed trade."""
        return 0

    @property
    def opentrades_capital_held(self):
        """Capital held by the open trades: position value x margin ratio."""
        b = self._b
        tot = 0.0
        for t in b.open:
            r = (b.cfg.margin_long if t.direction > 0 else b.cfg.margin_short) / 100.0
            tot += abs(t.qty) * t.entry_price * r
        return tot

    @property
    def initial_capital(self):
        return self._b.cfg.initial_capital

    @property
    def grossprofit(self):
        return self._b.grossprofit

    @property
    def grossloss(self):
        return self._b.grossloss

    @property
    def wintrades(self):
        return sum(1 for t in self._b.closed if t.net_pnl > 0)

    @property
    def losstrades(self):
        return sum(1 for t in self._b.closed if t.net_pnl < 0)

    @property
    def eventrades(self):
        return sum(1 for t in self._b.closed if t.net_pnl == 0)

    @property
    def max_drawdown(self):
        return self._b.max_drawdown

    @property
    def max_runup(self):
        return self._b.max_runup

    @property
    def max_drawdown_percent(self):
        return getattr(self._b, "max_drawdown_pct", 0.0)

    @property
    def max_runup_percent(self):
        return getattr(self._b, "max_runup_pct", 0.0)

    @property
    def netprofit_percent(self):
        ic = self._b.cfg.initial_capital
        return 100.0 * self._b.netprofit / ic if ic else NA

    @property
    def position_entry_name(self):
        return self._b.open[0].entry_id if self._b.open else ""

    @property
    def account_currency(self):
        return getattr(self._b, "account_currency", None) or "NONE"


def _oca(t):
    if t is None:
        return None
    return {"cancel": "cancel", "reduce": "reduce", "none": None}.get(str(t).split(".")[-1], None)


def _num(x):
    if x is None or (isinstance(x, float) and x != x):
        return None
    return x
