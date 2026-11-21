"""v0.2 regression tests: broker features, legacy syntax, request.security, UDTs, lexer fixes."""
import math

import pytest

from helpers import run, bars_ohlc, bars_from_closes, wave, T0, H
from pine2py import transpile
from pine2py.runtime.series import NA

ROWS = [  # open, high, low, close
    (100, 101, 99, 100),
    (100, 106, 99, 105),
    (106, 110, 104, 108),
    (107, 109, 100, 101),
    (101, 103, 95, 96),
    (96, 99, 94, 98),
]


def strat(body, decl="initial_capital=10000, default_qty_type=strategy.fixed, default_qty_value=1", v=6):
    return f"//@version={v}\nstrategy('t', {decl})\n{body}\n"


# ---------------------------------------------------------------- broker
def test_trailing_stop_activation_and_fill():
    e = run(strat("if bar_index == 0\n    strategy.entry('L', strategy.long)\n"
                  "    strategy.exit('X', 'L', trail_points=200, trail_offset=300)\n"), bars_ohlc(ROWS))
    t = e.trades()[0]
    assert t.entry_price == 100 and t.entry_bar == 1
    # activated at 102 on bar 1, best 110 on bar 2 -> stop 107, hit on bar 3
    assert t.exit_price == pytest.approx(107) and t.exit_bar == 3


def test_trailing_stop_trail_price_short():
    rows = [(100, 101, 99, 100), (100, 101, 94, 95), (95, 95.5, 90, 91), (91, 95, 90, 94), (94, 95, 93, 94)]
    e = run(strat("if bar_index == 0\n    strategy.entry('S', strategy.short)\n"
                  "    strategy.exit('X', 'S', trail_price=97, trail_offset=200)\n"), bars_ohlc(rows))
    t = e.trades()[0]
    # best low 90 -> stop 92; bar 3 goes 91 -> 90 -> 95: fills at 92
    assert t.exit_price == pytest.approx(92) and t.exit_bar == 3


def test_oca_cancel():
    src = strat("if bar_index == 0\n"
                "    strategy.entry('L', strategy.long, stop=107, oca_name='x', oca_type=strategy.oca.cancel)\n"
                "    strategy.entry('S', strategy.short, stop=97, oca_name='x', oca_type=strategy.oca.cancel)\n")
    e = run(src, bars_ohlc(ROWS))
    assert e.broker.position_size == 1 and not e.trades()
    assert e.broker.open[0].entry_price == 107


def test_without_oca_both_fire():
    src = strat("if bar_index == 0\n"
                "    strategy.entry('L', strategy.long, stop=107)\n"
                "    strategy.entry('S', strategy.short, stop=97)\n")
    e = run(src, bars_ohlc(ROWS))
    assert e.broker.position_size == -1


def test_oca_reduce():
    src = strat("if bar_index == 0\n"
                "    strategy.entry('L', strategy.long, qty=3)\n"
                "    strategy.order('TP', strategy.short, qty=2, limit=109, oca_name='b', oca_type=strategy.oca.reduce)\n"
                "    strategy.order('SL', strategy.short, qty=3, stop=96, oca_name='b', oca_type=strategy.oca.reduce)\n")
    e = run(src, bars_ohlc(ROWS))
    # TP fills 2 @109 on bar 2; SL reduced to 1 and fills @96 on bar 4 (open 101 -> low 95)
    assert e.broker.position_size == 0
    assert sorted((round(t.exit_price), t.qty) for t in e.trades()) == [(96, 1), (109, 2)]


def test_when_argument_v4():
    src = strat("strategy.entry('L', strategy.long, when=bar_index == 1)\n"
                "strategy.close('L', when=bar_index == 3)\n", v=4)
    t = run(src, bars_ohlc(ROWS)).trades()[0]
    assert (t.entry_bar, t.exit_bar) == (2, 4)


def test_long_bool_argument_v2():
    src = ("//@version=2\nstrategy('t', default_qty_type=strategy.fixed, default_qty_value=1)\n"
           "if bar_index == 1\n    strategy.entry('B', long=true)\n"
           "if bar_index == 3\n    strategy.entry('S', long=false)\n")
    e = run(src, bars_ohlc(ROWS))
    assert e.trades()[0].direction > 0 and e.broker.position_size == -1


