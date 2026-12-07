#!/usr/bin/env python3
"""Print script expressions bar by bar for one exported strategy (debug aid):
   [ALIGNED=1] python tools/tv_dbgplot.py ID "expr1;expr2" "YYYY-MM-DD HH:MM" N"""
import sys, os, datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[1:]
if os.environ.get("BATCH4"):
    sys.argv.append("--batch4")      # batch 4 (same aligned format)
elif os.environ.get("ALIGNED"):
    sys.argv.append("--aligned")
import tv_validate as V, tvexport as TX   # noqa: E402
import pine2py.runtime.engine as E        # noqa: E402
sid, exprs, t0, n = args[0], args[1].split(";"), args[2], int(args[3])
S = V.load_strats()
inst = V.instrument(TX.load_batches() + S if V.ALIGNED else S)
s = dict(next(x for x in S if x["id"] == sid))
src = open(s["src_path"], encoding="utf-8").read() + "\n" + \
    "\n".join(f'plot({e}, "dbg{i}")' for i, e in enumerate(exprs)) + "\n"
tmp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "dbg.pine")
os.makedirs(os.path.dirname(tmp), exist_ok=True)
open(tmp, "w").write(src)
s["src_path"] = tmp
cap = {}
orig = E.Engine.run


def run(self, bars):
    cap["e"] = self
    return orig(self, bars)


E.Engine.run = run
V.run_one((s, inst, int(os.environ.get("WARMUP", "0")), True))
e = cap["e"]
P, T = e.ctx.plots, e.ctx.A["time"]
f = lambda t: datetime.datetime.fromtimestamp(t / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
k = next(i for i, t in enumerate(T) if f(t) >= t0)
print("time(UTC) O H L C |", " | ".join(exprs))
for i in range(k, min(k + n, len(T))):
    print(f(T[i])[5:], e.ctx.A["open"][i], e.ctx.A["high"][i], e.ctx.A["low"][i], e.ctx.A["close"][i],
          *[P[f"dbg{j}"][i] for j in range(len(exprs))])
