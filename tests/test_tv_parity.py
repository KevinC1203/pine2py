"""Regression tests for behaviours established from TradingView Strategy Tester exports
(black-box ground truth, see tests/tv_validation/REPORT.md)."""
import math

import pytest

from helpers import bars_ohlc, T0, H
from pine2py import load_script
from pine2py.runtime import Engine, SymbolInfo


def strat(body, decl="initial_capital=10000, default_qty_type=strategy.fixed, default_qty_value=1"):
    return f"//@version=6\nstrategy('t', {decl})\n{body}\n"


def run(src, rows, mintick=0.01, mincontract=None, **kw):
    eng = Engine(load_script(src), SymbolInfo(mintick=mintick, mincontract=mincontract), **kw)
    eng.run(bars_ohlc(rows))
    return eng


ROWS = [(100, 101, 99, 100), (100, 106, 99, 105), (106, 110, 104, 108), (107, 109, 100, 101),
        (101, 103, 95, 96), (96, 99, 94, 98)]


def test_limit_snapped_to_tick_away_from_market():
    # long take-profit at 107.003 -> sell limit rounds up to 107.01
    e = run(strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                  "strategy.exit('X', 'L', limit = 107.003)\n"), ROWS)
    assert e.trades()[0].exit_price == pytest.approx(107.01)


def test_stop_snapped_down_for_sells():
    # long stop at 101.237 -> sell stop rounds down to 101.23
    e = run(strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                  "strategy.exit('X', 'L', stop = 101.237)\n"), ROWS)
    assert e.trades()[0].exit_price == pytest.approx(101.23)


def test_slippage_applies_to_stop_fills_not_limits():
    src = strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                "strategy.exit('X', 'L', stop = 101.5)\n",
                "initial_capital=10000, default_qty_type=strategy.fixed, default_qty_value=1, slippage=2")
    t = run(src, ROWS).trades()[0]
    assert t.entry_price == pytest.approx(106.02)       # market entry: +2 ticks
    assert t.exit_price == pytest.approx(101.48)        # stop: -2 ticks
    src = src.replace("stop = 101.5", "limit = 107")
    assert run(src, ROWS).trades()[0].exit_price == pytest.approx(107)


def test_percent_sizing_uses_close_with_slippage():
    # 10% of 10000 at close 105 + 2 ticks -> 1000 / 105.02
    src = strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n",
                "initial_capital=10000, default_qty_type=strategy.percent_of_equity, default_qty_value=10, slippage=2")
    e = run(src, ROWS, mincontract=0.0001)
    assert e.broker.open[0].qty == pytest.approx(9.5219)   # floor(1000/105.02, 4dp)


def test_explicit_qty_floored_to_mincontract():
    e = run(strat("if bar_index == 1\n    strategy.entry('L', strategy.long, qty = 0.123456789)\n"), ROWS,
            mincontract=0.001)
    assert e.broker.open[0].qty == pytest.approx(0.123)


def test_comment_profit_and_loss():
    body = ("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
            "strategy.exit('X', 'L', limit = {lim}, stop = {stp}, comment_profit = 'TP', comment_loss = 'SL')\n")
    t = run(strat(body.format(lim=107, stp=90)), ROWS).trades()[0]
    assert (t.exit_signal, t.exit_comment) == ("X", "TP")
    t = run(strat(body.format(lim=200, stp=101.5)), ROWS).trades()[0]
    assert t.exit_comment == "SL"


def test_time_close_derived_from_timeframe():
    src = "//@version=6\nindicator('t')\nplot(time_close - time)\n"
    eng = Engine(load_script(src), SymbolInfo(timeframe="240"))
    eng.run(bars_ohlc(ROWS))
    assert eng.ctx.time_close - eng.ctx.time == H


def test_trade_start_gates_orders_before_range():
    src = strat("if bar_index == 0 or bar_index == 3\n    strategy.entry('L', strategy.long)\n")
    e = run(src, ROWS, trade_start=T0 + 2 * H)
    assert e.broker.open[0].entry_time == T0 + 4 * H


def test_str_tostring_number_patterns():
    from pine2py.runtime.lib import str_tostring, str_format
    # TV export signals: comment = "S " + str.tostring(63.79, "0") + "%" -> "S 64%"
    assert str_tostring(63.78694555, "0") == "64"
    assert str_tostring(11.64, "#.#") == "11.6" and str_tostring(11.0, "#.#") == "11"
    assert str_tostring(1234567.891, "#,###.00") == "1,234,567.89"
    assert str_tostring(0.256, "#.#%") == "25.6%"
    assert str_format("{0,number,#.#} / {1}", 3.14159, 2.0) == "3.1 / 2"


def test_percent_sizing_marks_equity_at_close_not_slipped_price():
    # short open from bar 1, reversal sized on bar 3: equity uses close 101, unit price 101.02
    src = strat("if bar_index == 0\n    strategy.entry('S', strategy.short)\n"
                "if bar_index == 3\n    strategy.entry('L', strategy.long)\n",
                "initial_capital=10000, default_qty_type=strategy.percent_of_equity, default_qty_value=10, slippage=2")
    e = run(src, ROWS, mincontract=0.0001)
    s_qty = e.trades()[0].qty                   # 1000 / 99.98 floored
    eq = 10000 + s_qty * (99.98 - 101)
    import math
    assert e.broker.open[0].qty == pytest.approx(math.floor(eq * 0.1 / 101.02 * 1e4) / 1e4)