def test_risk_allow_entry_in_long_only():
    src = strat("strategy.risk.allow_entry_in(strategy.direction.long)\n"
                "if bar_index == 1\n    strategy.entry('B', strategy.long)\n"
                "if bar_index == 3\n    strategy.entry('S', strategy.short)\n")
    e = run(src, bars_ohlc(ROWS))
    assert len(e.trades()) == 1 and e.broker.position_size == 0
    assert e.trades()[0].exit_bar == 4


def test_risk_max_position_size():
    src = strat("strategy.risk.max_position_size(2)\nif bar_index == 0\n    strategy.entry('B', strategy.long, qty=5)\n")
    assert run(src, bars_ohlc(ROWS)).broker.position_size == 2


def test_risk_max_drawdown_halts():
    src = strat("strategy.risk.max_drawdown(5, strategy.cash)\n"
                "if bar_index == 1\n    strategy.entry('B', strategy.long)\n"
                "if bar_index == 4\n    strategy.entry('B2', strategy.long)\n")
    e = run(src, bars_ohlc(ROWS))
    # long from 108 (bar 2 open... actually 106), equity falls >5 by bar 4 close -> flat, no new entries
    assert e.broker.halted and e.broker.position_size == 0


# ---------------------------------------------------------------- time()/session
def test_time_with_session():
    src = ("//@version=6\nindicator('t')\nplot(na(time(timeframe.period, '0800-1600')) ? 0 : 1, 's')\n"
           "plot(time('D') == time('D')[1] ? 1 : 0, 'd')\n")
    eng = run(src, bars_from_closes(wave(12)))
    assert eng.ctx.plots["s"][:6] == [0, 0, 1, 1, 0, 0]
    assert eng.ctx.plots["d"][1:7] == [1, 1, 1, 1, 1, 0]


# ---------------------------------------------------------------- lexer / parser
def test_wrapped_string_literal():
    src = '//@version=6\nindicator("t")\nx = input.bool(true, "a", tooltip = "first\n  second")\nplot(x ? 1 : 0)\n'
    from pine2py.lexer import tokenize
    assert any(t.type == "STRING" and t.value == "first second" for t in tokenize(src))
    transpile(src)


def test_switch_is_a_variable_name_before_v5():
    src = "//@version=4\nstudy('t')\nswitch=input(true, title='s')\nplot(switch ? 1 : 0)\n"
    transpile(src)


def test_label_na_cast_v4():
    src = "//@version=4\nstudy('t')\nvar lab = label(na)\nplot(close)\n"
    transpile(src)


def test_legacy_v2_functions():
    src = ("//@version=2\nstudy('t')\nr = rsi(close, 14)\ne = ema(close, 5)\n"
           "len = input(14, type=integer)\nplot(r + e + len)\n")
    run(src, bars_from_closes(wave(60)))


# ---------------------------------------------------------------- request.security
def _daily(closes):
    return run("//@version=6\nindicator('t')\n"
               "d = request.security(syminfo.tickerid, 'D', close)\n"
               "f(src) => request.security(syminfo.tickerid, 'D', src)\n"
               "plot(d, 'd')\nplot(f(close), 'm')\nplot(f(ta.sma(close, 2)), 's')\n",
               bars_from_closes(closes))


def test_security_htf_lookahead_off():
    closes = [float(i) for i in range(1, 25)]   # 4h bars: 6 per day
    eng = _daily(closes)
    d = eng.ctx.plots["d"]
    assert math.isnan(d[0]) and d[5] == 6 and d[6] == 6 and d[11] == 12 and d[12] == 12


def test_security_inside_user_function_uses_htf_argument():
    closes = [float(i) for i in range(1, 25)]
    eng = _daily(closes)
    assert eng.ctx.plots["m"][5:] == eng.ctx.plots["d"][5:]
    # sma(close, 2) on daily closes 6, 12 -> 9 at end of day 2
    assert eng.ctx.plots["s"][11] == pytest.approx(9)


# ---------------------------------------------------------------- UDT / methods / enums
def test_udt_method_and_enum():
    src = ("//@version=6\nindicator('t')\n"
           "enum Side\n    up = 'Up'\n    dn = 'Down'\n"
           "type Acc\n    float total = 0\n    int n = 0\n"
           "method add(Acc a, float v) =>\n    a.total += v\n    a.n += 1\n    a\n"
           "var acc = Acc.new()\nacc.add(close)\n"
           "s = close > open ? Side.up : Side.dn\n"
           "plot(acc.total / acc.n, 'avg')\nplot(s == Side.up ? 1 : 0, 'up')\n")
    closes = [1.0, 2.0, 3.0, 4.0]
    eng = run(src, bars_from_closes(closes))
    assert eng.ctx.plots["avg"] == [1.0, 1.5, 2.0, 2.5]


