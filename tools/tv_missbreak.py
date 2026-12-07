#!/usr/bin/env python3
"""Per-trade breakdown of TV trades failing time+price (strict 1/2 tick) for the batch-4 set.
python3 tools/tv_missbreak.py OUT.json [ids]"""
import sys, os, json, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OUTF = sys.argv[1]
IDS = sys.argv[2].split(",") if len(sys.argv) > 2 else None
sys.argv[1:] = ["--batch4"]
import tv_validate as V, tvexport as TX
strats = V.load_strats()
inst = V.instrument(TX.load_batches() + strats)


def one(s):
    cap = {}
    orig = V.compare
    def grab(tv, ours, *a):
        cap.setdefault("ours", ours)
        return orig(tv, ours, *a)
    V.compare = grab
    try:
        r = V.run_one((s, inst, 0, True))
    except Exception as e:  # noqa
        return s["id"], {"status": "err", "error": str(e)[:200]}
    if r.get("status") != "ok":
        return s["id"], {"status": r.get("status"), "error": r.get("error")}
    mt = r["mintick"]; half = mt * 0.51 + 1e-9
    tvs = sorted([t for t in s["trades"] if not t.get("open") and t.get("entry") and t.get("exit") and t["entry"]["time"]],
                 key=lambda t: (t["entry"]["time"], t["exit"]["time"]))
    ours = sorted(cap["ours"], key=lambda o: (o["et"], o["xt"]))
    pool, ent = {}, {}
    for o in ours:
        pool.setdefault((o["dir"], o["et"], o["xt"]), []).append(o)
        ent.setdefault((o["dir"], o["et"]), []).append(o)
    rows = []
    for i, t in enumerate(tvs):
        k = (t["dir"], t["entry"]["time"], t["exit"]["time"])
        c = pool.get(k)
        if c:
            o = min(c, key=lambda o: abs(o["ep"] - t["entry"]["price"]) + abs(o["xp"] - t["exit"]["price"]))
            de, dx = o["ep"] - t["entry"]["price"], o["xp"] - t["exit"]["price"]
            if abs(de) <= half and abs(dx) <= half:
                rows.append({"i": i, "ok": 1}); continue
            rows.append({"i": i, "ok": 0, "kind": "price", "de_ticks": round(de / mt, 2), "dx_ticks": round(dx / mt, 2),
                         "tv": V._fmt_tv(t), "ours": V._fmt_o(o)})
            continue
        e = ent.get((t["dir"], t["entry"]["time"]))
        if e:
            o = e[0]
            rows.append({"i": i, "ok": 0, "kind": "exit-time", "dx_ms": o["xt"] - t["exit"]["time"],
                         "tv": V._fmt_tv(t), "ours": V._fmt_o(o)})
        else:
            near = min(ours, key=lambda o: abs(o["et"] - t["entry"]["time"])) if ours else None
            rows.append({"i": i, "ok": 0, "kind": "entry-time", "de_ms": (near["et"] - t["entry"]["time"]) if near else None,
                         "tv": V._fmt_tv(t), "ours": V._fmt_o(near) if near else None})
    return s["id"], {"status": "ok", "n": len(tvs), "ours": len(ours), "rows": rows, "tf": s.get("tf"), "mintick": mt}


if __name__ == "__main__":
    skip = {x for x in os.environ.get("PINE2PY_TV_SKIP", "").split(",") if x}
    todo = [s for s in strats if (IDS is None or s["id"] in IDS) and s["id"] not in skip]
    with mp.Pool(8) as p:
        res = dict(p.map(one, todo, chunksize=1))
    json.dump(res, open(OUTF, "w"))
    print(len(res))
