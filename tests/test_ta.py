"""ta.* functions vs independent naive references (and vs Pine-coded versions)."""
import math
import statistics

from helpers import run, bars_from_closes, wave, close
from pine2py.runtime.series import NA


def plots(src, closes=None, bars=None):
    eng = run(src, bars or bars_from_closes(closes or wave()))
    return eng.ctx.plots, eng


def naive_sma(xs, n):
    return [NA if i < n - 1 else sum(xs[i - n + 1:i + 1]) / n for i in range(len(xs))]


def naive_ema(xs, n, alpha):
    out, prev = [], NA
    for i in range(len(xs)):
        if prev != prev:
            prev = NA if i < n - 1 else sum(xs[i - n + 1:i + 1]) / n
        else:
            prev = alpha * xs[i] + (1 - alpha) * prev
        out.append(prev)
    return out


def assert_series(a, b, tol=1e-9):
    assert len(a) == len(b)
    for i, (x, y) in enumerate(zip(a, b)):
        assert close(x, y, tol), (i, x, y)


def test_sma_ema_rma():
    xs = wave()
    p, _ = plots("//@version=6\nindicator('t')\nplot(ta.sma(close, 14), 'sma')\n"
                 "plot(ta.ema(close, 10), 'ema')\nplot(ta.rma(close, 7), 'rma')\n", xs)
    assert_series(p["sma"], naive_sma(xs, 14))
    assert_series(p["ema"], naive_ema(xs, 10, 2 / 11))
    assert_series(p["rma"], naive_ema(xs, 7, 1 / 7))


def test_ema_matches_pine_coded_version():
    src = """//@version=6
indicator("ema check")
pine_ema(src, length) =>
    alpha = 2 / (length + 1)
    sum = 0.0
    sum := na(sum[1]) ? ta.sma(src, length) : alpha * src + (1 - alpha) * nz(sum[1])
plot(pine_ema(close, 12), "mine")
plot(ta.ema(close, 12), "builtin")
"""
    p, _ = plots(src)
    assert_series(p["mine"], p["builtin"])


def test_tr_atr():
    xs = wave(120)
    bars = bars_from_closes(xs)
    p, _ = plots("//@version=6\nindicator('t')\nplot(ta.tr, 'tr')\nplot(ta.tr(true), 'trh')\n"
                 "plot(ta.atr(14), 'atr')\n", bars=bars)
    trs = []
    for i, b in enumerate(bars):
        if i == 0:
            trs.append(b.high - b.low)
        else:
            pc = bars[i - 1].close
            trs.append(max(b.high - b.low, abs(b.high - pc), abs(b.low - pc)))
    assert p["tr"][0] != p["tr"][0]  # na on first bar (handle_na = false)
    assert_series(p["tr"][1:], trs[1:])
    assert_series(p["trh"], trs)
    assert_series(p["atr"], naive_ema(trs, 14, 1 / 14))


def test_rsi():
    xs = wave()
    p, _ = plots("//@version=6\nindicator('t')\nplot(ta.rsi(close, 14), 'rsi')\n", xs)
    u = [NA] + [max(xs[i] - xs[i - 1], 0) for i in range(1, len(xs))]
    d = [NA] + [max(xs[i - 1] - xs[i], 0) for i in range(1, len(xs))]
    ru = [NA] + naive_ema(u[1:], 14, 1 / 14)
    rd = [NA] + naive_ema(d[1:], 14, 1 / 14)
    exp = [NA if (a != a or b != b) else (100.0 if b == 0 else 100 - 100 / (1 + a / b)) for a, b in zip(ru, rd)]
    assert_series(p["rsi"], exp)
    assert all(0 <= v <= 100 for v in p["rsi"] if v == v)


def test_highest_lowest_change_stdev():
    xs = wave()
    p, _ = plots("//@version=6\nindicator('t')\nplot(ta.highest(close, 5), 'hi')\n"
                 "plot(ta.lowest(close, 5), 'lo')\nplot(ta.highest(5), 'hh')\n"
                 "plot(ta.change(close), 'ch')\nplot(ta.change(close, 3), 'ch3')\n"
                 "plot(ta.stdev(close, 20), 'sd')\n", xs)
    bars = bars_from_closes(xs)
    n = len(xs)
    assert_series(p["hi"], [NA if i < 4 else max(xs[i - 4:i + 1]) for i in range(n)])
    assert_series(p["lo"], [NA if i < 4 else min(xs[i - 4:i + 1]) for i in range(n)])
    assert_series(p["hh"], [NA if i < 4 else max(b.high for b in bars[i - 4:i + 1]) for i in range(n)])
    assert_series(p["ch"], [NA] + [xs[i] - xs[i - 1] for i in range(1, n)])
    assert_series(p["ch3"], [NA] * 3 + [xs[i] - xs[i - 3] for i in range(3, n)])
    assert_series(p["sd"], [NA if i < 19 else statistics.pstdev(xs[i - 19:i + 1]) for i in range(n)], 1e-7)


def test_crossover_crossunder():
    xs = wave()
    p, _ = plots("//@version=6\nindicator('t')\nf = ta.sma(close, 3)\ns = ta.sma(close, 9)\n"
                 "plot(ta.crossover(f, s) ? 1 : 0, 'co')\nplot(ta.crossunder(f, s) ? 1 : 0, 'cu')\n"
                 "plot(f > s and f[1] <= s[1] ? 1 : 0, 'co2')\nplot(f < s and f[1] >= s[1] ? 1 : 0, 'cu2')\n", xs)
    assert p["co"] == p["co2"] and p["cu"] == p["cu2"]
    assert sum(p["co"]) > 3 and sum(p["cu"]) > 3


