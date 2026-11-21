#!/usr/bin/env python3
"""Trade-by-trade diff between a pine2py trades CSV and a reference trades CSV.

Black-box comparison only.  The reference may be:
  * data/st_trades_full.csv style (entry_time_utc, exit_time_utc, entry_price, ...)
  * a pine2py flat trades CSV
  * a TradingView "List of Trades" export (Trade #, Type, Signal, Date/Time, Price, Contracts, Profit)
Trades are aligned by (entry_time, exit_time, exit kind); each aligned pair is
checked field by field.  Exit code 0 when every trade matches exactly.
"""
from __future__ import annotations

import argparse
import csv
import sys


def _f(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return float("nan")


def load(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return []
    if "Trade #" in rows[0]:
        return _load_tv(rows)
    out = []
    for r in rows:
        comment = r.get("exit_comment", "") or ""
        sig = r.get("exit_signal") or r.get("exit_id") or ""
        out.append({
            "entry_time": r["entry_time_utc"][:16], "exit_time": r["exit_time_utc"][:16],
            "entry_price": _f(r["entry_price"]), "exit_price": _f(r["exit_price"]),
            "qty": _f(r["qty"]), "pnl": _f(r["net_pnl"]),
            "margin_call": "margin call" in (comment + sig).lower(),
            "direction": r.get("direction", "long"),
        })
    return out


def _load_tv(rows):
    trades = {}
    for r in rows:
        n = int(r["Trade #"])
        t = trades.setdefault(n, {})
        typ = r["Type"].lower()
        when = r.get("Date/Time") or r.get("Date and time") or ""
        if typ.startswith("entry"):
            t.update(entry_time=when[:16], entry_price=_f(r["Price"] if "Price" in r else r["Price USD"]),
                     direction="long" if "long" in typ else "short")
        else:
            t.update(exit_time=when[:16], exit_price=_f(r["Price"] if "Price" in r else r["Price USD"]),
                     qty=_f(r.get("Contracts") or r.get("Quantity")), pnl=_f(r.get("Profit") or r.get("Net P&L")),
                     margin_call="margin call" in (r.get("Signal") or "").lower())
    return [trades[k] for k in sorted(trades)]


def same(a, b, rel, absol):
    if a != a and b != b:
        return True
    return abs(a - b) <= max(absol, rel * max(abs(a), abs(b)))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("ours")
    p.add_argument("reference")
    p.add_argument("--price-tol", type=float, default=1e-8)
    p.add_argument("--qty-tol", type=float, default=1e-6, help="absolute qty tolerance")
    p.add_argument("--pnl-rel", type=float, default=1e-6, help="relative P&L tolerance")
    p.add_argument("--from", dest="since", help="only compare trades with entry >= this UTC time")
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)

    ours, ref = load(a.ours), load(a.reference)
    if a.since:
        ours = [t for t in ours if t["entry_time"] >= a.since]
        ref = [t for t in ref if t["entry_time"] >= a.since]
    key = lambda t: (t["entry_time"], t["exit_time"], t["margin_call"])
    ref_by = {}
    for t in ref:
        ref_by.setdefault(key(t), []).append(t)
    exact = timing = 0
    problems = []
    used = set()
    for i, t in enumerate(ours, 1):
        cands = ref_by.get(key(t))
        if not cands:
            problems.append((i, "UNMATCHED (no reference trade with same entry/exit time & kind)", t, None))
            continue
        r = cands.pop(0)
        used.add(id(r))
        timing += 1
        diffs = []
        for fld, ok in (("entry_price", same(t["entry_price"], r["entry_price"], 0, a.price_tol)),
                        ("exit_price", same(t["exit_price"], r["exit_price"], 0, a.price_tol)),
                        ("qty", same(t["qty"], r["qty"], 0, a.qty_tol)),
                        ("pnl", same(t["pnl"], r["pnl"], a.pnl_rel, 1e-6))):
            if not ok:
                diffs.append(f"{fld}: ours={t[fld]!r} ref={r[fld]!r}")
        if diffs:
            problems.append((i, "; ".join(diffs), t, r))
        else:
            exact += 1
    missing = [r for r in ref if id(r) not in used]
    net_o = sum(t["pnl"] for t in ours)
    net_r = sum(t["pnl"] for t in ref)
    print(f"ours: {len(ours)} trades, net {net_o:,.4f}")
    print(f"ref : {len(ref)} trades, net {net_r:,.4f}")
    print(f"aligned by entry/exit time: {timing}   exact matches (time, price, qty, pnl): {exact}")
    print(f"mismatched: {len(problems)}   reference trades not produced: {len(missing)}")
    for i, msg, t, r in problems[: (None if a.verbose else 20)]:
        print(f"  #{i} {t['entry_time']} -> {t['exit_time']}{' [MC]' if t['margin_call'] else ''}: {msg}")
    for r in missing[: (None if a.verbose else 20)]:
        print(f"  missing ref trade {r['entry_time']} -> {r['exit_time']}{' [MC]' if r['margin_call'] else ''}"
              f" qty={r['qty']} pnl={r['pnl']:.4f}")
    return 0 if exact == len(ours) == len(ref) else 1


if __name__ == "__main__":
    sys.exit(main())