def test_function_overloads():
    src = ("//@version=6\nindicator('t')\n"
           "f(float x) => x * 2\nf(float x, float y) => x + y\n"
           "plot(f(close), 'a')\nplot(f(close, 1.0), 'b')\n")
    eng = run(src, bars_from_closes([3.0, 4.0]))
    assert eng.ctx.plots["a"] == [6.0, 8.0] and eng.ctx.plots["b"] == [4.0, 5.0]


def test_partial_exit_reissued_every_bar_fills_once_per_entry():
    # strategy.exit() called on every bar with qty_percent must not keep shaving the position
    rows = [(100, 101, 99, 100)] + [(100 + i, 102 + i, 99 + i, 101 + i) for i in range(1, 12)]
    src = strat("if bar_index == 0\n    strategy.entry('L', strategy.long, qty=10)\n"
                "strategy.exit('TP1', 'L', qty_percent=10, limit=strategy.position_avg_price + 1)\n"
                "strategy.exit('TP2', 'L', qty_percent=50, limit=strategy.position_avg_price + 50)\n")
    e = run(src, bars_ohlc(rows))
    assert [(t.exit_signal, t.qty) for t in e.trades()] == [("TP1", 1)]
    assert e.broker.position_size == 9


def test_trailing_state_survives_reissue():
    src = strat("if bar_index == 0\n    strategy.entry('L', strategy.long)\n"
                "strategy.exit('X', 'L', trail_points=200, trail_offset=300)\n")
    t = run(src, bars_ohlc(ROWS)).trades()[0]
    assert t.exit_price == pytest.approx(107) and t.exit_bar == 3


def test_timestamp_date_strings():
    from pine2py.runtime.lib import parse_date_string as p
    assert p("1 Jan 2024 00:00", "UTC") == 1704067200000
    assert p("Feb 01 2020 22:10:05", "UTC") == 1580595005000
    assert p("2020-02-20T15:30+02:00") == 1582205400000
    assert p("20 Jan 2021 GMT+3") == 1611090000000


def test_security_other_symbol_same_timeframe_and_loader():
    from pine2py import load_script
    from pine2py.runtime import Engine, SymbolInfo
    src = ("//@version=6\nindicator('t')\nplot(request.security('EX:OTHER', timeframe.period, close), 'o')\n"
           "plot(request.security('EX:OTHER', 'D', close), 'd')\n")
    chart = bars_from_closes([float(i) for i in range(1, 13)])
    other = bars_from_closes([float(10 * i) for i in range(1, 13)])
    calls = []

    def loader(sym):
        calls.append(sym)
        return other
    eng = Engine(load_script(src), SymbolInfo(mintick=0.01, timeframe="240"), data_loader=loader)
    eng.run(chart)
    assert eng.ctx.plots["o"] == [10.0 * i for i in range(1, 13)]
    d = eng.ctx.plots["d"]
    assert math.isnan(d[0]) and d[5] == 60 and d[6] == 60 and d[11] == 120
    assert calls == ["EX:OTHER"]


def test_str_format_time():
    src = ("//@version=6\nindicator('t')\nvar s = str.format_time(time, \"yyyy-MM-dd'T'HH:mm EEE\", 'UTC')\n"
           "plot(s == '2020-01-01T00:00 Wed' ? 1 : 0, 'ok')\n")
    assert run(src, bars_from_closes([1.0, 2.0])).ctx.plots["ok"] == [1, 1]


def test_strategy_close_without_open_entry_is_ignored():
    # entry and close signalled on the same bar: the close must not net out the new entry
    src = strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n    strategy.close('L')\n")
    e = run(src, bars_ohlc(ROWS))
    assert e.broker.position_size == 1 and not e.trades()


def test_namespace_not_hidden_by_variable():
    src = ("//@version=6\nindicator('t')\nline = line.new(bar_index, close, bar_index + 1, close)\n"
           "line2 = line.new(bar_index, close, bar_index + 1, close, color=color.red)\nplot(close)\n")
    run(src, bars_from_closes([1.0, 2.0]))


def test_numeric_direction_v4():
    src = ("//@version=4\nstrategy('t', default_qty_type=strategy.fixed, default_qty_value=1)\n"
           "strategy.entry('L', 1, when=bar_index == 1)\nstrategy.entry('S', 0, when=bar_index == 3)\n")
    e = run(src, bars_ohlc(ROWS))
    assert e.trades()[0].direction > 0 and e.broker.position_size == -1