def test_closed_entry_cancels_its_pending_exit():
    # 'X' (stop 104) is left pending when 'L' is closed; the re-opened 'L' must not inherit it
    src = strat("if bar_index == 0 or bar_index == 2\n    strategy.entry('L', strategy.long)\n"
                "if strategy.position_size > 0 and bar_index == 1\n"
                "    strategy.exit('X', 'L', stop = 104)\n    strategy.close('L')\n")
    e = run(src, ROWS)
    assert len(e.trades()) == 1 and len(e.broker.open) == 1
    assert e.broker.open[0].entry_price == pytest.approx(107)


def test_margin_call_zero_cover_liquidates_one_unit():
    rows = [(100, 100, 100, 100), (100, 100, 100, 100), (100, 100.5, 100, 100.2), (100.2, 100.2, 100.2, 100.2)]
    src = strat("if bar_index == 0\n    strategy.entry('S', strategy.short)\n",
                "initial_capital=1000, default_qty_type=strategy.percent_of_equity, default_qty_value=100")
    e = run(src, rows, mincontract=1)
    mc = [t for t in e.trades() if t.exit_signal == "Margin call"]
    assert len(mc) == 1 and mc[0].qty == pytest.approx(1)
    assert e.broker.open[0].qty == pytest.approx(9)


def test_for_loop_with_type_keyword_and_table_set_position():
    src = strat("var t = table.new(position.top_right, 1, 1)\ntable.set_position(t, position.bottom_left)\n"
                "s = 0\nfor int i = 0 to 2\n    s += i\nif s == 3 and bar_index == 1\n    strategy.entry('L', strategy.long)\n")
    assert len(run(src, ROWS).broker.open) == 1


def test_time_with_non_session_string_is_not_restricted():
    # time(tf, "America/New_York"): the 2nd positional arg is a session; TV ignores the invalid string
    src = strat("t = time(timeframe.period, 'America/New_York')\n"
                "if not na(t) and dayofweek(t) > 0 and bar_index == 1\n    strategy.entry('L', strategy.long)\n")
    assert len(run(src, ROWS).broker.open) == 1


def test_fractional_trail_offset_truncated_to_whole_ticks():
    src = strat("if bar_index == 0\n    strategy.entry('L', strategy.long)\n"
                "    strategy.exit('X', 'L', trail_points = 1, trail_offset = 150.7)\n")
    t = run(src, ROWS).trades()[0]
    assert t.exit_price == pytest.approx(104.5)    # best 106 - 150 ticks


def test_explicit_exit_qty_floored_to_mincontract():
    src = strat("if bar_index == 0\n    strategy.entry('L', strategy.long, qty = 1.0)\n"
                "    strategy.exit('X', 'L', qty = 0.40005, limit = 105)\n")
    e = run(src, ROWS, mincontract=0.0001)
    assert e.trades()[0].qty == pytest.approx(0.4)
    assert e.broker.open[0].qty == pytest.approx(0.6)


def test_round_fills_quotes_market_fills_and_sizing_on_tick_grid():
    rows = [(100.0, 100.4, 99.6, 100.26), (100.37, 101, 100, 100.6), (100.6, 101, 100, 100.74)]
    src = strat("if bar_index == 0\n    strategy.entry('L', strategy.long)\nif bar_index == 1\n    strategy.close('L')\n",
                "initial_capital=1000, default_qty_type=strategy.percent_of_equity, default_qty_value=100")
    e = run(src, rows, mintick=1, mincontract=0.001, round_fills=True)
    t = e.trades()[0]
    assert t.entry_price == 100 and t.exit_price == 101       # 100.37 -> 100, 100.6 -> 101
    assert t.qty == pytest.approx(10.0)                        # sized at close 100.26 -> 100


def test_unfunded_fixed_entry_is_skipped():
    # 1 unit at ~105 with 100 capital and 100% margin: TV does not open it
    src = strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n",
                "initial_capital=100, default_qty_type=strategy.fixed, default_qty_value=1")
    assert len(run(src, ROWS).broker.open) == 0
    src = src.replace("initial_capital=100", "initial_capital=200")
    assert len(run(src, ROWS).broker.open) == 1


def test_stop_entry_sized_at_its_stop_price():
    src = strat("if bar_index == 1\n    strategy.entry('L', strategy.long, stop = 107.5)\n",
                "initial_capital=10000, default_qty_type=strategy.percent_of_equity, default_qty_value=100")
    e = run(src, ROWS, mincontract=0.000001)
    t = e.broker.open[0]
    assert t.entry_price == pytest.approx(107.5)
    assert t.qty == pytest.approx(math.floor(10000 / 107.5 * 1e6) / 1e6)


