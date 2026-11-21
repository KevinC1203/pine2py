#!/usr/bin/env python3
"""Trace orders placed/filled for given ids: ALIGNED=1 python tools/tv_trace.py ID 'id1,id2' [from YYYY-MM-DD HH:MM] [to]"""
import sys, os, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if os.environ.get("BATCH4"):
    sys.argv.append("--batch4")
elif os.environ.get("ALIGNED"):
    sys.argv.append("--aligned")
import tv_validate as V, tvexport as TX
from pine2py.runtime import broker as BR
args = [a for a in sys.argv[1:] if a not in ("--aligned", "--batch4")]
sid, ids = args[0], set(args[1].split(","))
t0 = dt.datetime.strptime(args[2], "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc).timestamp() * 1000 if len(args) > 2 else 0
t1 = dt.datetime.strptime(args[3], "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc).timestamp() * 1000 if len(args) > 3 else 9e18
def ts(ms): return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%m-%d %H:%M")
op, oe = BR.Broker.place, BR.Broker._execute
def place(self, order, close_price):
    if order.id in ids and t0 <= self.bar["time"] <= t1:
        print(f"place {ts(self.bar['time'])} {order.kind} {order.id} qty={order.qty} ledger={[(i, round(q, 4)) for i, q in self.ledger]}")
    return op(self, order, close_price)
def ex(self, od, price, bar, already_priced=False):
    r = oe(self, od, price, bar, already_priced)
    if od.id in ids and t0 <= bar["time"] <= t1:
        print(f"  exec {ts(bar['time'])} {od.kind} {od.id} @ {price} pos={self.position_size:.4f} ledger={[(i, round(q, 4)) for i, q in self.ledger]}")
    return r
BR.Broker.place, BR.Broker._execute = place, ex
strats = V.load_strats()
inst = V.instrument(TX.load_batches() + strats if V.ALIGNED else strats)
s = next(x for x in strats if x["id"] == sid)
V.run_one((s, inst, 0, True))