def test_heikin_ashi_security():
    src = ("//@version=6\nindicator('t')\nha = ticker.heikinashi(syminfo.tickerid)\n"
           "plot(request.security(ha, timeframe.period, close), 'c')\n"
           "plot(request.security(ha, timeframe.period, open), 'o')\n")
    rows = [(10, 12, 9, 11), (11, 13, 10, 12), (12, 12, 8, 9)]
    eng = run(src, bars_ohlc(rows))
    c, o = eng.ctx.plots["c"], eng.ctx.plots["o"]
    assert c[0] == pytest.approx(10.5) and o[0] == pytest.approx(10.5)
    assert c[1] == pytest.approx(11.5) and o[1] == pytest.approx(10.5)
    assert o[2] == pytest.approx(11.0) and c[2] == pytest.approx(10.25)


def test_timeframe_change_and_legacy_forward_reference():
    src = ("//@version=6\nindicator('t')\nplot(timeframe.change('D') ? 1 : 0, 'c')\n")
    eng = run(src, bars_from_closes(wave(13)))
    assert eng.ctx.plots["c"][:8] == [1, 0, 0, 0, 0, 0, 1, 0]
    src2 = ("//@version=2\nstudy('t')\na = na(b[1]) ? 1 : b[1] + 1\nb = a * 2\nplot(a, 'a')\n")
    eng = run(src2, bars_from_closes(wave(4)))
    assert eng.ctx.plots["a"] == [1, 3, 7, 15]


def test_var_as_variable_name_and_trailing_comma():
    src = "//@version=3\nstudy('t')\nvar = input(close)\nx = var * 2\nplot(x)\n"
    run(src, bars_from_closes([1.0, 2.0]))
    src = "//@version=5\nindicator('t')\ns = switch 'a'\n    'a' => 1 ,\n    => 2\nplot(s)\n"
    run(src, bars_from_closes([1.0, 2.0]))
    src2 = "// @version=6\nindicator('t')\nm = switch 'a'\n    'a' => 1\n    => 2\nplot(m)\n"
    run(src2, bars_from_closes([1.0, 2.0]))


def test_string_concat_with_na_and_id_kwarg():
    src = ("//@version=6\nindicator('t')\ns = 'a' + (close > 100 ? 'b' : na)\n"
           "a = array.new_float(0)\narray.push(id=a, value=close)\n"
           "plot(s == 'a' ? array.size(id=a) : -1, 'p')\n")
    assert run(src, bars_from_closes([1.0, 2.0])).ctx.plots["p"] == [1, 1]


def test_function_reads_history_of_global_series():
    src = ("//@version=5\nindicator('t')\ng = ta.sma(close, 2)\nf() => g[1]\nplot(f(), 'p')\n")
    p = run(src, bars_from_closes([1.0, 3.0, 5.0, 7.0])).ctx.plots["p"]
    assert math.isnan(p[1]) and p[2] == 2 and p[3] == 4


def test_legacy_positional_when_in_close():
    src = ("//@version=3\nstrategy('t', default_qty_type=strategy.fixed, default_qty_value=1)\n"
           "strategy.entry('L', true, when=bar_index == 1)\nstrategy.close('L', bar_index == 3)\n"
           "strategy.close_all(bar_index == 99)\n")
    t = run(src, bars_ohlc(ROWS)).trades()[0]
    assert t.exit_bar == 4


def test_na_length_gives_na():
    src = "//@version=6\nindicator('t')\nlen = bar_index > 1 ? 2 : na\nplot(ta.sma(close, len), 'p')\n"
    p = run(src, bars_from_closes([1.0, 3.0, 5.0, 7.0])).ctx.plots["p"]
    assert math.isnan(p[0]) and p[3] == 6


def test_na_operand_in_or_is_false():
    # `(cond ? x : na) or y` -- na must behave as false, not as a truthy NaN
    src = ("//@version=5\nstrategy('t', default_qty_type=strategy.fixed, default_qty_value=1)\n"
           "useA = false\nexitCond = (useA ? close > 0 : na) or bar_index == 3\n"
           "strategy.entry('L', strategy.long, when=bar_index == 1)\nstrategy.close('L', when=exitCond)\n")
    t = run(src, bars_ohlc(ROWS)).trades()[0]
    assert t.exit_bar == 4