def test_security_lower_tf_returns_intrabar_array():
    from helpers import Bar
    chart = bars_ohlc([(1, 4, 1, 4), (5, 8, 5, 8)])                 # 1H bars
    m15 = [Bar(T0 + i * H // 4, 1 + i, 1 + i, 1 + i, 1 + i, 1.0) for i in range(8)]
    src = ("//@version=6\nindicator('t')\narr = request.security_lower_tf(syminfo.tickerid, '60', close)\n"
           "plot(arr.size(), 'n')\nplot(arr.size() > 0 ? arr.first() : na, 'f')\nplot(arr.sum(), 's')\n")
    eng = Engine(load_script(src), SymbolInfo(mintick=0.01, timeframe="240"), extra_data={(None, "60"): m15})
    eng.run(chart)
    assert eng.ctx.plots["n"] == [4, 4]
    assert eng.ctx.plots["f"] == [1, 5]
    assert eng.ctx.plots["s"] == [10, 26]


def test_later_full_size_exit_gets_no_quantity():
    # 'SL' (created first) reserves the whole entry; the later 'TP' cannot fill even though
    # its limit is touched first
    src = strat("if bar_index == 0\n    strategy.entry('L', strategy.long)\n"
                "if strategy.position_size > 0\n    strategy.exit('SL', 'L', stop = 95)\n"
                "    strategy.exit('TP', 'L', limit = 107)\n")
    e = run(src, ROWS)
    t = e.trades()[0]
    assert t.exit_signal == "SL" and t.exit_price == pytest.approx(95)


def test_matrix_basic_methods():
    src = strat("var matrix<float> m = matrix.new<float>(2, 3, na)\n"
                "m.set(1, 2, close)\nmatrix.set(m, 0, 0, 1.0)\n"
                "float x = m.get(1, 2)\n"
                "if bar_index == 0 and x == close and m.rows() == 2 and matrix.columns(m) == 3 and na(m.get(0, 1)) and matrix.get(m, 0, 0) == 1.0\n"
                "    strategy.entry('L', strategy.long)\n"
                "if bar_index == 2\n    strategy.close('L')\n")
    assert len(run(src, ROWS).trades()) == 1


def test_margin_call_fill_carries_slippage():
    # short 100% of equity at 99.98 (slipped): the shortfall at the next open (100) is
    # liquidated 2 ticks above it, as in the IWsVZZLF export
    rows = [(100, 100, 100, 100), (100, 100, 100, 100), (100, 100.5, 100, 100.2), (100.2, 100.2, 100.2, 100.2)]
    src = strat("if bar_index == 0\n    strategy.entry('S', strategy.short)\n",
                "initial_capital=1000, default_qty_type=strategy.percent_of_equity, default_qty_value=100, slippage=2")
    e = run(src, rows, mincontract=1)
    mc = [t for t in e.trades() if t.exit_signal == "Margin call"]
    assert mc and mc[0].exit_price == pytest.approx(100.02)


def test_security_ignore_invalid_symbol_returns_na():
    src = strat("x = request.security('NOPE:XYZ', 'D', close, ignore_invalid_symbol = true)\n"
                "if bar_index == 1 and na(x)\n    strategy.entry('L', strategy.long)\n"
                "if bar_index == 3\n    strategy.close('L')\n")
    assert len(run(src, ROWS).trades()) == 1
    with pytest.raises(NotImplementedError):
        run(strat("x = request.security('NOPE:XYZ', 'D', close)\nplot(x)\n"), ROWS)


def test_strategy_variable_history_independent_of_lazy_and():
    # v6 `and` is lazy: strategy.position_size[1] must still see the previous bar's value
    src = strat("var int hit = -1\nif strategy.position_size > 0 and strategy.position_size[1] == 0\n    hit := bar_index\n"
                "if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                "if hit == 2 and bar_index == 3\n    strategy.close('L')\n")
    t = run(src, ROWS).trades()
    assert len(t) == 1 and t[0].exit_bar == 4


def test_closedtrades_max_drawdown_percent():
    src = strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                "if bar_index == 3\n    strategy.close('L')\n"
                "var float dd = na\nif strategy.closedtrades > 0\n    dd := strategy.closedtrades.max_drawdown_percent(0)\n"
                "if dd > 0 and bar_index == 4\n    strategy.entry('L2', strategy.long)\n")
    e = run(src, ROWS)
    t = e.trades()[0]
    assert t.drawdown > 0 and len(e.trades()) + len(e.broker.open) == 2


def test_request_footprint_is_na_without_data():
    src = strat("footprint fp = request.footprint(50, 70)\n"
                "float d = not na(fp) ? fp.delta() : 0.0\n"
                "if not na(fp)\n    volume_row r = fp.poc()\n    d := r.up_price()\n"
                "if bar_index == 1 and na(fp) and d == 0.0\n    strategy.entry('L', strategy.long)\n"
                "if bar_index == 3\n    strategy.close('L')\n")
    assert len(run(src, ROWS).trades()) == 1


def test_foreign_security_without_bar_in_period_carries_last_value():
    from pine2py.runtime import Bar
    D = 86_400_000
    chart = [Bar(T0 + i * D, *r, 1.0) for i, r in enumerate(ROWS)]
    # the foreign daily feed lacks the 3rd day: gaps_off returns the previous foreign close
    other = [Bar(T0 + i * D, 50.0 + i, 50.0 + i, 50.0 + i, 50.0 + i, 1.0, None) for i in range(len(ROWS)) if i != 2]
    src = strat("x = request.security('X:Y', 'W', close)\ny = request.security('X:Y', 'D', close)\nplot(y, 'y')\n")
    eng = Engine(load_script(src), SymbolInfo(mintick=0.01, timeframe="D"), extra_data={"X:Y": other})
    eng.run(chart)
    ys = eng.ctx.plots["y"]
    assert ys[1] == 51.0 and ys[2] == 51.0 and ys[3] == 53.0


def test_nested_strategy_builtins():
    src = strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                "if bar_index == 3 and strategy.closedtrades.first_index == 0 and strategy.opentrades.capital_held > 0\n"
                "    strategy.close('L')\n")
    assert len(run(src, ROWS).trades()) == 1


def test_security_lower_tf_tuple_returns_one_array_per_element():
    from pine2py.runtime import Bar
    D = 86_400_000
    chart = [Bar(T0 + i * D, *r, 1.0) for i, r in enumerate(ROWS)]
    ltf = [Bar(T0 + i * D + h * H, 1.0 + h, 2.0 + h, 0.5, 1.5, 1.0) for i in range(len(ROWS)) for h in range(3)]
    src = strat("[o, h] = request.security_lower_tf(syminfo.tickerid, '60', [open, high])\n"
                "if bar_index == 1 and array.size(o) == 3 and array.get(h, 2) == 4.0\n    strategy.entry('L', strategy.long)\n"
                "if bar_index == 3\n    strategy.close('L')\n")
    eng = Engine(load_script(src), SymbolInfo(mintick=0.01, timeframe="D"), extra_data={(None, "60"): ltf})
    eng.run(chart)
    assert len(eng.trades()) == 1


def test_nas100_resolves_to_dukascopy_usatech():
    # Dukascopy's Nasdaq-100 CFD is USATECHIDXUSD (USA100IDXUSD returns 404)
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
    import tvdata
    tier, src, tk, _ = tvdata.resolve("OANDA:NAS100USD")
    assert (src, tk) == ("dukascopy", "USATECHIDXUSD")


def test_import_path_with_hyphenated_user():
    from pine2py.parser import parse
    prog = parse("//@version=5\nimport Trading-IQ/ICTlibrary/1 as IQ\nx = 1\n")
    imp = [s for s in prog.body if type(s).__name__ == "Import"][0]
    assert (imp.user, imp.name, imp.version, imp.alias) == ("Trading-IQ", "ICTlibrary", 1, "IQ")


def test_ask_bid_are_na_off_tick_charts():
    e = run(strat("if bar_index == 1 and na(ask) and na(bid)\n    strategy.entry('L', strategy.long)\n"), ROWS)
    assert len(e.broker.open) == 1


def test_array_percentiles():
    from pine2py.runtime import lib
    a = [15, 20, 35, 40, 50]
    assert lib.array_percentile_nearest_rank(a, 40) == 20
    assert lib.array_percentile_nearest_rank(a, 100) == 50
    assert lib.array_percentile_linear_interpolation(a, 50) == 35
    assert lib.array_percentile_linear_interpolation(a, 10) == pytest.approx(17.0)


COF_DEMO = '''//@version=6
strategy("Executions after order fills demo", overlay = true, calc_on_order_fills = true)
if strategy.position_size == 0.0
    strategy.entry("Buy", strategy.long)
float stopLoss = strategy.position_avg_price * 0.95
float takeProfit = strategy.position_avg_price * 1.05
strategy.exit("Exit", stop = stopLoss, limit = takeProfit)
varip int execs = 0
int plain = 0
execs += 1
plain += 1
'''


def test_calc_on_order_fills_reexecutes_after_fills():
    # TV manual (Strategies / calc_on_order_fills): after each fill the script executes
    # again and its new orders fill on the following ticks of the same bar.
    rows = [(100, 101, 99, 100), (100, 112, 99, 111), (111, 112, 104, 108)]
    e = run(COF_DEMO, rows)
    t = e.trades()
    # bar 1 (open nearer the low: O-L-H-C): Buy at the open, exits are placed by the fill
    # execution, the 105 take-profit fills on the way up; the new Buy placed by that intrabar
    # execution waits for the next bar's open (black-box ATF5bdhc: re-entry after an intrabar
    # trailing exit fills at the next open, not at a later tick of the same bar)
    assert (t[0].entry_bar, t[0].entry_price, t[0].exit_bar, t[0].exit_price) == (1, 100, 1, 105.0)
    assert (t[1].entry_bar, t[1].entry_price) == (2, 111)
    # varip counts every execution, plain variables are rolled back
    assert e.script.p2_execs > len(rows)


def test_without_calc_on_order_fills_one_trade_per_bar():
    e = run(COF_DEMO.replace("calc_on_order_fills = true", "calc_on_order_fills = false"),
            [(100, 101, 99, 100), (100, 112, 99, 111), (111, 112, 104, 108)])
    assert e.trades()[0].exit_bar >= 1 and e.trades()[0].entry_bar == 1 and len(e.trades()) == 1


def test_account_currency_conversion_uses_supplied_rate():
    # TV manual (Strategies / Currency): monetary values are multiplied by the previous
    # daily chart->account rate (black-box pWT8wmAC: USDT chart, USD report, each trade's
    # P&L = chart P&L x previous UTC day's USDT/USD close); cash commissions are account money
    src = strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\nif bar_index == 3\n    strategy.close('L')\n",
                decl="initial_capital=1000000, default_qty_type=strategy.fixed, default_qty_value=1, "
                     "commission_type=strategy.commission.cash_per_order, commission_value=2")
    e = run(src, ROWS, fx_rate=lambda t: 150.0, account_currency="JPY")
    t = e.trades()[0]
    # gross (101 - 106) x 1 = -5 USD -> -750 JPY, minus 2 x 2 JPY commissions
    assert t.net_pnl == pytest.approx(-754.0)
    assert e.ctx.strategy.account_currency == "JPY"


