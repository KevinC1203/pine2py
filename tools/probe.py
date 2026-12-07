"""Debug one harness strategy: python tools/probe.py <slug> [expr ...]

Runs the script on the harness data and prints order counts (strategy.* calls placed),
trades, and for each expr: how often a bool expr is true, or (prefix '=') how often a
numeric expr is non-na.  Used to triage zero-trade strategies."""
import collections, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("PINE2PY_DATA", "")
TV = os.environ.get("PINE2PY_TVSCAN", "")
if not TV:
    sys.exit("Set PINE2PY_TVSCAN to a local script directory. Do not commit those scripts.")
for p in (ROOT, DATA, TV):
    if p:
        sys.path.insert(0, p)
import getdata, meta  # noqa: E402
from pine2py import load_script  # noqa: E402
from pine2py.runtime import Engine, SymbolInfo, load_csv  # noqa: E402
from pine2py.runtime import broker as B  # noqa: E402

cnt = collections.Counter()
first = []
_orig = B.Broker.place


def _place(self, o, cp):
    cnt[o.kind] += 1
    if o.kind in ("entry", "order") and len(first) < 3:
        first.append((self.bar["index"], o.id, o.direction, o.qty, o.limit, o.stop))
    return _orig(self, o, cp)


B.Broker.place = _place
slug, exprs = sys.argv[1], sys.argv[2:]
m = meta.meta(slug)
src = open(os.path.join(TV, "src", f"{slug}.pine"), encoding="utf-8").read()
src += "\n" + "\n".join((f"plot({e[1:]}, 'dbg{i}')" if e.startswith("=") else f"plot(({e}) ? 1 : 0, 'dbg{i}')")
                        for i, e in enumerate(exprs)) + "\n"
d = getdata.fetch(m.get("symbol"), m.get("interval"))
ex, _, _ = (m.get("symbol") or ":").partition(":")
sym = SymbolInfo(ticker=d["ticker"], prefix=ex, timezone=d["timezone"], mintick=d["mintick"], timeframe=d["tf"])


def loader(symbol, tf=None):
    full = m.get("symbol") if symbol is None else (symbol if ":" in symbol else f"{ex}:{symbol}")
    dd = getdata.fetch(full, tf or d["tf"])
    if dd is None:
        raise NotImplementedError(f"no data {full} {tf}")
    return load_csv(dd["path"])


sys.path.insert(0, os.path.dirname(__file__))
from fetch_libs import resolver  # noqa: E402
eng = Engine(load_script(src, libs=resolver), sym, data_loader=loader)
eng.run(load_csv(d["path"]))
s = eng.summary()
print(slug, m.get("symbol"), m.get("interval"), "trades", s["closed_trades"], "open", s["open_trades"],
      dict(cnt), first, eng.warnings[:3])
for i, e in enumerate(exprs):
    v = eng.ctx.plots.get(f"dbg{i}", [])
    if e.startswith("="):
        print(" ", e, "non-na", sum(1 for x in v if x == x and x is not None), "of", len(v), "last", v[-3:])
    else:
        print(" ", e, "true", sum(1 for x in v if x == 1), "of", len(v))
