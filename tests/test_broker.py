"""Broker emulator behaviour."""
import pytest

from helpers import run, bars_ohlc, T0, H
from pine2py.runtime.broker import Broker, BrokerConfig, Order


def strat(body, decl="initial_capital=10000, default_qty_type=strategy.fixed, default_qty_value=1"):
    return f"//@version=6\nstrategy('t', {decl})\n{body}\n"


ROWS = [  # open, high, low, close
    (100, 101, 99, 100),
    (100, 106, 99, 105),
    (106, 110, 104, 108),
    (107, 109, 100, 101),
    (101, 103, 95, 96),
    (96, 99, 94, 98),
]


def test_market_order_fills_next_open():
    e = run(strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                  "if bar_index == 3\n    strategy.close('L')\n"), bars_ohlc(ROWS))
    t = e.trades()[0]
    assert t.entry_price == 106 and t.entry_bar == 2
    assert t.exit_price == 101 and t.exit_bar == 4
    assert t.exit_signal == "Close entry(s) order L"
    assert t.net_pnl == pytest.approx(-5)


def test_process_orders_on_close():
    e = run(strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                  "if bar_index == 3\n    strategy.close('L')\n",
                  "default_qty_type=strategy.fixed, default_qty_value=2, process_orders_on_close=true"),
            bars_ohlc(ROWS))
    t = e.trades()[0]
    assert (t.entry_price, t.entry_bar, t.exit_price, t.exit_bar) == (105, 1, 101, 3)
    assert t.net_pnl == pytest.approx(-8)


def test_commission_percent_and_percent_of_equity_sizing():
    decl = ("initial_capital=10000, default_qty_type=strategy.percent_of_equity, default_qty_value=50, "
            "commission_type=strategy.commission.percent, commission_value=0.1, process_orders_on_close=true")
    e = run(strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                  "if bar_index == 2\n    strategy.close('L')\n", decl), bars_ohlc(ROWS))
    t = e.trades()[0]
    q = 5000 / (105 * 1.001)
    assert t.qty == pytest.approx(q, abs=1e-6) and t.qty <= q
    comm = t.qty * 105 * 0.001 + t.qty * 108 * 0.001
    assert t.commission == pytest.approx(comm)
    assert t.net_pnl == pytest.approx(t.qty * 3 - comm)
    assert e.summary()["net_profit"] == pytest.approx(t.net_pnl)


def test_pyramiding_limit_and_reversal():
    body = ("if bar_index < 3\n    strategy.entry('L', strategy.long)\n"
            "if bar_index == 3\n    strategy.entry('S', strategy.short)\n")
    e = run(strat(body, "default_qty_type=strategy.fixed, default_qty_value=1, pyramiding=2"),
            bars_ohlc(ROWS))
    b = e.broker
    closed = e.trades()
    # two long entries (pyramiding=2), both closed by the reversal into the short
    assert [t.entry_id for t in closed] == ["L", "L"]
    assert all(t.exit_signal == "S" for t in closed)
    assert b.position_size == -1
    assert b.open[0].entry_price == 101  # bar 4 open


def test_close_qty_percent_and_close_all():
    body = ("if bar_index == 0\n    strategy.entry('L', strategy.long, qty=4)\n"
            "if bar_index == 1\n    strategy.close('L', qty_percent=50)\n"
            "if bar_index == 2\n    strategy.close_all(comment='flat')\n")
    e = run(strat(body), bars_ohlc(ROWS))
    tr = e.trades()
    assert [t.qty for t in tr] == [2, 2]
    assert tr[1].exit_signal == "Close position order" and tr[1].exit_comment == "flat"
    assert e.broker.position_size == 0


def test_exit_take_profit_and_stop():
    body = ("if bar_index == 0\n    strategy.entry('L', strategy.long)\n"
            "strategy.exit('X', 'L', limit=109, stop=90)\n")
    e = run(strat(body), bars_ohlc(ROWS))
    t = e.trades()[0]
    assert t.entry_price == 100 and t.exit_price == 109 and t.exit_bar == 2 and t.exit_signal == "X"

    body = ("if bar_index == 0\n    strategy.entry('L', strategy.long)\n"
            "strategy.exit('X', 'L', profit=10000, loss=500)\n")   # ticks (mintick 0.01)
    e = run(strat(body), bars_ohlc(ROWS))
    t = e.trades()[0]
    assert t.exit_price == 95 and t.exit_bar == 4


def test_limit_entry_and_gap_fill():
    body = "if bar_index == 2\n    strategy.entry('L', strategy.long, limit=102)\n"
    e = run(strat(body), bars_ohlc(ROWS))
    assert e.broker.open[0].entry_price == 102 and e.broker.open[0].entry_bar == 3
    body = "if bar_index == 3\n    strategy.entry('L', strategy.long, limit=103)\n"  # next open 101 < limit
    e = run(strat(body), bars_ohlc(ROWS))
    assert e.broker.open[0].entry_price == 101


def test_margin_call_algorithm():
    # 50% margin, long 100 units at 100 with 10000 capital -> margin call when price falls
    cfg = BrokerConfig(initial_capital=10000, margin_long=50, qty_step=1)
    b = Broker(cfg)
    bar = {"time": T0, "open": 100, "high": 100, "low": 100, "close": 100, "index": 0}
    b.on_bar_open(bar)
    b.place(Order("entry", "L", "long", qty=150), 100)
    b.on_bar_close(dict(bar))
    b.on_bar_open(dict(bar, index=1))       # fill at 100
    assert b.position_size == 150
    b.on_bar_close(dict(bar, index=1))
    low = {"time": T0 + H, "open": 70, "high": 70, "low": 70, "close": 70, "index": 2}
    b.on_bar_open(low)
    # manual: equity = 10000 + 150*(70-100) = 5500 ; margin = 150*70*0.5 = 5250 -> ok
    assert b.margin_calls == 0
    lower = {"time": T0 + 2 * H, "open": 60, "high": 60, "low": 60, "close": 60, "index": 3}
    b.on_bar_open(lower)
    # equity = 4000 ; margin = 4500 ; available = -500 ; loss = -1000 ; cover = trunc(1000/60)=16 ; x4 = 64
    assert b.margin_calls == 1
    assert b.closed[-1].qty == 64 and b.closed[-1].exit_signal == "Margin call"
    assert b.position_size == 150 - 64


def test_v5_default_margin_is_zero():
    cfg = BrokerConfig.from_declaration({}, 5)
    assert cfg.margin_long == 0 and cfg.margin_short == 0
    assert BrokerConfig.from_declaration({}, 6).margin_long == 100