def test_strategy_percent_metrics_are_variables():
    e = run(strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\nif bar_index == 4\n    strategy.close('L')\n"
                  "x = strategy.max_drawdown_percent + strategy.max_runup_percent + strategy.netprofit_percent\n"), ROWS)
    st = e.ctx.strategy
    assert st.netprofit_percent == pytest.approx(100 * st.netprofit / 10000)
    assert st.max_drawdown_percent >= 0 and isinstance(st.max_runup_percent, float)


def test_color_new_with_na_transparency_is_na():
    from pine2py.runtime import lib
    assert lib.color_new("#FF0000", float("nan")) is None
    assert lib.color_rgb(float("nan"), 0, 0) is None


def test_market_order_cancelled_during_open_fills_is_skipped():
    # an OCA-cancel inside the open-fill loop must not crash (EHnZGhY5)
    src = strat("if bar_index == 1\n    strategy.entry('A', strategy.long, oca_name='g', oca_type=strategy.oca.cancel)\n"
                "    strategy.entry('B', strategy.long, oca_name='g', oca_type=strategy.oca.cancel)\n",
                decl="initial_capital=10000, default_qty_type=strategy.fixed, default_qty_value=1, pyramiding=2")
    e = run(src, ROWS)
    assert len(e.broker.open) == 1


