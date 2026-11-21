#!/usr/bin/env python3
"""Side-by-side trade listing for one exported strategy: python tools/tv_debug.py ID [from] [n]"""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if os.environ.get("BATCH4"):
    sys.argv.append("--batch4")      # batch 4 (same aligned format)
elif os.environ.get("ALIGNED"):
    sys.argv.append("--aligned")     # aligned v2 snapshot settings (inputs + properties)
import tv_validate as V, tvexport as TX

args = [a for a in sys.argv[1:] if a not in ("--aligned", "--batch4")]
sys.argv[1:] = args
sid = sys.argv[1]
i0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
n = int(sys.argv[3]) if len(sys.argv) > 3 else 12
strats = V.load_strats()
inst = V.instrument(TX.load_batches() + strats if V.ALIGNED else strats)
s = next(x for x in strats if x["id"] == sid)
cap = {}
orig = V.compare


def grab(tv, ours, *a):
    cap["ours"] = ours
    return orig(tv, ours, *a)


V.compare = grab
r = V.run_one((s, inst, int(os.environ.get("WARMUP", "0")), True))
print({k: r.get(k) for k in ("status", "error", "tv_trades", "ours_trades", "match_pct", "time_pct", "mintick", "mincontract", "overrides", "reasons")})
tvs = sorted([t for t in s["trades"] if not t.get("open")], key=lambda t: (t["entry"]["time"], t["exit"]["time"]))
ours = sorted(cap.get("ours", []), key=lambda o: (o["et"], o["xt"]))
if os.environ.get("DIFF"):
    om = {(o["dir"] if "dir" in o else None, o["et"], o["xt"]): o for o in ours}
    shown = 0
    for k, t in enumerate(tvs):
        a = V._fmt_tv(t)
        o = next((o for o in ours if o["et"] == t["entry"]["time"] and o["xt"] == t["exit"]["time"]), None)
        b = V._fmt_o(o) if o else None
        if o is None or abs(o["qty"] - t["qty"]) > 1e-9 * max(1, t["qty"]) or abs(o["pnl"] - t["pnl"]) > max(1e-6, 2e-4 * abs(t["pnl"])) \
                or abs(o["xp"] - t["exit"]["price"]) > 1e-6 or abs(o["ep"] - t["entry"]["price"]) > 1e-6:
            print(f"{k:4d} TV   {a}\n     ours {b}")
            shown += 1
            if shown >= n:
                break
    sys.exit()
for k in range(i0, min(i0 + n, max(len(tvs), len(ours)))):
    if k < len(tvs):
        print(f"{k:4d} TV   {V._fmt_tv(tvs[k])}")
    if k < len(ours):
        print(f"     ours {V._fmt_o(ours[k])}")