def test_supertrend_matches_pine_coded_reference():
    src = """//@version=6
indicator("st")
pine_supertrend(factor, atrPeriod) =>
    src = hl2
    atr = ta.atr(atrPeriod)
    upperBand = src + factor * atr
    lowerBand = src - factor * atr
    prevLowerBand = nz(lowerBand[1])
    prevUpperBand = nz(upperBand[1])
    lowerBand := lowerBand > prevLowerBand or close[1] < prevLowerBand ? lowerBand : prevLowerBand
    upperBand := upperBand < prevUpperBand or close[1] > prevUpperBand ? upperBand : prevUpperBand
    int _direction = na
    float superTrend = na
    prevSuperTrend = superTrend[1]
    if na(atr[1])
        _direction := 1
    else if prevSuperTrend == prevUpperBand
        _direction := close > upperBand ? -1 : 1
    else
        _direction := close < lowerBand ? 1 : -1
    superTrend := _direction == -1 ? lowerBand : upperBand
    [superTrend, _direction]
[a, b] = pine_supertrend(3, 10)
[c, d] = ta.supertrend(3, 10)
plot(a, "a")
plot(b, "b")
plot(c, "c")
plot(d, "d")
"""
    p, _ = plots(src, wave(400))
    assert_series(p["a"], p["c"])
    assert p["b"] == p["d"]
    assert set(p["d"]) == {1, -1}


def test_callsite_state_is_independent():
    # same function called from two call sites keeps two independent histories
    src = """//@version=6
indicator("cs")
f(x) =>
    s = ta.sma(x, 3)
    s[1]
plot(f(close), "a")
plot(f(close * 2), "b")
"""
    p, _ = plots(src)
    for a, b in zip(p["a"], p["b"]):
        assert close(2 * a, b) if a == a else b != b


def test_var_and_varip_and_history():
    src = """//@version=6
indicator("var")
var int count = 0
count += 1
varip float vp = 0.0
vp := vp + 0.5
x = close
plot(count, "count")
plot(vp, "vp")
plot(x[2], "x2")
plot(bar_index, "bi")
"""
    xs = wave(10)
    p, _ = plots(src, xs)
    assert p["count"] == list(range(1, 11))
    assert p["vp"] == [0.5 * i for i in range(1, 11)]
    assert_series(p["x2"], [NA, NA] + xs[:-2])
    assert p["bi"] == list(range(10))


def test_math_and_na():
    src = """//@version=6
indicator("m")
plot(math.max(1, 5, 3), "max")
plot(math.round(2.5), "r1")
plot(math.round(-2.5), "r2")
plot(math.round(1.23456, 2), "r3")
plot(nz(close[100], -1), "nz")
plot(na(close[100]) ? 1 : 0, "na")
plot(math.abs(-3) + math.sign(-2), "abs")
plot(close / 0, "div0")
"""
    p, _ = plots(src, wave(5))
    assert p["max"][0] == 5 and p["r1"][0] == 3 and p["r2"][0] == -3 and close(p["r3"][0], 1.23)
    assert p["nz"][0] == -1 and p["na"][0] == 1 and p["abs"][0] == 2.0
    assert p["div0"][0] != p["div0"][0]


def test_loops_switch_if_expression():
    src = """//@version=6
indicator("ctl")
s = 0
for i = 1 to 4
    if i == 3
        continue
    s += i
w = 0
while w < 5
    w += 2
lbl = switch
    s > 100 => 1
    s == 7 => 2
    => 3
y = if close > 0
    10
else
    20
plot(s, "s")
plot(w, "w")
plot(lbl, "lbl")
plot(y, "y")
"""
    p, _ = plots(src, wave(3))
    assert p["s"][0] == 7 and p["w"][0] == 6 and p["lbl"][0] == 2 and p["y"][0] == 10


def test_inputs_overridable():
    from pine2py import load_script
    from pine2py.runtime import Engine
    src = "//@version=6\nindicator('i')\nlen = input.int(5, 'Length')\nplot(len, 'len')\n"
    S = load_script(src)
    bars = bars_from_closes(wave(3))
    e1 = Engine(S).run(bars)
    e2 = Engine(S, inputs={"Length": 9}).run(bars)
    e3 = Engine(S, inputs={"len": 11}).run(bars)
    assert e1.ctx.plots["len"][0] == 5 and e2.ctx.plots["len"][0] == 9 and e3.ctx.plots["len"][0] == 11


def test_timestamp_and_calendar():
    src = ("//@version=6\nindicator('t')\nplot(timestamp(2020, 1, 1, 0, 0), 't')\n"
           "plot(timestamp(2020, 2, 30, 0, 0), 'roll')\nplot(year, 'y')\nplot(dayofweek, 'dow')\n")
    p, _ = plots(src, wave(2))
    assert p["t"][0] == 1577836800000
    assert p["roll"][0] == 1583020800000  # 2020-03-01
    assert p["y"][0] == 2020 and p["dow"][0] == 4  # Wednesday


def test_bar_index_history_is_na_on_first_bar():
    p, _ = plots("//@version=6\nindicator('t')\nplot(bar_index[1], 'b')\n", wave(3))
    assert p["b"][0] != p["b"][0] and p["b"][1:] == [0, 1]