def test_sizing_slippage_only_with_margin_requirement():
    # black-box: with margin 100 (v6 default) a market entry is sized at close + slippage;
    # with margin 0 (v5 default, or margin_long=0) at the tick-rounded close (JqHBw7D3, 5fFW7vOH)
    body = "if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
    dec = "initial_capital=10000, default_qty_type=strategy.percent_of_equity, default_qty_value=10, slippage=5"
    e6 = run(strat(body, dec), ROWS, mincontract=0.0001)
    e0 = run(strat(body, dec + ", margin_long=0"), ROWS, mincontract=0.0001)
    assert e6.broker.open[0].qty == pytest.approx(math.floor(1000 / 105.05 / 0.0001) * 0.0001)
    assert e0.broker.open[0].qty == pytest.approx(math.floor(1000 / 105.00 / 0.0001) * 0.0001)


def test_cash_sizing_ignores_commission():
    # black-box (4DkeA0yv): default_qty_type=cash 1000 with 0.1% commission at 13.471 -> 74.233
    rows = [(13.5, 13.6, 13.4, 13.471), (13.471, 13.48, 13.46, 13.47), (13.47, 13.48, 13.46, 13.47)]
    src = strat("if bar_index == 0\n    strategy.entry('L', strategy.long)\n",
                decl="initial_capital=100000, default_qty_type=strategy.cash, default_qty_value=1000, "
                     "commission_type=strategy.commission.percent, commission_value=0.1")
    e = run(src, rows, mintick=0.001, mincontract=0.001)
    assert e.broker.open[0].qty == pytest.approx(74.233)


def test_harness_infers_chart_timeframe_from_fill_times():
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
    import tv_validate as V
    m = 60_000
    t0 = 1_700_000_000_000 - 1_700_000_000_000 % (240 * m)
    trades = [{"entry": {"time": t0 + (7 * i + 1) * 3 * m}, "exit": {"time": t0 + (7 * i + 3) * 3 * m}} for i in range(20)]
    s = {"row": {"Symbol": "BINANCE:BTCUSDT"}, "trades": trades}
    assert V.infer_chart_tf(s, "15") == "3"
    aligned = [{"entry": {"time": t0 + i * 15 * m}, "exit": {"time": t0 + (i + 2) * 15 * m}} for i in range(20)]
    assert V.infer_chart_tf({"row": {"Symbol": "BINANCE:BTCUSDT"}, "trades": aligned}, "15") == "15"


