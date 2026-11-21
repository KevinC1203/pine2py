import math
from pine2py import load_script
from pine2py.runtime import Engine, Bar, SymbolInfo

H = 4 * 3600 * 1000
T0 = 1_577_836_800_000  # 2020-01-01 UTC


def bars_from_closes(closes, spread=1.0):
    out = []
    prev = closes[0]
    for i, c in enumerate(closes):
        o = prev
        out.append(Bar(T0 + i * H, o, max(o, c) + spread, min(o, c) - spread, c, 100.0 + i))
        prev = c
    return out


def bars_ohlc(rows):
    return [Bar(T0 + i * H, *r, 1.0) for i, r in enumerate(rows)]


def run(src, bars, **kw):
    Script = load_script(src)
    eng = Engine(Script, SymbolInfo(mintick=0.01), **kw)
    eng.run(bars)
    return eng


def close(a, b, tol=1e-9):
    if a != a and b != b:
        return True
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def wave(n=300):
    return [100 + 10 * math.sin(i / 7.0) + 3 * math.sin(i / 2.3) + i * 0.05 for i in range(n)]
