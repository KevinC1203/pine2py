"""Regression tests for fixes found by the public-strategy validation harness (round 3)."""
import math

from pine2py import load_script
from pine2py.runtime import Engine, SymbolInfo, Bar
from helpers import bars_from_closes, run, T0, H


def _ltf_bars(n_chart, per=4):
    """Intrabars (1h) for n_chart 4h chart bars: close = 1000*chart + k."""
    out = []
    for i in range(n_chart):
        for k in range(per):
            t = T0 + i * H + k * (H // per)
            c = 1000.0 * i + k
            out.append(Bar(t, c, c + 1, c - 1, c, 1.0))
    return out


def _run_ltf(body, n=6, per=4, start_chart=0):
    src = "//@version=5\nindicator('t')\n" + body
    chart = bars_from_closes([float(i) for i in range(n)])
    ltf = [b for b in _ltf_bars(n, per) if b.time >= T0 + start_chart * H]
    calls = []

    def loader(sym, tf):
        calls.append((sym, tf))
        if tf != "60":
            return None
        return ltf
    eng = Engine(load_script(src), SymbolInfo(mintick=0.01, timeframe="240"), data_loader=loader)
    eng.run(chart)
    return eng, calls


def test_security_lower_tf_last_and_first_intrabar():
    # User Manual, "Other timeframes and data" -> "Lower timeframes"
    eng, calls = _run_ltf("plot(request.security(syminfo.tickerid, '60', close), 'last')\n"
                          "plot(request.security(syminfo.tickerid, '60', close, lookahead=barmerge.lookahead_on), 'first')\n")
    assert eng.ctx.plots["last"] == [1000.0 * i + 3 for i in range(6)]
    assert eng.ctx.plots["first"] == [1000.0 * i for i in range(6)]
    assert calls[0] == (None, "60")


def test_security_lower_tf_state_runs_on_every_intrabar():
    eng, _ = _run_ltf("plot(request.security(syminfo.tickerid, '60', ta.change(close)), 'd')\n"
                      "plot(request.security(syminfo.tickerid, '60', ta.cum(1)), 'n')\n")
    assert eng.ctx.plots["d"][1:] == [1.0] * 5
    assert eng.ctx.plots["n"] == [4.0 * (i + 1) for i in range(6)]


def test_security_lower_tf_missing_intrabars_and_tuple_na():
    eng, _ = _run_ltf("[a, b] = request.security(syminfo.tickerid, '60', [close, open], gaps=barmerge.gaps_on)\n"
                      "plot(a, 'a')\nplot(b, 'b')\n", start_chart=3)
    a = eng.ctx.plots["a"]
    assert all(math.isnan(x) for x in a[:3]) and a[3:] == [3003.0, 4003.0, 5003.0]


def test_drawing_objects_keep_coordinates():
    src = ("//@version=5\nindicator('t')\n"
           "var ln = line.new(0, 10.0, 4, 30.0)\n"
           "lb = label.new(bar_index, high, 'x')\n"
           "var bx = box.new(1, 50.0, 3, 40.0)\n"
           "if bar_index == 2\n    ln.set_y2(50.0)\n    bx.set_top(60.0)\n"
           "plot(ln.get_y1(), 'y1')\nplot(line.get_y2(ln), 'y2')\nplot(ln.get_price(2), 'p')\n"
           "plot(lb.get_x(), 'lx')\nplot(bx.get_top(), 'top')\nplot(na(ln) ? 1 : 0, 'isna')\n"
           "line nl = na\nplot(line.get_x1(nl), 'nax')\n")
    p = run(src, bars_from_closes([1.0, 2.0, 3.0, 4.0])).ctx.plots
    assert p["y1"] == [10.0] * 4
    assert p["y2"] == [30.0, 30.0, 50.0, 50.0]
    assert p["p"] == [20.0, 20.0, 30.0, 30.0]
    assert p["lx"] == [0, 1, 2, 3]
    assert p["top"] == [50.0, 50.0, 60.0, 60.0]
    assert p["isna"] == [0] * 4
    assert all(math.isnan(x) for x in p["nax"])


def test_drawing_setters_with_named_id():
    src = ("//@version=4\nstudy('t')\nvar l = line.new(x1=0, y1=0.0, x2=0, y2=0.0)\n"
           "line.set_xy1(id=l, x=bar_index, y=close)\nline.set_y2(id=l, y=7.0)\n"
           "plot(line.get_y1(l), 'y1')\nplot(line.get_x1(l), 'x1')\nplot(line.get_y2(l), 'y2')\n")
    p = run(src, bars_from_closes([1.0, 2.0])).ctx.plots
    assert p["y1"] == [1.0, 2.0] and p["x1"] == [0, 1] and p["y2"] == [7.0, 7.0]


def test_chart_point_drawings():
    src = ("//@version=6\nindicator('t')\n"
           "l = line.new(chart.point.from_index(bar_index, 1.0), chart.point.from_index(bar_index + 2, 5.0))\n"
           "plot(l.get_x2(), 'x2')\nplot(l.get_y2(), 'y2')\n")
    p = run(src, bars_from_closes([1.0, 2.0])).ctx.plots
    assert p["x2"] == [2, 3] and p["y2"] == [5.0, 5.0]


def test_for_in_array_sees_size_changes():
    # removing inside `for [i, x] in arr` re-reads the size each iteration (User Manual, Loops)
    src = ("//@version=5\nindicator('t')\n"
           "a = array.from(1, 2, 3, 4, 5)\nn = 0\n"
           "for [i, x] in a\n    n += 1\n    if x % 2 == 0\n        a.remove(i)\n"
           "plot(n, 'n')\nplot(a.size(), 's')\n")
    p = run(src, bars_from_closes([1.0])).ctx.plots
    assert p["n"] == [3] and p["s"] == [3]


def test_for_in_map_yields_key_value_pairs():
    src = ("//@version=5\nindicator('t')\n"
           "m = map.new<string, float>()\nm.put('a', 1.0)\nm.put('b', 2.0)\ns = 0.0\n"
           "for [k, v] in m\n    s += v\n"
           "plot(s, 's')\n")
    assert run(src, bars_from_closes([1.0])).ctx.plots["s"] == [3.0]


def test_v4_rsi_two_series_overload():
    # Pine v5 migration guide: v4 rsi(series float, series float) == 100 - 100 / (1 + x / y)
    src = ("//@version=4\nstudy('t')\nu = close * 2\nd = close\n"
           "plot(rsi(u, d), 'r')\nplot(rsi(close, 3), 'n')\n")
    p = run(src, bars_from_closes([1.0, 2.0, 3.0, 2.0, 4.0, 5.0])).ctx.plots
    assert all(abs(x - (100 - 100 / 3)) < 1e-9 for x in p["r"])
    assert math.isnan(p["n"][0]) and not math.isnan(p["n"][-1])


def test_v5_and_or_evaluate_both_operands():
    # v6 migration guide: v5 evaluates `and`/`or` strictly, v6 lazily (ta.* history differs)
    src = ("//@version=5\nindicator('t')\n"
           "plot(bar_index % 2 == 1 and ta.sma(close, 2) > 1.4 ? 1 : 0, 'and')\n"
           "plot(bar_index % 2 == 0 or ta.sma(close, 2) > 1.4 ? 1 : 0, 'or')\n")
    bars = bars_from_closes([1.0, 2.0, 3.0, 4.0])
    p5 = run(src, bars).ctx.plots
    assert p5["and"] == [0, 1, 0, 1] and p5["or"] == [1, 1, 1, 1]
    p6 = run(src.replace("version=5", "version=6"), bars).ctx.plots
    # v6: the sma only sees bars 1 and 3, so it is na on bar 1
    assert p6["and"] == [0, 0, 0, 1]


def test_timestamp_far_future_year():
    src = ("//@version=4\nstudy('t')\nstop = timestamp(77777777, 11, 15, 0, 0)\n"
           "start = timestamp(1, 11, 10, 0, 0)\nplot(time <= stop and time >= start ? 1 : 0, 'in')\n")
    assert run(src, bars_from_closes([1.0, 2.0])).ctx.plots["in"] == [1, 1]


def test_security_htf_uses_loader_history_for_warmup():
    # 4h chart starting on day 10; the daily feed has days 0..12 -> the D context has history
    D = 24 * 3600 * 1000
    daily = [Bar(T0 + d * D, 10.0 * d, 10.0 * d + 1, 10.0 * d - 1, 10.0 * d, 1.0) for d in range(13)]
    chart = [Bar(T0 + 10 * D + i * H, 100.0, 101.0, 99.0, 100.0 + i, 1.0) for i in range(12)]
    src = "//@version=5\nindicator('t')\nplot(request.security(syminfo.tickerid, 'D', ta.sma(close, 3)), 's')\n"

    def loader(sym, tf):
        assert sym is None and tf == "D"
        return daily
    eng = Engine(load_script(src), SymbolInfo(mintick=0.01, timeframe="240"), data_loader=loader)
    eng.run(chart)
    s = eng.ctx.plots["s"]
    assert s[0] == 80.0                                    # day 9's sma(70, 80, 90)
    assert abs(s[5] - (80 + 90 + 105) / 3) < 1e-9          # day 10 aggregated from the chart


def test_nonstandard_tickers_transpile_and_fundamentals_are_na():
    src = ("//@version=4\nstudy('t')\nmode = input('cur')\n"
           "tk = mode == 'renko' ? renko(syminfo.tickerid, 'ATR', 10) : mode == 'kagi' ? kagi(syminfo.tickerid, 3) : syminfo.tickerid\n"
           "plot(security(tk, timeframe.period, close), 'c')\n"
           "plot(na(earnings(syminfo.tickerid, earnings.actual)) ? 1 : 0, 'e')\n")
    eng = run(src, bars_from_closes([1.0, 2.0]))
    assert eng.ctx.plots["c"] == [1.0, 2.0] and eng.ctx.plots["e"] == [1, 1]
    assert any("earnings" in w for w in eng.warnings)
    import pytest
    with pytest.raises(NotImplementedError):
        run(src, bars_from_closes([1.0, 2.0]), inputs={"mode": "renko"})


LIB = """//@version=5
// @description test library
library("mylib", overlay=true)
helper(x) => x * 2
export double(float x) => helper(x)
export type Pt
    float price
    int idx = 0
export method bump(Pt p, float d) =>
    p.price += d
    p
export enum Side
    long = "Long"
    short = "Short"
export smaPlus(float src, int len) => ta.sma(src, len) + 1
plot(close)
"""


def test_library_import_alias_functions_types_methods_enums():
    src = ("//@version=5\nindicator('t')\nimport someone/mylib/1 as ml\n"
           "p = ml.Pt.new(close)\np.bump(10)\nml.Pt q = ml.Pt.new(1.0)\n"
           "s = ml.Side.long\n"
           "plot(ml.double(close), 'd')\nplot(p.price, 'pp')\nplot(q.price, 'q')\n"
           "plot(s == ml.Side.long ? 1 : 0, 'e')\nplot(ml.smaPlus(close, 2), 's')\n")
    seen = []

    def resolver(user, name, ver):
        seen.append((user, name, ver))
        return LIB if (user, name, ver) == ("someone", "mylib", 1) else None
    from pine2py import load_script
    from pine2py.runtime import Engine, SymbolInfo
    eng = Engine(load_script(src, libs=resolver), SymbolInfo(mintick=0.01))
    eng.run(bars_from_closes([1.0, 2.0, 3.0]))
    p = eng.ctx.plots
    assert p["d"] == [2.0, 4.0, 6.0] and p["pp"] == [11.0, 12.0, 13.0] and p["q"] == [1.0] * 3
    assert p["e"] == [1, 1, 1] and math.isnan(p["s"][0]) and p["s"][1:] == [2.5, 3.5]
    assert seen == [("someone", "mylib", 1)]


def test_library_import_missing_is_unsupported():
    import pytest
    from pine2py import transpile
    from pine2py.errors import UnsupportedError
    with pytest.raises(UnsupportedError):
        transpile("//@version=5\nindicator('t')\nimport nobody/nolib/1\nplot(close)\n", libs=lambda *a: None)


def test_array_binary_search_left_right_and_standardize():
    src = ("//@version=5\nindicator('t')\na = array.from(10.0, 20.0, 30.0, 40.0)\n"
           "plot(a.binary_search_leftmost(25), 'l')\nplot(a.binary_search_rightmost(25), 'r')\n"
           "plot(a.binary_search_leftmost(30), 'lf')\nplot(a.binary_search_rightmost(30), 'rf')\n"
           "plot(array.binary_search_leftmost(a, 5), 'lo')\n"
           "s = array.standardize(array.from(1.0, 3.0))\nplot(s.get(0), 's0')\n")
    p = run(src, bars_from_closes([1.0])).ctx.plots
    assert (p["l"], p["r"], p["lf"], p["rf"], p["lo"]) == ([1], [2], [2], [2], [-1])
    assert p["s0"] == [-1.0]


def test_library_demo_globals_not_executed():
    lib = ("//@version=5\nlibrary('demo')\nK = 3.0\nexport f(float x) =>\n    x * K\n"
           "len = input.int(5)\nboom = array.new_float(0).last()\nplot(boom)\n")
    src = "//@version=5\nindicator('t')\nimport a/demo/1 as d\nplot(d.f(close), 'f')\n"
    from pine2py import load_script
    from pine2py.runtime import Engine, SymbolInfo
    eng = Engine(load_script(src, libs=lambda *a: lib), SymbolInfo(mintick=0.01))
    eng.run(bars_from_closes([1.0, 2.0]))
    assert eng.ctx.plots["f"] == [3.0, 6.0]