def test_label_all_and_udt_bar_default_and_lib_method_function_form():
    lib = '''//@version=5
library("L")
export type P
    float hi = high
    int n = 0
export method bump(P p, int k) =>
    p.n += k
    p.n
'''
    src = '''//@version=5
indicator("t", max_labels_count=3)
import u/L/1 as Q
p = Q.P.new()
plot(p.hi, "hi")
plot(Q.bump(p, 2), "b")
label.new(bar_index, close, "x")
plot(label.all.size(), "n")
'''
    eng = Engine(load_script(src, "t", libs=lambda u, n, v: lib), SymbolInfo(mintick=0.01))
    eng.run(bars_ohlc([(1, 2 + i, 0.5, 1.5) for i in range(5)]))
    get = lambda k: list(eng.ctx.plots[k])
    assert get("hi") == [2, 3, 4, 5, 6]          # field default read at creation
    assert get("b") == [2] * 5                    # Q.bump(p, 2): method called as function
    assert get("n") == [1, 2, 3, 3, 3]            # label.all capped at max_labels_count


def test_trailing_stop_reached_before_fixed_stop_on_same_leg():
    # 6hnGTVTM: on the high->low leg the trail stop (best - offset) is touched before the
    # fixed stop further down, so the trail fills
    rows = [(100, 101, 99, 100), (100, 101, 99, 100), (100, 110, 90, 95), (95, 96, 94, 95)]
    e = run(strat("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
                  "strategy.exit('X', 'L', stop = 91, trail_price = 105, trail_offset = 200)\n"), rows)
    assert e.trades()[0].exit_price == pytest.approx(108.0)


def test_cash_sizing_has_no_slippage_even_with_margin():
    # black-box (JBkhGG04, v6 margin 100, slippage 2): 100 cash long at close 8.32 -> 12.0192
    body = "if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
    dec = "initial_capital=10000, default_qty_type=strategy.cash, default_qty_value=1000, slippage=5"
    e = run(strat(body, dec), ROWS, mincontract=0.0001)
    assert e.broker.open[0].qty == pytest.approx(math.floor(1000 / 105.00 / 0.0001) * 0.0001)


def _fifo_demo(rule):
    # User Manual, Strategies > Closing a market position ("Exit demo"): close("Buy2") for 10
    # units closes the 5-unit "Buy1" trade first, then half of "Buy2" (FIFO); with ANY it
    # closes "Buy2" itself.
    body = ("if bar_index == 0\n    strategy.entry('Buy1', strategy.long, 5)\n"
            "if bar_index == 1\n    strategy.entry('Buy2', strategy.long, 10)\n"
            "if bar_index == 2\n    strategy.close('Buy2')\n")
    dec = f"initial_capital=10000, pyramiding=2, close_entries_rule='{rule}'"
    return run(strat(body, dec), ROWS).broker


def test_fifo_close_by_id_closes_oldest_trade_first():
    b = _fifo_demo("FIFO")
    assert [(t.entry_id, t.qty) for t in b.closed] == [("Buy1", 5), ("Buy2", 5)]
    assert [(t.entry_id, t.qty) for t in b.open] == [("Buy2", 5)]
    b = _fifo_demo("ANY")
    assert [(t.entry_id, t.qty) for t in b.closed] == [("Buy2", 10)]
    assert [(t.entry_id, t.qty) for t in b.open] == [("Buy1", 5)]


def test_fifo_later_close_call_replaces_pending_close():
    # black-box (FIFO grids 3VLM19TH/ABkXz6BY/9pHwOZsM): several strategy.close() calls on
    # one bar -> one close order, the last one called (here 'C' for its 3 units)
    body = ("if bar_index == 0\n    strategy.entry('A', strategy.long, 1)\n"
            "    strategy.entry('B', strategy.long, 2)\n    strategy.entry('C', strategy.long, 3)\n"
            "if bar_index == 2\n    strategy.close('A')\n    strategy.close('B')\n    strategy.close('C')\n")
    b = run(strat(body, "initial_capital=10000, pyramiding=5"), ROWS).broker
    assert [(t.entry_id, t.qty) for t in b.closed] == [("A", 1), ("B", 2)]
    assert sum(t.qty for t in b.open) == 3


def test_harness_infers_coarser_chart_timeframe():
    # Y41VPgEV exported as '1H' but every fill is on a Monday 00:00 UTC -> weekly chart
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
    import tv_validate as V
    day, week = 86_400_000, 7 * 86_400_000
    mon = 1_700_000_000_000 - (1_700_000_000_000 - 4 * day) % week
    trades = [{"entry": {"time": mon + i * 2 * week}, "exit": {"time": mon + (i * 2 + 1) * week}} for i in range(20)]
    assert V.infer_chart_tf({"row": {"Symbol": "COINBASE:BTCUSD"}, "trades": trades}, "60") == "W"
    daily = [{"entry": {"time": mon + i * 3 * day}, "exit": {"time": mon + (i * 3 + 1) * day}} for i in range(20)]
    assert V.infer_chart_tf({"row": {"Symbol": "COINBASE:BTCUSD"}, "trades": daily}, "60") == "D"


