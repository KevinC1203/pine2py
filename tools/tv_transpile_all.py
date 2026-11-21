#!/usr/bin/env python3
"""Transpile every exported Pine source; writes tests/tv_validation/transpile.csv."""
import sys, os, csv, traceback, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tvexport as TX


def one(a):
    sid, path = a
    try:
        from pine2py import load_script
        from fetch_libs import resolver as lib_resolver   # public open-source libraries (cached)
        load_script(open(path, encoding="utf-8-sig").read(), sid, libs=lib_resolver)
        return sid, "ok", ""
    except Exception as e:
        tb = traceback.extract_tb(e.__traceback__)
        return sid, "fail", f"{type(e).__name__}: {str(e)[:200]} @{tb[-1].name if tb else ''}"


if __name__ == "__main__":
    S = TX.load_batches()
    with mp.Pool(8) as p:
        res = p.map(one, [(s["id"], s["src_path"]) for s in S])
    out = os.path.join(os.path.dirname(__file__), "..", "tests", "tv_validation", "transpile.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "status", "error"]); w.writerows(res)
    ok = sum(1 for r in res if r[1] == "ok")
    print(f"transpiled {ok}/{len(res)}")
    for r in res:
        if r[1] != "ok":
            print(r)