def test_marketable_limit_entry_sized_at_close():
    # black-box (JqHBw7D3, 100% of equity, 0.1% commission): a limit buy at close + 3 ticks
    # is already marketable -> sized at the close (1000 / (34.12 * 1.001) = 29.279)
    rows = [(34.0, 34.5, 33.9, 34.12), (34.12, 34.4, 33.5, 33.73), (33.7, 33.8, 33.6, 33.7)]
    body = "if bar_index == 0\n    strategy.entry('L', strategy.long, limit=close + 3 * syminfo.mintick)\n"
    dec = ("initial_capital=1000, default_qty_type=strategy.percent_of_equity, default_qty_value=100, "
           "commission_type=strategy.commission.percent, commission_value=0.1")
    e = run(strat(body, dec), rows, mintick=0.01, mincontract=0.001)
    assert e.broker.open[0].qty == pytest.approx(29.279)


def test_exit_for_entry_not_open_or_pending_is_dropped():
    # black-box (4b2zWsyX): strategy.exit(from_entry='L') issued while only 'S' is open does
    # not wait for a later 'L' entry (its limit, computed during the short, would fill at once)
    body = ("if bar_index == 0\n    strategy.entry('S', strategy.short)\n"
            "if bar_index == 1\n    strategy.exit('LX', from_entry='L', limit=50.0)\n"
            "if bar_index == 2\n    strategy.entry('L', strategy.long)\n")
    b = run(strat(body, "initial_capital=100000, default_qty_type=strategy.fixed, default_qty_value=1"), ROWS).broker
    assert [t.entry_id for t in b.open] == ["L"]
    assert all(t.exit_signal != "LX" for t in b.closed)
    # ... but an exit issued together with its (pending) entry still applies
    body2 = ("if bar_index == 1\n    strategy.entry('L', strategy.long)\n"
             "    strategy.exit('LX', from_entry='L', limit=107.0)\n")
    b2 = run(strat(body2), ROWS).broker
    assert [t.exit_signal for t in b2.closed] == ["LX"]


def test_not_equal_with_na_is_false():
    # User Manual (Type system, `na` value): ==, != and every comparison operator return
    # false when an operand is na.  ATF5bdhc: `strategy.closedtrades != strategy.closedtrades[1]`
    # must be false on the first bar (it reset `var` state to na and blocked every re-entry).
    src = "//@version=5\nindicator('t')\nplot(close != close[1] ? 1 : 0, 'a')\nplot(close != close ? 1 : 0, 'b')\n" \
          "plot(close != open ? 1 : 0, 'c')\n"
    e = run(src, ROWS)
    assert e.ctx.plots["a"][0] == 0 and e.ctx.plots["a"][1] == 1
    assert e.ctx.plots["b"][1] == 0 and e.ctx.plots["c"][1] == 1


def test_cof_order_after_open_fill_fills_at_open():
    # black-box (ATF5bdhc, calc_on_order_fills: exit at the 00:48 open 0.07408, re-entry at
    # 0.07408): a market order placed by the execution that follows a fill at the bar's open
    # fills at that same open price, not on the next tick
    src = ("//@version=5\nstrategy('t', calc_on_order_fills=true)\n"
           "if bar_index == 0\n    strategy.entry('L', strategy.long, 1)\n"
           "if bar_index == 1 and strategy.position_size > 0\n    strategy.close('L')\n")
    rows = [(100, 101, 99, 100), (100.5, 102, 98, 101), (103, 110, 102, 109)]
    t = run(src, rows).trades()
    assert (t[0].entry_bar, t[0].entry_price, t[0].exit_bar, t[0].exit_price) == (1, 100.5, 1, 100.5)


def test_cof_order_sized_at_execution_tick_price():
    # black-box (ATF5bdhc, cash 10): an entry placed in the execution after an open fill is
    # sized at that open (10 / 0.07408 = 134.989), not at the bar's close
    src = ("//@version=5\nstrategy('t', calc_on_order_fills=true, default_qty_type=strategy.cash, "
           "default_qty_value=10, initial_capital=20, pyramiding=2)\n"
           "if bar_index == 0\n    strategy.entry('L', strategy.long, 1)\n"
           "if bar_index == 1 and strategy.position_size == 1\n    strategy.entry('L2', strategy.long)\n")
    rows = [(0.074, 0.0745, 0.0735, 0.074), (0.07408, 0.0748, 0.07335, 0.07466), (0.0747, 0.075, 0.074, 0.0749)]
    e = run(src, rows, mintick=0.00001, mincontract=0.001)
    assert [t.qty for t in e.broker.open if t.entry_id == "L2"] == [pytest.approx(134.989)]


def test_cof_second_open_round_fills_on_next_tick_sized_there():
    # black-box (ATF5bdhc 2026-06-08 01:27, cash 10, O 0.0789 H 0.07993 L 0.07877): short
    # entry at the open, the condition close placed after that fill also at the open, the long
    # placed after the close fills on the next tick (the low, 0.07877) and is sized there
    # (126.951 = 10 / 0.07877)
    src = ("//@version=5\nstrategy('t', calc_on_order_fills=true, default_qty_type=strategy.cash, "
           "default_qty_value=10, initial_capital=1000)\n"
           "if bar_index == 0\n    strategy.entry('S', strategy.short)\n"
           "if bar_index == 1 and strategy.position_size < 0\n    strategy.close('S')\n"
           "if bar_index == 1 and strategy.position_size == 0 and strategy.closedtrades == 1\n"
           "    strategy.entry('L', strategy.long)\n")
    rows = [(0.0790, 0.0792, 0.0788, 0.0789), (0.0789, 0.07993, 0.07877, 0.07943), (0.0794, 0.08, 0.0791, 0.0799)]
    e = run(src, rows, mintick=0.00001, mincontract=0.001)
    t = e.trades()
    assert (t[0].entry_bar, t[0].entry_price, t[0].exit_bar, t[0].exit_price) == (1, 0.0789, 1, 0.0789)
    lg = [x for x in e.broker.open if x.entry_id == "L"] or [x for x in t if x.entry_id == "L"]
    assert (lg[0].entry_bar, lg[0].entry_price) == (1, 0.07877)
    assert lg[0].qty == pytest.approx(126.951)


def test_nbsp_is_whitespace():
    # batch 4 7iXGREAx: a line holding only U+00A0 (TV compiles it); also between tokens
    src = strat("x = 1\n\u00a0\ny =\u00a0x + 1\n")
    e = run(src, ROWS)
    assert e.trades() == []


def test_chart_visible_bar_time_spans_history():
    src = strat("if time == chart.left_visible_bar_time\n    strategy.entry('L', strategy.long)\n"
                "if time == chart.right_visible_bar_time\n    strategy.close('L')\n")
    t = run(src, ROWS).trades()
    assert len(t) <= 1


def test_reissued_trailing_exit_fills_on_low_to_close_leg():
    # black-box (batch 4 aVzNdTMg, 2022-01-03 20:00, O 3738.84 H 3742.75 L 3681.62 C 3699.44):
    # a short's trailing take-profit (re-issued every bar) activates at 3711.44 on the way
    # down; the stop low + 37 ticks = 3681.99 fills on the low->close leg of the same bar,
    # because the whole bar path happens before the close execution that re-issues the exit
    src = strat("if bar_index == 0\n    strategy.entry('S', strategy.short)\n"
                "strategy.exit('X', 'S', trail_price=3711.44, trail_offset=37.1144)\n",
                decl="default_qty_type=strategy.fixed, default_qty_value=1")
    rows = [(3790, 3795, 3780, 3782), (3782.7, 3794.86, 3734.79, 3748.93),
            (3738.84, 3742.75, 3681.62, 3699.44), (3699.5, 3734.39, 3693.8, 3723.99)]
    t = run(src, rows, mintick=0.01).trades()
    assert (t[0].exit_bar, t[0].exit_price) == (2, 3681.99)


def test_trailing_zero_offset_fills_at_activation_level():
    # black-box (batch 4 rXKcOXbw 2023-01-02 13:00): short at 16714.96, trail_points=250,
    # trail_offset=0.05 (0 ticks) -> exit at the activation level 16712.46, not the low
    src = strat("if bar_index == 0\n    strategy.entry('S', strategy.short)\n"
                "strategy.exit('T', 'S', trail_points=250, trail_offset=0.05)\n",
                decl="default_qty_type=strategy.fixed, default_qty_value=1")
    rows = [(16728.06, 16738.53, 16712.41, 16714.96), (16714.96, 16717.44, 16676.74, 16688.64)]
    t = run(src, rows, mintick=0.01).trades()
    assert (t[0].exit_bar, t[0].exit_price) == (1, 16712.46)


def test_islastconfirmedhistory_is_bar_before_forming_bar_on_24x7():
    # black-box (batch 4 OmrCq7H3): close_all on barstate.islastconfirmedhistory fills at the
    # close of the bar before the data's last (forming) bar of a 24x7 crypto feed
    src = strat("if bar_index == 0\n    strategy.entry('L', strategy.long)\n"
                "if barstate.islastconfirmedhistory\n    strategy.close_all()\n",
                decl="default_qty_type=strategy.fixed, default_qty_value=1, process_orders_on_close=true")
    rows = [(10, 11, 9, 10), (10, 12, 9, 11), (11, 13, 10, 12), (12, 14, 11, 13)]
    t = run(src, rows).trades()
    assert len(t) == 1 and (t[0].exit_bar, t[0].exit_price) == (2, 12)


def test_trailing_exit_moved_activation_restarts_from_issuing_close():
    # black-box (batch 4 wZaUyI1j 2016-08-26..28): short from 11.34, exit re-issued each bar
    # with trail_price = low + 10 and a 2-tick offset. After the 11.18 close TV's stop is 11.20,
    # so the 11.19 high doesn't hit it and the stop trails to the 10.97 low -> fills 10.99
    src = strat("if bar_index == 0\n    strategy.entry('S', strategy.short)\n"
                "if strategy.position_size < 0\n"
                "    strategy.exit('T', 'S', trail_offset=2, trail_price=low + 10)\n",
                decl="default_qty_type=strategy.fixed, default_qty_value=1")
    rows = [(11.01, 11.35, 10.99, 11.34), (11.34, 11.47, 11.2, 11.28),
            (11.27, 11.28, 11.17, 11.18), (11.18, 11.19, 10.97, 11.01)]
    t = run(src, rows, mintick=0.01).trades()
    assert (t[0].exit_bar, t[0].exit_price) == (3, 10.99)
